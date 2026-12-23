"""
DHCP Manager & dnsmasq Sidecar Controller for BlockyDNS Hub.
Generates dnsmasq DHCP-only configuration, communicates with the host-networked
dhcp sidecar via Unix domain socket, syncs leases into SQLite, and maintains
automatic Local DNS + PTR resolution for leased clients.
"""

import ipaddress
import json
import os
import re
import socket
from datetime import datetime, timezone
from pathlib import Path

from database import get_connection
from blocky_client import sync_config_from_db, schedule_blocky_restart

DATA_DIR = Path(os.getenv("DATA_DIR", str(Path(__file__).resolve().parent.parent / "data")))
DHCP_DIR = DATA_DIR / "dhcp"
CONF_PATH = DHCP_DIR / "dhcp.conf"
HOSTS_PATH = DHCP_DIR / "dhcp.hosts"
OPTS_PATH = DHCP_DIR / "dhcp.opts"
LEASES_PATH = DHCP_DIR / "dnsmasq.leases"
STATE_PATH = DHCP_DIR / "state.json"
SOCK_PATH = DHCP_DIR / "reload.sock"

MAC_RE = re.compile(r"^([0-9a-fA-F]{2}[:-]){5}([0-9a-fA-F]{2})$")
HOSTNAME_RE = re.compile(r"^[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?$")

# Lightweight offline OUI prefix map for homelab & consumer devices
OUI_VENDORS = {
    "b8:27:eb": "Raspberry Pi",
    "dc:a6:32": "Raspberry Pi",
    "e4:5f:01": "Raspberry Pi",
    "2c:cf:67": "Raspberry Pi",
    "d8:3a:dd": "Raspberry Pi",
    "00:11:32": "Synology NAS",
    "00:1e:06": "Wibrain / Proxmox",
    "52:54:00": "QEMU / KVM VM",
    "bc:24:11": "Proxmox VE",
    "00:0c:29": "VMware",
    "00:50:56": "VMware",
    "00:15:5d": "Microsoft Hyper-V",
    "f0:9f:c2": "Ubiquiti",
    "74:83:c2": "Ubiquiti",
    "fc:ec:da": "Ubiquiti",
    "24:5a:4c": "Ubiquiti",
    "78:8a:20": "Ubiquiti",
    "ec:71:db": "Reolink",
    "24:0a:c4": "Espressif (IoT)",
    "30:ae:a4": "Espressif (IoT)",
    "a4:cf:12": "Espressif (IoT)",
    "cc:50:e3": "Espressif (IoT)",
    "48:3f:da": "Espressif (IoT)",
    "dc:4f:22": "Espressif (IoT)",
    "50:02:91": "Espressif (IoT)",
    "00:17:88": "Philips Hue",
    "ec:b5:fa": "Philips Hue",
    "b4:e6:2d": "TP-Link / Kasa",
    "50:c7:bf": "TP-Link",
    "98:da:c4": "TP-Link",
    "a8:51:ab": "Apple",
    "f0:18:98": "Apple",
    "3c:22:fb": "Apple",
    "ac:de:48": "Apple",
    "28:cf:e9": "Apple",
    "d0:03:4b": "Apple",
    "54:60:09": "Google",
    "f4:f5:d8": "Google",
    "30:fd:38": "Google",
    "38:8b:59": "Google",
    "18:b4:30": "Google Nest",
    "d4:f5:47": "Google",
    "94:9f:3e": "Sonos",
    "b8:e9:37": "Sonos",
    "00:04:4b": "NVIDIA",
    "48:b0:2d": "NVIDIA",
    "00:1b:21": "Intel",
    "00:1e:67": "Intel",
    "a0:36:9f": "Intel",
    "1c:1b:0d": "Gigabyte",
    "04:d9:f5": "ASUS",
    "ac:9e:17": "ASUS",
    "2c:fd:a1": "ASUS",
    "e0:d5:5e": "Giga-Byte",
}


