import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
try:
    os.chmod(str(DATA_DIR), 0o750)
except Exception:
    pass
DB_PATH = DATA_DIR / "blockydns.db"

def recover_corrupt_database(conn=None):
    if conn:
        try:
            conn.close()
        except Exception:
            pass
    import gc
    gc.collect()
    import time
    ts = int(time.time())
    print(f"[DB ALERT] Corrupt SQLite database detected. Archiving and recovering...")
    for ext in ["", "-wal", "-shm"]:
        p = Path(str(DB_PATH) + ext)
        if p.exists():
            try:
                p.rename(DATA_DIR / f"blockydns_corrupt_{ts}.db{ext}")
            except Exception:
                try:
                    p.unlink(missing_ok=True)
                except Exception:
                    try:
                        with open(str(p), "wb") as f:
                            f.truncate(0)
                    except Exception:
                        pass

def ensure_db_permissions():
    try:
        os.chmod(str(DATA_DIR), 0o775)
    except Exception:
        pass
    for ext in ["", "-wal", "-shm"]:
        p = Path(str(DB_PATH) + ext)
        if p.exists():
            try:
                os.chmod(str(p), 0o664)
            except Exception:
                pass


def get_connection():
    conn = None
    try:
        conn = sqlite3.connect(str(DB_PATH), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        # Set busy timeout so concurrent writes from Blocky wait and retry cleanly
        conn.execute("PRAGMA busy_timeout = 30000;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA cache_size = -65536;")
        conn.execute("PRAGMA temp_store = MEMORY;")
        conn.execute("PRAGMA mmap_size = 268435456;")
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn
    except sqlite3.DatabaseError as e:
        err_msg = str(e).lower()
        if any(w in err_msg for w in ["malformed", "file is not a database", "corrupt"]):
            recover_corrupt_database(conn)
            conn = sqlite3.connect(str(DB_PATH), timeout=30.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout = 30000;")
            conn.execute("PRAGMA synchronous = NORMAL;")
            conn.execute("PRAGMA cache_size = 2000;")
            conn.execute("PRAGMA foreign_keys = ON;")
            return conn
        raise

def init_db():
    ensure_db_permissions()
    try:
        conn = get_connection()
        cursor = conn.cursor()

        # Ensure WAL mode is active
        try:
            conn.execute("PRAGMA journal_mode = WAL;")
        except Exception as e:
            print(f"[DB] Journal mode note: {e}")

        # Fast non-blocking quick check
        print("[DB] Verifying database integrity (quick_check)...")
        cursor.execute("PRAGMA quick_check(1);")
        row = cursor.fetchone()
        if row and str(row[0]).lower() != "ok":
            print(f"[DB ALERT] Quick check detected issue: {row[0]}. Recovering database...")
            conn.close()
            recover_corrupt_database()
            conn = get_connection()
            cursor = conn.cursor()
            conn.execute("PRAGMA journal_mode = WAL;")
        else:
            print("[DB] Database integrity OK.")
    except sqlite3.DatabaseError as err:
        err_msg = str(err).lower()
        if any(w in err_msg for w in ["malformed", "file is not a database", "corrupt"]):
            print(f"[DB ALERT] Corrupt database encountered ({err}). Auto-recovering clean database...")
            recover_corrupt_database()
            conn = get_connection()
            cursor = conn.cursor()
            conn.execute("PRAGMA journal_mode = WAL;")
        else:
            raise

    # 1. Users table (Admin auth)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL,
        last_login TEXT,
        token_version INTEGER DEFAULT 1
    );
    """)

    # Ensure token_version column exists on existing installations
    try:
        cursor.execute("PRAGMA table_info(users);")
        u_cols = {c["name"] for c in cursor.fetchall()}
        if "token_version" not in u_cols:
            cursor.execute("ALTER TABLE users ADD COLUMN token_version INTEGER DEFAULT 1;")
    except Exception:
        pass

    # Revoked tokens table for token invalidation / logout
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS revoked_tokens (
        token_hash TEXT PRIMARY KEY,
        revoked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 2. Devices table (Reverse PTR + friendly names)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS devices (
        client_ip TEXT PRIMARY KEY,
        hostname TEXT,
        friendly_name TEXT,
        icon TEXT DEFAULT 'device',
        group_name TEXT DEFAULT 'default',
        first_seen TEXT,
        last_seen TEXT,
        total_queries INTEGER DEFAULT 0,
        blocked_queries INTEGER DEFAULT 0
    );
    """)

    # 3. Blocklists table (Adlists / Subscriptions)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS blocklists (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        url TEXT UNIQUE NOT NULL,
        category TEXT DEFAULT 'Adware & Tracking',
        enabled INTEGER DEFAULT 1,
        rule_count INTEGER DEFAULT 0,
        last_updated TEXT
    );
    """)

    # 4. Custom Rules table (Whitelist / Blacklist)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS custom_rules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        rule_type TEXT NOT NULL, -- 'whitelist' or 'blacklist'
        domain TEXT NOT NULL,
        is_wildcard INTEGER DEFAULT 0,
        is_regex INTEGER DEFAULT 0,
        enabled INTEGER DEFAULT 1,
        comment TEXT,
        created_at TEXT NOT NULL
    );
    """)

    # 5. Local DNS table (LAN overrides & wildcards)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS local_dns (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        domain TEXT UNIQUE NOT NULL,
        ip_address TEXT NOT NULL,
        record_type TEXT DEFAULT 'A',
        is_wildcard INTEGER DEFAULT 0,
        enabled INTEGER DEFAULT 1,
        created_at TEXT NOT NULL
    );
    """)

    # 6. Domain Routing table (Geo-Bypass & Conditional DNS)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS domain_routing (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        domain_pattern TEXT UNIQUE NOT NULL,
        resolver TEXT NOT NULL,
        tag TEXT DEFAULT 'Geo-Bypass',
        enabled INTEGER DEFAULT 1,
        created_at TEXT NOT NULL
    );
    """)

    # 7. Upstreams table (DoH / DoT / Custom)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS upstreams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        endpoint TEXT UNIQUE NOT NULL,
        protocol TEXT NOT NULL, -- 'doh', 'dot', 'udp'
        enabled INTEGER DEFAULT 1,
        is_custom INTEGER DEFAULT 0,
        last_latency_ms REAL DEFAULT 0.0
    );
    """)

    # 8. Query Log entries (Full Blocky GORM schema compatibility)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS log_entries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        request_ts TIMESTAMP NOT NULL,
        client_ip TEXT,
        client_name TEXT,
        duration_ms INTEGER DEFAULT 0,
        reason TEXT,
        response_type TEXT,
        question_name TEXT,
        question_type TEXT,
        answer TEXT,
        response_code TEXT,
        effective_tldp TEXT,
        hostname TEXT,
        question TEXT
    );
    """)

    # 9. Key-Value Settings table (created early for migration tracking)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """)

    # Check and migrate existing log_entries if created under old schema (guarded against repeat scans on reboot)
    try:
        cursor.execute("SELECT value FROM settings WHERE key = 'migration_v130_columns_synced';")
        migrated_row = cursor.fetchone()
        if not migrated_row or migrated_row["value"] != "true":
            cursor.execute("PRAGMA table_info(log_entries);")
            existing_cols = {c["name"]: dict(c) for c in cursor.fetchall()}
            
            for col_name, col_type in [
                ("question_name", "TEXT"),
                ("question_type", "TEXT"),
                ("response_code", "TEXT"),
                ("effective_tldp", "TEXT"),
                ("hostname", "TEXT"),
                ("question", "TEXT")
            ]:
                if col_name not in existing_cols:
                    try:
                        cursor.execute(f"ALTER TABLE log_entries ADD COLUMN {col_name} {col_type} DEFAULT '';")
                    except Exception:
                        pass
            # Synchronize question and question_name on recent entries without holding full table lock
            try:
                cursor.execute("""
                UPDATE log_entries SET question = question_name 
                WHERE (question = '' OR question IS NULL) AND question_name IS NOT NULL AND question_name != ''
                AND id IN (SELECT id FROM log_entries ORDER BY id DESC LIMIT 5000);
                """)
                cursor.execute("""
                UPDATE log_entries SET question_name = question 
                WHERE (question_name = '' OR question_name IS NULL) AND question IS NOT NULL AND question != ''
                AND id IN (SELECT id FROM log_entries ORDER BY id DESC LIMIT 5000);
                """)
            except Exception:
                pass
            cursor.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('migration_v130_columns_synced', 'true');")
    except Exception as err:
        print(f"[DB] Migration note: {err}")

    # Indexes for fast search
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_ts ON log_entries(request_ts);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_ip ON log_entries(client_ip);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_type ON log_entries(response_type);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_qname ON log_entries(question_name);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_question ON log_entries(question);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_ts_type ON log_entries(request_ts, response_type);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_ts_ip ON log_entries(request_ts, client_ip);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_ts_type_qname ON log_entries(request_ts, response_type, question_name);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_ts_ip_type ON log_entries(request_ts, client_ip, response_type);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_log_qname_type ON log_entries(question_name, response_type);")

    # 10. Blocked Services table (1-Click App/Platform blocking catalog)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS blocked_services (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        icon TEXT NOT NULL,
        domains_json TEXT NOT NULL,
        enabled INTEGER DEFAULT 0,
        updated_at TEXT NOT NULL
    );
    """)

    # 11. DHCP Scopes table (Subnets, VLANs, and Network Range Isolation)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS dhcp_scopes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        interface TEXT DEFAULT '',
        subnet_cidr TEXT NOT NULL,
        start_ip TEXT NOT NULL,
        end_ip TEXT NOT NULL,
        gateway TEXT NOT NULL,
        dns_servers TEXT NOT NULL,
        domain_name TEXT DEFAULT 'lan',
        lease_time_sec INTEGER DEFAULT 86400,
        unknown_mac_policy TEXT DEFAULT 'allow_all', -- 'allow_all', 'reserved_only', 'quarantine'
        quarantine_scope_id INTEGER,
        group_name TEXT DEFAULT 'default',
        enabled INTEGER DEFAULT 1,
        created_at TEXT NOT NULL
    );
    """)

    # 12. DHCP Reservations table (Static MAC -> IP bindings)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS dhcp_reservations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        scope_id INTEGER NOT NULL,
        mac_address TEXT UNIQUE NOT NULL,
        ip_address TEXT UNIQUE NOT NULL,
        hostname TEXT DEFAULT '',
        friendly_name TEXT DEFAULT '',
        group_name TEXT DEFAULT 'default',
        custom_options_json TEXT DEFAULT '{}',
        enabled INTEGER DEFAULT 1,
        created_at TEXT NOT NULL,
        FOREIGN KEY (scope_id) REFERENCES dhcp_scopes(id) ON DELETE CASCADE
    );
    """)

    # 13. DHCP Active Leases table (Synced from dnsmasq.leases)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS dhcp_leases (
        mac_address TEXT PRIMARY KEY,
        scope_id INTEGER,
        ip_address TEXT NOT NULL,
        hostname TEXT DEFAULT '',
        vendor TEXT DEFAULT '',
        fingerprint TEXT DEFAULT '',
        state TEXT DEFAULT 'ACTIVE', -- 'ACTIVE', 'RESERVED', 'EXPIRED'
        lease_start TEXT,
        lease_end TEXT,
        last_seen TEXT NOT NULL
    );
    """)

    # 14. DHCP Custom Options table (PXE/TFTP, NTP, Search Domain, Static Routes)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS dhcp_options (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        scope_id INTEGER,
        option_code INTEGER NOT NULL,
        option_name TEXT NOT NULL,
        option_value TEXT NOT NULL,
        value_type TEXT DEFAULT 'string',
        enabled INTEGER DEFAULT 1,
        FOREIGN KEY (scope_id) REFERENCES dhcp_scopes(id) ON DELETE CASCADE
    );
    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_dhcp_leases_ip ON dhcp_leases(ip_address);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_dhcp_res_scope ON dhcp_reservations(scope_id, ip_address);")

    # Safe column migrations for devices and local_dns synchronization
    for tbl, col, col_def in [
        ("devices", "mac_address", "TEXT DEFAULT ''"),
        ("devices", "dhcp_state", "TEXT DEFAULT ''"),
        ("local_dns", "source", "TEXT DEFAULT 'manual'"),
    ]:
        cursor.execute(f"PRAGMA table_info({tbl});")
        cols = {c["name"] for c in cursor.fetchall()}
        if col not in cols:
            try:
                cursor.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} {col_def};")
            except Exception:
                pass

    conn.commit()
    conn.close()

    # Ensure files and directories are writable across containers (e.g. Blocky unprivileged UID 100)
    try:
        os.chmod(str(DB_PATH), 0o664)
        for ext in ["-wal", "-shm"]:
            p = Path(str(DB_PATH) + ext)
            if p.exists():
                os.chmod(str(p), 0o664)
        os.chmod(str(DATA_DIR), 0o775)
    except Exception:
        pass

    print(f"[DB] SQLite database initialized successfully at {DB_PATH}")

_cached_columns = set()

def get_log_entries_columns(force_reload=False) -> set:
    """Returns cached column names for log_entries to avoid repetitive PRAGMA calls."""
    global _cached_columns
    if not _cached_columns or force_reload:
        conn = None
        try:
            conn = get_connection()
            c = conn.cursor()
            c.execute("PRAGMA table_info(log_entries);")
            _cached_columns = {row["name"] for row in c.fetchall()}
        except Exception:
            pass
        finally:
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass
    return set(_cached_columns)


if __name__ == "__main__":
    init_db()
