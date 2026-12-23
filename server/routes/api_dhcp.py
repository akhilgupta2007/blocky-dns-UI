import ipaddress
import json
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import get_current_user
from database import get_connection
from dhcp_manager import (
    LEASES_PATH,
    ensure_default_scope,
    generate_dhcp_configs,
    get_dhcp_settings,
    normalize_mac,
    sanitize_hostname,
    send_sidecar_command,
    sync_leases_from_file,
)
from blocky_client import sync_config_from_db, schedule_blocky_restart

router = APIRouter(prefix="/api/dhcp", tags=["dhcp"], dependencies=[Depends(get_current_user)])


class DhcpSettingsRequest(BaseModel):
    enabled: bool
    auto_dns: bool = True
    authoritative: bool = True
    interface: str = Field(default="", max_length=64)
    local_domain: str = Field(default="lan", max_length=63)


class DhcpScopeRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    interface: str = Field(default="", max_length=32)
    subnet_cidr: str = Field(..., min_length=7, max_length=32)
    start_ip: str
    end_ip: str
    gateway: str
    dns_servers: str = Field(..., min_length=7, max_length=128)
    domain_name: str = Field(default="lan", max_length=63)
    lease_time_sec: int = Field(default=86400, ge=120, le=31536000)
    unknown_mac_policy: str = Field(default="allow_all")
    quarantine_scope_id: Optional[int] = None
    group_name: str = Field(default="default", max_length=32)
    enabled: bool = True


class DhcpReservationRequest(BaseModel):
    scope_id: Optional[int] = None
    mac_address: str
    ip_address: str
    hostname: str = Field(default="", max_length=63)
    friendly_name: str = Field(default="", max_length=100)
    group_name: str = Field(default="default", max_length=32)
    custom_options_json: str = Field(default="{}", max_length=1024)


class DhcpOptionRequest(BaseModel):
    scope_id: Optional[int] = None
    option_code: int = Field(..., ge=1, le=254)
    option_name: str = Field(..., min_length=1, max_length=64)
    option_value: str = Field(..., min_length=1, max_length=255)
    value_type: str = Field(default="string", max_length=16)


def _validate_scope_payload(req: DhcpScopeRequest, exclude_id: Optional[int] = None):
    if req.interface and not re.match(r"^[a-zA-Z0-9._-]+$", req.interface.strip()):
        raise HTTPException(status_code=400, detail="Invalid interface name")
    if req.unknown_mac_policy not in ("allow_all", "reserved_only", "quarantine"):
        raise HTTPException(status_code=400, detail="Invalid unknown_mac_policy")

    try:
        net = ipaddress.IPv4Network(req.subnet_cidr.strip(), strict=False)
        start = ipaddress.IPv4Address(req.start_ip.strip())
        end = ipaddress.IPv4Address(req.end_ip.strip())
        gw = ipaddress.IPv4Address(req.gateway.strip())
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid IPv4 subnet, range, or gateway address")

    if start not in net or end not in net or gw not in net:
        raise HTTPException(status_code=400, detail="Start IP, End IP, and Gateway must belong to the subnet CIDR")
    if int(start) > int(end):
        raise HTTPException(status_code=400, detail="Start IP must be less than or equal to End IP")

    for dns in [d.strip() for d in req.dns_servers.split(",") if d.strip()]:
        try:
            ipaddress.IPv4Address(dns)
        except Exception:
            raise HTTPException(status_code=400, detail=f"Invalid DNS server IP: {dns}")

    # Check overlapping ranges with other enabled scopes
    if req.enabled:
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT id, name, start_ip, end_ip FROM dhcp_scopes WHERE enabled = 1;")
            for row in cur.fetchall():
                if exclude_id is not None and row["id"] == exclude_id:
                    continue
                other_start = int(ipaddress.IPv4Address(row["start_ip"]))
                other_end = int(ipaddress.IPv4Address(row["end_ip"]))
                if not (int(end) < other_start or int(start) > other_end):
                    raise HTTPException(
                        status_code=409,
                        detail=f"IP range overlaps with existing scope '{row['name']}' ({row['start_ip']} - {row['end_ip']})",
                    )
        finally:
            conn.close()

    return str(net), str(start), str(end), str(gw)