def normalize_mac(mac: str) -> str:
    """Validates and normalizes a MAC address to lowercase colon-separated format."""
    cleaned = (mac or "").strip().replace("-", ":").lower()
    if not MAC_RE.match(cleaned):
        raise ValueError(f"Invalid MAC address format: {mac}")
    return cleaned


def sanitize_hostname(hostname: str) -> str:
    """Sanitizes a DHCP hostname to safe DNS label characters."""
    if not hostname:
        return ""
    raw = hostname.strip().lower().split(".")[0]
    cleaned = re.sub(r"[^a-z0-9\-]", "-", raw).strip("-")[:63]
    if cleaned and HOSTNAME_RE.match(cleaned):
        return cleaned
    return ""


def lookup_oui_vendor(mac: str) -> str:
    """Returns vendor name from OUI prefix if known."""
    try:
        norm = normalize_mac(mac)
        return OUI_VENDORS.get(norm[:8], "")
    except ValueError:
        return ""


def get_dhcp_settings(conn=None) -> dict:
    close_conn = False
    if conn is None:
        conn = get_connection()
        close_conn = True
    try:
        cursor = conn.cursor()
        keys = (
            "dhcp_enabled",
            "dhcp_auto_dns",
            "dhcp_authoritative",
            "dhcp_interface",
            "dhcp_local_domain",
            "dhcp_last_rogue_scan",
        )
        placeholders = ",".join("?" for _ in keys)
        cursor.execute(f"SELECT key, value FROM settings WHERE key IN ({placeholders});", keys)
        raw = {r["key"]: r["value"] for r in cursor.fetchall()}
        return {
            "enabled": raw.get("dhcp_enabled", "false").lower() == "true",
            "auto_dns": raw.get("dhcp_auto_dns", "true").lower() == "true",
            "authoritative": raw.get("dhcp_authoritative", "true").lower() == "true",
            "interface": raw.get("dhcp_interface", "").strip(),
            "local_domain": raw.get("dhcp_local_domain", "lan").strip() or "lan",
            "last_rogue_scan": raw.get("dhcp_last_rogue_scan", ""),
        }
    finally:
        if close_conn:
            conn.close()


def ensure_default_scope() -> None:
    """Seeds a disabled default Main LAN scope if no DHCP scopes exist yet."""
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) AS cnt FROM dhcp_scopes;")
        if cursor.fetchone()["cnt"] == 0:
            cursor.execute("SELECT value FROM settings WHERE key = 'router_ip';")
            r = cursor.fetchone()
            router_ip = r["value"].strip() if r and r["value"].strip() else "192.168.1.1"
            try:
                net = ipaddress.IPv4Network(f"{router_ip}/24", strict=False)
                base = str(net.network_address).rsplit(".", 1)[0]
                cidr = str(net)
                start_ip = f"{base}.100"
                end_ip = f"{base}.200"
            except Exception:
                cidr = "192.168.1.0/24"
                start_ip = "192.168.1.100"
                end_ip = "192.168.1.200"
                router_ip = "192.168.1.1"

            cursor.execute(
                """
                INSERT INTO dhcp_scopes (
                    name, interface, subnet_cidr, start_ip, end_ip, gateway,
                    dns_servers, domain_name, lease_time_sec, unknown_mac_policy,
                    group_name, enabled, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'));
                """,
                ("Main LAN", "", cidr, start_ip, end_ip, router_ip, router_ip, "lan", 86400, "allow_all", "default", 1),
            )
            conn.commit()
    finally:
        conn.close()


def send_sidecar_command(cmd: str, timeout: float = 3.5) -> dict:
    """Sends a command to the host-networked DHCP sidecar over Unix domain socket."""
    if not SOCK_PATH.exists():
        return {"ok": False, "offline": True, "running": False, "error": "DHCP sidecar socket not found (container offline or running in local dev mode)"}
    sock = None
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect(str(SOCK_PATH))
        sock.sendall(cmd.encode("utf-8"))
        chunks = []
        while True:
            data = sock.recv(4096)
            if not data:
                break
            chunks.append(data)
        return json.loads(b"".join(chunks).decode("utf-8"))
    except Exception as err:
        return {"ok": False, "offline": True, "running": False, "error": str(err)}
    finally:
        if sock:
            sock.close()


