import os
import sys
import asyncio
import sqlite3
import threading
import http.server
import socketserver
from pathlib import Path
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

BASE_DIR = Path(__file__).resolve().parent


sys.path.insert(0, str(BASE_DIR))
sys.path.insert(0, str(BASE_DIR / "routes"))

from database import init_db
from seed_data import seed_initial_data
from tls_manager import ensure_tls_certificates
from retention import start_retention_scheduler
from benchmark import start_benchmark_scheduler
from auth import is_setup_completed, decode_access_token
from routing_cache import reload_routing_cache

# Import routers
from api_auth import router as auth_router
from api_stats import router as stats_router
from api_logs import router as logs_router
from api_blocklists import router as blocklists_router
from api_rules import router as rules_router
from api_devices import router as devices_router
from api_local_dns import router as local_dns_router
from api_routing import router as routing_router
from api_upstreams import router as upstreams_router
from api_tools import router as tools_router
from api_control import router as control_router
from api_backup import router as backup_router
from api_services import router as services_router
from api_dhcp import router as dhcp_router

PUBLIC_DIR = BASE_DIR.parent / "public"
HTTP_PORT = int(os.getenv("HTTP_PORT", "3000"))
HTTPS_PORT = int(os.getenv("HTTPS_PORT", "3443"))
ENABLE_HTTPS = os.getenv("ENABLE_HTTPS", "true").lower() == "true"

APP_VERSION = "v1.6.0"

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    print("==================================================")
    print(f"          BlockyDNS Hub {APP_VERSION}")
    print("==================================================")
    print("[Server] Initializing BlockyDNS Hub database & schema...")
    try:
        init_db()
        seed_initial_data()
        from blocky_client import sync_config_from_db
        sync_config_from_db()
    except sqlite3.DatabaseError as err:
        err_msg = str(err).lower()
        if any(w in err_msg for w in ["malformed", "file is not a database", "corrupt"]):
            print(f"[DB ALERT] Corrupt database encountered ({err}). Auto-recovering clean database...")
            from database import recover_corrupt_database
            recover_corrupt_database()
            init_db()
            seed_initial_data()
            from blocky_client import sync_config_from_db
            sync_config_from_db()
        else:
            raise
    reload_routing_cache()
    try:
        from dhcp_manager import ensure_default_scope, generate_dhcp_configs, sync_leases_from_file
        ensure_default_scope()
        generate_dhcp_configs("RELOAD_FULL")
        sync_leases_from_file()
    except Exception as dhcp_err:
        print(f"[DHCP] Init note: {dhcp_err}")
    start_retention_scheduler()
    start_benchmark_scheduler()
    try:
        from blocky_client import restart_blocky_container
        asyncio.create_task(restart_blocky_container())
    except Exception:
        pass
    yield
    # Shutdown
    print("[Server] Shutting down BlockyDNS Hub...")

app = FastAPI(title="BlockyDNS Hub", version="1.0.0", lifespan=lifespan)

# Compression Middleware: gzip responses >= 1000 bytes
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Hardened CORS: Disallow wildcard origin with credentials to prevent Cross-Site Hijacking
cors_origins_env = os.getenv("CORS_ALLOWED_ORIGINS", "")
explicit_origins = [o.strip() for o in cors_origins_env.split(",") if o.strip()] if cors_origins_env else [
    f"http://localhost:{HTTP_PORT}",
    f"https://localhost:{HTTPS_PORT}",
    f"http://127.0.0.1:{HTTP_PORT}",
    f"https://127.0.0.1:{HTTPS_PORT}",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=explicit_origins,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "PUT", "OPTIONS"],
    allow_headers=["*"],
)

