#!/usr/bin/env python3
"""
BlockyDNS DHCP Sidecar Supervisor (dnsmasq DHCP-only mode, port=0).
Runs with network_mode: host inside Proxmox LXC / Linux Docker so L2 DHCP
broadcasts reach dnsmasq while blocky and hub stay isolated on blocky-net.
Communicates with hub solely via /app/data/dhcp/ (config, leases, reload.sock).
"""

import json
import os
import signal
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

APP_VERSION = os.getenv("APP_VERSION", "v1.6.0")
DATA_DIR = Path(os.getenv("DATA_DIR", "/app/data"))
DHCP_DIR = DATA_DIR / "dhcp"
CONF_PATH = DHCP_DIR / "dhcp.conf"
HOSTS_PATH = DHCP_DIR / "dhcp.hosts"
OPTS_PATH = DHCP_DIR / "dhcp.opts"
LEASES_PATH = DHCP_DIR / "dnsmasq.leases"
STATE_PATH = DHCP_DIR / "state.json"
SOCK_PATH = DHCP_DIR / "reload.sock"

proc: subprocess.Popen | None = None
last_error: str | None = None
running = True


def ensure_files() -> None:
    DHCP_DIR.mkdir(parents=True, exist_ok=True)
    for p in (HOSTS_PATH, OPTS_PATH, LEASES_PATH):
        if not p.exists():
            p.touch()
    if not CONF_PATH.exists():
        CONF_PATH.write_text("port=0\n", encoding="utf-8")
    if not STATE_PATH.exists():
        STATE_PATH.write_text(json.dumps({"enabled": False}), encoding="utf-8")


def read_enabled() -> bool:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        return bool(data.get("enabled", False))
    except Exception:
        return False


def stop_dnsmasq() -> None:
    global proc
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    proc = None


def start_dnsmasq() -> tuple[bool, str | None]:
    global proc, last_error
    stop_dnsmasq()
    if not read_enabled():
        last_error = None
        return True, None

    # Validate syntax before starting
    test_res = subprocess.run(
        ["dnsmasq", "--test", f"--conf-file={CONF_PATH}"],
        capture_output=True,
        text=True,
    )
    if test_res.returncode != 0:
        last_error = (test_res.stderr or test_res.stdout or "dnsmasq config syntax error").strip()
        print(f"[DHCP] Config test failed: {last_error}", flush=True)
        return False, last_error

    proc = subprocess.Popen(
        ["dnsmasq", "--keep-in-foreground", "--user=root", f"--conf-file={CONF_PATH}"],
        stdout=sys.stdout,
        stderr=sys.stderr,
    )
    time.sleep(0.35)
    if proc.poll() is not None:
        last_error = f"dnsmasq exited immediately with code {proc.returncode}"
        print(f"[DHCP] {last_error}", flush=True)
        proc = None
        return False, last_error

    last_error = None
    print(f"[DHCP] dnsmasq started (PID {proc.pid})", flush=True)
    return True, None


def reload_hosts_only() -> tuple[bool, str | None]:
    global proc
    if proc is not None and proc.poll() is None:
        proc.send_signal(signal.SIGHUP)
        print("[DHCP] Sent SIGHUP to dnsmasq (hosts/options reloaded)", flush=True)
        return True, None
    return start_dnsmasq()


def scan_rogue_dhcp(timeout_sec: float = 2.0) -> list[dict]:
    """Send a passive DHCPDISCOVER broadcast to detect other DHCP servers on the LAN."""
    found = []
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.settimeout(timeout_sec)
        sock.bind(("0.0.0.0", 0))

        xid = os.urandom(4)
        mac = b"\x02\x42\xac\x11\x00\xfe"  # Locally administered probe MAC
        pkt = bytearray(236)
        pkt[0] = 1  # BOOTREQUEST
        pkt[1] = 1  # Ethernet
        pkt[2] = 6  # HW len
        pkt[4:8] = xid
        pkt[10:12] = b"\x80\x00"  # Broadcast flag
        pkt[28:34] = mac
        magic_cookie = b"\x63\x82\x53\x63"
        options = b"\x35\x01\x01\xff"  # Option 53 = DHCPDISCOVER, End
        sock.sendto(bytes(pkt) + magic_cookie + options, ("255.255.255.255", 67))

        deadline = time.time() + timeout_sec
        seen_ips = set()
        while time.time() < deadline:
            try:
                data, addr = sock.recvfrom(1024)
                if len(data) > 240 and data[4:8] == xid:
                    server_ip = addr[0]
                    if server_ip not in seen_ips:
                        seen_ips.add(server_ip)
                        yiaddr = ".".join(str(b) for b in data[16:20])
                        found.append({"server_ip": server_ip, "offered_ip": yiaddr})
            except socket.timeout:
                break
    except Exception as err:
        print(f"[DHCP] Rogue scan warning: {err}", flush=True)
    finally:
        if sock:
            sock.close()
    return found


def handle_command(cmd: str) -> dict:
    cmd = cmd.strip().upper()
    if cmd == "RELOAD_FULL":
        ok, err = start_dnsmasq()
        return {"ok": ok, "error": err, "running": proc is not None and proc.poll() is None}
    elif cmd == "RELOAD_HOSTS":
        ok, err = reload_hosts_only()
        return {"ok": ok, "error": err, "running": proc is not None and proc.poll() is None}
    elif cmd == "STOP":
        stop_dnsmasq()
        return {"ok": True, "error": None, "running": False}
    elif cmd == "SCAN_ROGUE":
        servers = scan_rogue_dhcp()
        return {"ok": True, "servers": servers}
    elif cmd == "STATUS":
        is_up = proc is not None and proc.poll() is None
        return {
            "ok": True,
            "enabled": read_enabled(),
            "running": is_up,
            "pid": proc.pid if is_up else None,
            "error": last_error,
        }
    return {"ok": False, "error": f"Unknown command: {cmd}"}


def handle_signal(signum, frame):
    global running
    running = False
    stop_dnsmasq()


def main():
    print("==================================================", flush=True)
    print(f"      BlockyDNS DHCP Sidecar {APP_VERSION}", flush=True)
    print("==================================================", flush=True)
    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    ensure_files()
    if read_enabled():
        start_dnsmasq()
    else:
        print("[DHCP] DHCP server is currently disabled. Idling until enabled in UI.", flush=True)

    if SOCK_PATH.exists():
        SOCK_PATH.unlink()

    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(SOCK_PATH))
    os.chmod(str(SOCK_PATH), 0o666)
    srv.listen(8)
    srv.settimeout(1.0)

    while running:
        # Auto-restart dnsmasq if it died unexpectedly while enabled
        if read_enabled() and (proc is None or proc.poll() is not None):
            time.sleep(2.0)
            if read_enabled():
                start_dnsmasq()

        try:
            conn, _ = srv.accept()
        except socket.timeout:
            continue
        except OSError:
            break

        try:
            raw = conn.recv(1024).decode("utf-8", errors="replace")
            resp = handle_command(raw)
            conn.sendall(json.dumps(resp).encode("utf-8"))
        except Exception as err:
            try:
                conn.sendall(json.dumps({"ok": False, "error": str(err)}).encode("utf-8"))
            except Exception:
                pass
        finally:
            conn.close()

    stop_dnsmasq()
    srv.close()
    if SOCK_PATH.exists():
        SOCK_PATH.unlink()


if __name__ == "__main__":
    main()