def generate_dhcp_configs(reload_mode: str = "RELOAD_FULL") -> dict:
    """Generates dnsmasq DHCP-only config files from SQLite and signals the sidecar."""
    DHCP_DIR.mkdir(parents=True, exist_ok=True)
    ensure_default_scope()

    conn = get_connection()
    try:
        cfg = get_dhcp_settings(conn)
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM dhcp_scopes WHERE enabled = 1 ORDER BY id ASC;")
        scopes = [dict(r) for r in cursor.fetchall()]

        cursor.execute("SELECT * FROM dhcp_reservations WHERE enabled = 1 ORDER BY id ASC;")
        reservations = [dict(r) for r in cursor.fetchall()]

        cursor.execute("SELECT * FROM dhcp_options WHERE enabled = 1 ORDER BY id ASC;")
        options = [dict(r) for r in cursor.fetchall()]
    finally:
        conn.close()

    # Build dhcp.conf (DHCP-only, DNS disabled via port=0)
    lines = [
        "# Auto-generated by BlockyDNS Hub - Do not edit manually",
        "port=0",
        "bind-dynamic",
        "except-interface=lo",
        "except-interface=docker0",
        "except-interface=br-*",
        "except-interface=veth*",
        f"dhcp-leasefile={LEASES_PATH}",
        f"dhcp-hostsfile={HOSTS_PATH}",
        f"dhcp-optsfile={OPTS_PATH}",
        "log-dhcp",
        "dhcp-rapid-commit",
    ]
    if cfg["authoritative"]:
        lines.append("dhcp-authoritative")
    if cfg["interface"]:
        # Explicit interface binding if user specified one (e.g., eth0)
        for iface in [i.strip() for i in cfg["interface"].split(",") if i.strip()]:
            if re.match(r"^[a-zA-Z0-9._-]+$", iface):
                lines.append(f"interface={iface}")

    scope_tags = {}
    for sc in scopes:
        tag = f"scope_{sc['id']}"
        scope_tags[sc["id"]] = tag
        net = ipaddress.IPv4Network(sc["subnet_cidr"], strict=False)
        netmask = str(net.netmask)
        lease_s = max(120, int(sc.get("lease_time_sec") or 86400))

        range_parts = [f"set:{tag}"]
        if sc.get("interface"):
            iface = sc["interface"].strip()
            if re.match(r"^[a-zA-Z0-9._-]+$", iface):
                lines.append(f"interface={iface}")
        range_parts.extend([sc["start_ip"], sc["end_ip"], netmask, f"{lease_s}s"])
        lines.append(f"dhcp-range={','.join(range_parts)}")

        if sc.get("gateway"):
            lines.append(f"dhcp-option=tag:{tag},option:router,{sc['gateway']}")
        if sc.get("dns_servers"):
            dns_list = ",".join(d.strip() for d in sc["dns_servers"].split(",") if d.strip())
            if dns_list:
                lines.append(f"dhcp-option=tag:{tag},option:dns-server,{dns_list}")
        if sc.get("domain_name"):
            dom = sanitize_hostname(sc["domain_name"]) or "lan"
            lines.append(f"dhcp-option=tag:{tag},option:domain-name,{dom}")
            lines.append(f"domain={dom},{sc['subnet_cidr']}")

        policy = sc.get("unknown_mac_policy", "allow_all")
        if policy == "reserved_only":
            lines.append(f"dhcp-ignore=tag:{tag},tag:!known")

    # Custom DHCP options
    opt_lines = []
    for opt in options:
        code = int(opt["option_code"])
        val = str(opt["option_value"]).replace("\n", "").replace("\r", "").strip()
        if not val or code < 1 or code > 254:
            continue
        if opt.get("scope_id") and opt["scope_id"] in scope_tags:
            opt_lines.append(f"tag:{scope_tags[opt['scope_id']]},{code},{val}")
        else:
            opt_lines.append(f"{code},{val}")

    # Static reservations (dhcp.hosts)
    host_lines = []
    for res in reservations:
        mac = normalize_mac(res["mac_address"])
        ip = res["ip_address"].strip()
        hname = sanitize_hostname(res.get("hostname") or res.get("friendly_name") or "")
        tag_part = f"set:known,set:res_{res['id']}"
        if hname:
            host_lines.append(f"{mac},{tag_part},{ip},{hname}")
        else:
            host_lines.append(f"{mac},{tag_part},{ip}")

        # Per-reservation custom options
        try:
            custom_opts = json.loads(res.get("custom_options_json") or "{}")
            if isinstance(custom_opts, dict):
                for k, v in custom_opts.items():
                    if str(k).isdigit() and 1 <= int(k) <= 254 and v:
                        opt_lines.append(f"tag:res_{res['id']},{int(k)},{str(v).strip()}")
        except Exception:
            pass

    CONF_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    HOSTS_PATH.write_text("\n".join(host_lines) + ("\n" if host_lines else ""), encoding="utf-8")
    OPTS_PATH.write_text("\n".join(opt_lines) + ("\n" if opt_lines else ""), encoding="utf-8")
    STATE_PATH.write_text(json.dumps({"enabled": cfg["enabled"]}), encoding="utf-8")

    if not cfg["enabled"]:
        return send_sidecar_command("STOP")
    return send_sidecar_command(reload_mode)