@router.get("/status")
def get_dhcp_status():
    ensure_default_scope()
    sync_leases_from_file()
    cfg = get_dhcp_settings()
    sidecar = send_sidecar_command("STATUS")

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS cnt FROM dhcp_leases WHERE state IN ('ACTIVE', 'RESERVED');")
        active_leases = cur.fetchone()["cnt"]
        cur.execute("SELECT COUNT(*) AS cnt FROM dhcp_reservations WHERE enabled = 1;")
        reservations_count = cur.fetchone()["cnt"]
        cur.execute("SELECT start_ip, end_ip FROM dhcp_scopes WHERE enabled = 1;")
        total_pool = 0
        for r in cur.fetchall():
            try:
                total_pool += int(ipaddress.IPv4Address(r["end_ip"])) - int(ipaddress.IPv4Address(r["start_ip"])) + 1
            except Exception:
                pass
        cur.execute("SELECT COUNT(*) AS cnt FROM dhcp_scopes;")
        scopes_count = cur.fetchone()["cnt"]
    finally:
        conn.close()

    return {
        "settings": cfg,
        "sidecar": sidecar,
        "stats": {
            "active_leases": active_leases,
            "reservations": reservations_count,
            "scopes": scopes_count,
            "total_pool_size": total_pool,
            "utilization_pct": round((active_leases / total_pool) * 100, 1) if total_pool > 0 else 0.0,
        },
    }


@router.post("/settings")
def update_dhcp_settings(req: DhcpSettingsRequest):
    if req.interface and not re.match(r"^[a-zA-Z0-9._,\- ]+$", req.interface.strip()):
        raise HTTPException(status_code=400, detail="Invalid interface list")
    clean_domain = sanitize_hostname(req.local_domain) or "lan"

    conn = get_connection()
    try:
        cur = conn.cursor()
        updates = {
            "dhcp_enabled": "true" if req.enabled else "false",
            "dhcp_auto_dns": "true" if req.auto_dns else "false",
            "dhcp_authoritative": "true" if req.authoritative else "false",
            "dhcp_interface": req.interface.strip(),
            "dhcp_local_domain": clean_domain,
        }
        for k, v in updates.items():
            cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?);", (k, v))
        conn.commit()
    finally:
        conn.close()

    sidecar_res = generate_dhcp_configs("RELOAD_FULL")
    return {"success": True, "sidecar": sidecar_res}


@router.get("/leases")
def list_dhcp_leases():
    sync_leases_from_file()
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT l.*, s.name AS scope_name, s.group_name AS scope_group
            FROM dhcp_leases l
            LEFT JOIN dhcp_scopes s ON l.scope_id = s.id
            ORDER BY l.state DESC, l.ip_address ASC;
            """
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


@router.delete("/leases/{mac}")
def revoke_dhcp_lease(mac: str):
    try:
        norm_mac = normalize_mac(mac)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM dhcp_leases WHERE mac_address = ?;", (norm_mac,))
        conn.commit()
    finally:
        conn.close()

    if LEASES_PATH.exists():
        try:
            lines = [
                ln for ln in LEASES_PATH.read_text(encoding="utf-8", errors="replace").splitlines()
                if len(ln.split()) < 2 or ln.split()[1].lower() != norm_mac
            ]
            LEASES_PATH.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        except Exception:
            pass

    send_sidecar_command("RELOAD_FULL")
    return {"success": True}


@router.get("/reservations")
def list_dhcp_reservations():
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT r.*, s.name AS scope_name
            FROM dhcp_reservations r
            LEFT JOIN dhcp_scopes s ON r.scope_id = s.id
            ORDER BY r.id ASC;
            """
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