# Hardened Security Headers Middleware (Pure ASGI to avoid BaseHTTPMiddleware EndOfStream on client disconnect)
class SecurityHeadersMiddleware:
    """Pure ASGI middleware that injects hardened security headers on HTTP responses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["X-XSS-Protection"] = "1; mode=block"
                headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
                headers["Pragma"] = "no-cache"
            await send(message)

        await self.app(scope, receive, send_with_security_headers)


app.add_middleware(SecurityHeadersMiddleware)

# Include all API routers
app.include_router(auth_router)
app.include_router(stats_router)
app.include_router(logs_router)
app.include_router(blocklists_router)
app.include_router(rules_router)
app.include_router(devices_router)
app.include_router(local_dns_router)
app.include_router(routing_router)
app.include_router(upstreams_router)
app.include_router(tools_router)
app.include_router(control_router)
app.include_router(backup_router)
app.include_router(services_router)
app.include_router(dhcp_router)

# Mount static frontend assets
app.mount("/css", StaticFiles(directory=str(PUBLIC_DIR / "css")), name="css")
app.mount("/js", StaticFiles(directory=str(PUBLIC_DIR / "js")), name="js")

@app.get("/favicon.ico")
@app.get("/favicon.svg")
def get_favicon():
    return FileResponse(str(PUBLIC_DIR / "favicon.svg"), media_type="image/svg+xml")

@app.get("/login")
def login_page(request: Request):
    token = request.cookies.get("blockydns_token")
    if token and decode_access_token(token) and is_setup_completed():
        return RedirectResponse(url="/")
    return FileResponse(str(PUBLIC_DIR / "login.html"))

@app.get("/")
def index_page(request: Request):
    if not is_setup_completed():
        return RedirectResponse(url="/login")
    token = request.cookies.get("blockydns_token")
    if not token or not decode_access_token(token):
        resp = RedirectResponse(url="/login")
        if token:
            resp.delete_cookie("blockydns_token", path="/")
        return resp
    return FileResponse(str(PUBLIC_DIR / "index.html"))

# Background HTTP to HTTPS Redirector
def start_http_redirect_server():
    class RedirectHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.close_connection = True
            import re
            import ipaddress
            raw_host = self.headers.get("Host", "localhost").split(":")[0].strip().lower()
            is_valid = False
            if raw_host in ("localhost", "router.lan", "local", "blocky", "hub"):
                is_valid = True
            elif re.match(r"^[a-zA-Z0-9\.\-]+$", raw_host):
                try:
                    ip = ipaddress.ip_address(raw_host)
                    if ip.is_private or ip.is_loopback:
                        is_valid = True
                except ValueError:
                    if any(raw_host.endswith(s) for s in [".lan", ".local", ".home", ".internal"]):
                        is_valid = True
            if not is_valid:
                raw_host = "localhost"
            clean_path = self.path.split("\r")[0].split("\n")[0]
            target_url = f"https://{raw_host}:{HTTPS_PORT}{clean_path}"
            self.send_response(301)
            self.send_header("Location", target_url)
            self.send_header("Connection", "close")
            self.end_headers()

        def do_HEAD(self):
            self.do_GET()

        def do_POST(self):
            self.do_GET()

        def log_message(self, format, *args):
            # Suppress console logging to prevent spam and unnecessary I/O
            pass

    try:
        socketserver.TCPServer.allow_reuse_address = True
        with socketserver.TCPServer(("", HTTP_PORT), RedirectHandler) as httpd:
            print(f"[Redirect] HTTP server listening on port {HTTP_PORT} -> Redirecting to HTTPS {HTTPS_PORT}")
            httpd.serve_forever(poll_interval=1.0)
    except Exception as e:
        print(f"[Redirect] Note: HTTP redirect server on port {HTTP_PORT} could not start: {e}")

if __name__ == "__main__":
    cert_file, key_file = ensure_tls_certificates()

    # Start HTTP redirect in daemon thread
    redirect_thread = threading.Thread(target=start_http_redirect_server, daemon=True)
    redirect_thread.start()

    print(f"\n=======================================================")
    print(f"[SECURE] BlockyDNS Hub Starting with End-to-End HTTPS Encryption")
    print(f"   HTTPS URL:  https://localhost:{HTTPS_PORT}")
    print(f"   HTTP URL:   http://localhost:{HTTP_PORT} (Redirects to HTTPS)")
    print(f"   Certificate: {cert_file}")
    print(f"=======================================================\n")

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=HTTPS_PORT,
        ssl_certfile=cert_file if ENABLE_HTTPS else None,
        ssl_keyfile=key_file if ENABLE_HTTPS else None,
        log_level="info"
    )