def sync_leases_from_file() -> int:
    """
    Reads dnsmasq.leases, syncs active leases into dhcp_leases, enriches devices table,
    and updates automatic local_dns records (source='dhcp') when auto_dns is enabled.
    Returns count of active leases synced.
    """
    if not LEASES_PATH.exists():
        return 0

    conn = get_connection()
    synced = 0
    dns_changed = False
    try:
        cfg = get_dhcp_settings(conn)
        local_domain = cfg["local_domain"]
        cursor = conn.cursor()

        cursor.execute("SELECT mac_address, scope_id, ip_address, hostname, friendly_name, group_name FROM dhcp_reservations WHERE enabled = 1;")
        res_by_mac = {r["mac_address"].lower(): dict(r) for r in cursor.fetchall()}

        cursor.execute("SELECT id, subnet_cidr, domain_name FROM dhcp_scopes WHERE enabled = 1;")
        scopes = [dict(r) for r in cursor.fetchall()]

        now_ts = int(datetime.now(timezone.utc).timestamp())
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        active_macs = set()
        desired_dhcp_dns = {}  # domain -> ip

        content = LEASES_PATH.read_text(encoding="utf-8", errors="replace")
        for line in content.splitlines():
            parts = line.strip().split()
            if len(parts) < 4:
                continue
            try:
                expiry_epoch = int(parts[0])
                mac = normalize_mac(parts[1])
                ip = parts[2].strip()
                ipaddress.IPv4Address(ip)
            except Exception:
                continue

            raw_host = parts[3] if parts[3] != "*" else ""
            hostname = sanitize_hostname(raw_host)
            active_macs.add(mac)

            # Match scope by IP
            matched_scope_id = None
            scope_domain = local_domain
            ip_obj = ipaddress.IPv4Address(ip)
            for sc in scopes:
                try:
                    if ip_obj in ipaddress.IPv4Network(sc["subnet_cidr"], strict=False):
                        matched_scope_id = sc["id"]
                        scope_domain = sc.get("domain_name") or local_domain
                        break
                except Exception:
                    pass

            res = res_by_mac.get(mac)
            state = "RESERVED" if res else ("EXPIRED" if (expiry_epoch != 0 and expiry_epoch < now_ts) else "ACTIVE")
            if res and not hostname:
                hostname = sanitize_hostname(res.get("hostname") or res.get("friendly_name") or "")

            vendor = lookup_oui_vendor(mac)
            lease_end_str = "Never (Static)" if expiry_epoch == 0 else datetime.fromtimestamp(expiry_epoch, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

            cursor.execute(
                """
                INSERT INTO dhcp_leases (mac_address, scope_id, ip_address, hostname, vendor, state, lease_end, last_seen)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(mac_address) DO UPDATE SET
                    scope_id = excluded.scope_id,
                    ip_address = excluded.ip_address,
                    hostname = CASE WHEN excluded.hostname != '' THEN excluded.hostname ELSE dhcp_leases.hostname END,
                    vendor = CASE WHEN excluded.vendor != '' THEN excluded.vendor ELSE dhcp_leases.vendor END,
                    state = excluded.state,
                    lease_end = excluded.lease_end,
                    last_seen = excluded.last_seen;
                """,
                (mac, matched_scope_id, ip, hostname, vendor, state, lease_end_str, now_iso),
            )

            # Enrich devices table
            cursor.execute(
                """
                INSERT INTO devices (client_ip, hostname, friendly_name, icon, group_name, mac_address, dhcp_state, first_seen, last_seen, total_queries, blocked_queries)
                VALUES (?, ?, ?, 'device', ?, ?, ?, ?, ?, 0, 0)
                ON CONFLICT(client_ip) DO UPDATE SET
                    mac_address = excluded.mac_address,
                    dhcp_state = excluded.dhcp_state,
                    hostname = CASE WHEN (devices.hostname IS NULL OR devices.hostname = '' OR devices.hostname = devices.client_ip) AND excluded.hostname != '' THEN excluded.hostname ELSE devices.hostname END;
                """,
                (
                    ip,
                    hostname or ip,
                    (res.get("friendly_name") if res else None) or None,
                    (res.get("group_name") if res else "default") or "default",
                    mac,
                    state,
                    now_iso,
                    now_iso,
                ),
            )

            if cfg["auto_dns"] and hostname and state in ("ACTIVE", "RESERVED"):
                fqdn = f"{hostname}.{scope_domain}".lower()
                desired_dhcp_dns[fqdn] = ip

            synced += 1

        # Remove leases no longer in dnsmasq.leases unless reserved
        if active_macs:
            placeholders = ",".join("?" for _ in active_macs)
            cursor.execute(f"DELETE FROM dhcp_leases WHERE mac_address NOT IN ({placeholders}) AND state != 'RESERVED';", tuple(active_macs))
        else:
            cursor.execute("DELETE FROM dhcp_leases WHERE state != 'RESERVED';")

        # Sync automatic local_dns records (only source='dhcp')
        if cfg["auto_dns"]:
            cursor.execute("SELECT domain, ip_address FROM local_dns WHERE source = 'dhcp';")
            existing_dhcp_dns = {r["domain"]: r["ip_address"] for r in cursor.fetchall()}

            for dom, ip in desired_dhcp_dns.items():
                if existing_dhcp_dns.get(dom) != ip:
                    cursor.execute(
                        """
                        INSERT INTO local_dns (domain, ip_address, record_type, is_wildcard, enabled, source, created_at)
                        VALUES (?, ?, 'A', 0, 1, 'dhcp', datetime('now'))
                        ON CONFLICT(domain) DO UPDATE SET
                            ip_address = excluded.ip_address,
                            enabled = 1
                        WHERE local_dns.source = 'dhcp';
                        """,
                        (dom, ip),
                    )
                    dns_changed = True

            stale_domains = set(existing_dhcp_dns.keys()) - set(desired_dhcp_dns.keys())
            for dom in stale_domains:
                cursor.execute("DELETE FROM local_dns WHERE domain = ? AND source = 'dhcp';", (dom,))
                dns_changed = True

        conn.commit()
    finally:
        conn.close()

    if dns_changed:
        try:
            sync_config_from_db()
            schedule_blocky_restart()
        except Exception:
            pass

    return synced