@router.post("/reservations/add")
def add_dhcp_reservation(req: DhcpReservationRequest):
    try:
        norm_mac = normalize_mac(req.mac_address)
        ip_obj = ipaddress.IPv4Address(req.ip_address.strip())
        ip_str = str(ip_obj)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid MAC address or IPv4 address")

    raw_host = req.hostname.strip().lower()
    if raw_host:
        from dhcp_manager import HOSTNAME_RE
        if not HOSTNAME_RE.match(raw_host):
            raise HTTPException(status_code=400, detail="Invalid hostname (use alphanumeric and hyphens only)")
    clean_host = raw_host

    try:
        parsed_opts = json.loads(req.custom_options_json or "{}")
        if not isinstance(parsed_opts, dict):
            raise ValueError()
    except Exception:
        raise HTTPException(status_code=400, detail="custom_options_json must be a valid JSON object")

    conn = get_connection()
    try:
        cur = conn.cursor()
        scope_id = req.scope_id
        scope_domain = "lan"

        if scope_id is None:
            cur.execute("SELECT id, subnet_cidr, domain_name FROM dhcp_scopes WHERE enabled = 1 ORDER BY id ASC;")
            for sc in cur.fetchall():
                if ip_obj in ipaddress.IPv4Network(sc["subnet_cidr"], strict=False):
                    scope_id = sc["id"]
                    scope_domain = sc["domain_name"] or "lan"
                    break
            if scope_id is None:
                raise HTTPException(status_code=400, detail="IP address does not belong to any enabled DHCP scope")
        else:
            cur.execute("SELECT id, subnet_cidr, domain_name FROM dhcp_scopes WHERE id = ?;", (scope_id,))
            sc = cur.fetchone()
            if not sc:
                raise HTTPException(status_code=404, detail="DHCP scope not found")
            if ip_obj not in ipaddress.IPv4Network(sc["subnet_cidr"], strict=False):
                raise HTTPException(status_code=400, detail=f"IP {ip_str} is outside scope subnet {sc['subnet_cidr']}")
            scope_domain = sc["domain_name"] or "lan"

        # Prevent conflicting IP assigned to another MAC
        cur.execute("SELECT mac_address FROM dhcp_reservations WHERE ip_address = ? AND mac_address != ?;", (ip_str, norm_mac))
        if cur.fetchone():
            raise HTTPException(status_code=409, detail=f"IP {ip_str} is already reserved for another MAC address")

        cur.execute(
            """
            INSERT INTO dhcp_reservations (scope_id, mac_address, ip_address, hostname, friendly_name, group_name, custom_options_json, enabled, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, datetime('now'))
            ON CONFLICT(mac_address) DO UPDATE SET
                scope_id = excluded.scope_id,
                ip_address = excluded.ip_address,
                hostname = excluded.hostname,
                friendly_name = excluded.friendly_name,
                group_name = excluded.group_name,
                custom_options_json = excluded.custom_options_json,
                enabled = 1;
            """,
            (
                scope_id,
                norm_mac,
                ip_str,
                clean_host,
                req.friendly_name.strip()[:100],
                req.group_name.strip()[:32] or "default",
                json.dumps(parsed_opts),
            ),
        )

        # Register in local_dns immediately if hostname provided & auto_dns enabled
        cfg = get_dhcp_settings(conn)
        if cfg["auto_dns"] and clean_host:
            fqdn = f"{clean_host}.{scope_domain}".lower()
            cur.execute(
                """
                INSERT INTO local_dns (domain, ip_address, record_type, is_wildcard, enabled, source, created_at)
                VALUES (?, ?, 'A', 0, 1, 'dhcp', datetime('now'))
                ON CONFLICT(domain) DO UPDATE SET ip_address = excluded.ip_address, enabled = 1
                WHERE local_dns.source = 'dhcp';
                """,
                (fqdn, ip_str),
            )

        conn.commit()
    finally:
        conn.close()

    generate_dhcp_configs("RELOAD_HOSTS")
    sync_config_from_db()
    schedule_blocky_restart()
    return {"success": True, "mac_address": norm_mac, "ip_address": ip_str}


@router.delete("/reservations/{res_id}")
def delete_dhcp_reservation(res_id: int):
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM dhcp_reservations WHERE id = ?;", (res_id,))
        conn.commit()
    finally:
        conn.close()
    generate_dhcp_configs("RELOAD_HOSTS")
    return {"success": True}


@router.get("/scopes")
def list_dhcp_scopes():
    ensure_default_scope()
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM dhcp_scopes ORDER BY id ASC;")
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


@router.post("/scopes/add")
def add_dhcp_scope(req: DhcpScopeRequest):
    net, start, end, gw = _validate_scope_payload(req)
    dom = sanitize_hostname(req.domain_name) or "lan"
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO dhcp_scopes (
                name, interface, subnet_cidr, start_ip, end_ip, gateway, dns_servers,
                domain_name, lease_time_sec, unknown_mac_policy, quarantine_scope_id,
                group_name, enabled, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'));
            """,
            (
                req.name.strip(),
                req.interface.strip(),
                net,
                start,
                end,
                gw,
                req.dns_servers.strip(),
                dom,
                req.lease_time_sec,
                req.unknown_mac_policy,
                req.quarantine_scope_id,
                req.group_name.strip() or "default",
                1 if req.enabled else 0,
            ),
        )
        conn.commit()
        new_id = cur.lastrowid
    finally:
        conn.close()

    generate_dhcp_configs("RELOAD_FULL")
    return {"success": True, "id": new_id}


@router.put("/scopes/{scope_id}")
def update_dhcp_scope(scope_id: int, req: DhcpScopeRequest):
    net, start, end, gw = _validate_scope_payload(req, exclude_id=scope_id)
    dom = sanitize_hostname(req.domain_name) or "lan"
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE dhcp_scopes SET
                name = ?, interface = ?, subnet_cidr = ?, start_ip = ?, end_ip = ?,
                gateway = ?, dns_servers = ?, domain_name = ?, lease_time_sec = ?,
                unknown_mac_policy = ?, quarantine_scope_id = ?, group_name = ?, enabled = ?
            WHERE id = ?;
            """,
            (
                req.name.strip(),
                req.interface.strip(),
                net,
                start,
                end,
                gw,
                req.dns_servers.strip(),
                dom,
                req.lease_time_sec,
                req.unknown_mac_policy,
                req.quarantine_scope_id,
                req.group_name.strip() or "default",
                1 if req.enabled else 0,
                scope_id,
            ),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="DHCP scope not found")
        conn.commit()
    finally:
        conn.close()

    generate_dhcp_configs("RELOAD_FULL")
    return {"success": True}


@router.delete("/scopes/{scope_id}")
def delete_dhcp_scope(scope_id: int):
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM dhcp_scopes WHERE id = ?;", (scope_id,))
        conn.commit()
    finally:
        conn.close()
    generate_dhcp_configs("RELOAD_FULL")
    return {"success": True}


@router.get("/options")
def list_dhcp_options():
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM dhcp_options ORDER BY option_code ASC;")
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


@router.post("/options/add")
def add_dhcp_option(req: DhcpOptionRequest):
    clean_val = req.option_value.replace("\n", "").replace("\r", "").strip()
    if not clean_val:
        raise HTTPException(status_code=400, detail="Option value cannot be empty")
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO dhcp_options (scope_id, option_code, option_name, option_value, value_type, enabled)
            VALUES (?, ?, ?, ?, ?, 1);
            """,
            (req.scope_id, req.option_code, req.option_name.strip(), clean_val, req.value_type.strip()),
        )
        conn.commit()
    finally:
        conn.close()
    generate_dhcp_configs("RELOAD_FULL")
    return {"success": True}


@router.delete("/options/{opt_id}")
def delete_dhcp_option(opt_id: int):
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM dhcp_options WHERE id = ?;", (opt_id,))
        conn.commit()
    finally:
        conn.close()
    generate_dhcp_configs("RELOAD_FULL")
    return {"success": True}


@router.post("/scan-rogue")
def scan_rogue_dhcp():
    res = send_sidecar_command("SCAN_ROGUE", timeout=5.0)
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('dhcp_last_rogue_scan', datetime('now'));")
        conn.commit()
    finally:
        conn.close()
    return res
