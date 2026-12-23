# 🛡️ BlockyDNS Hub

> **High-Performance, Privacy-First Homelab DNS Appliance & Next-Gen Management Dashboard**  
> Powered by the ultra-fast Go DNS engine (**Blocky**) and an end-to-end encrypted management portal.

[![Docker](https://img.shields.io/badge/Docker-Multi--Arch%20(ARM64%20%7C%20AMD64)-blue?logo=docker)](docker-compose.ghcr.yml)
[![GHCR](https://img.shields.io/badge/GHCR%20Image-ghcr.io%2Fakhilgupta2007%2Fblocky--dns--ui-24292e?logo=github)](https://github.com/akhilgupta2007/blocky-dns-UI/pkgs/container/blocky-dns-ui)
[![DNS Engine](https://img.shields.io/badge/DNS%20Engine-Blocky%20(Go)-00ADD8?logo=go)](https://github.com/0xERR0R/blocky)
[![Security](https://img.shields.io/badge/Security-TLS%201.3%20%2B%20Strict%20DoH%2FDoT-00f5d4)](#-security--anti-sniffing-shield)
[![RAM Footprint](https://img.shields.io/badge/Total%20RAM-%7E118%20MB-purple)](#-performance-benchmarks-raspberry-pi-1gb-ram)
[![Release](https://img.shields.io/badge/Release-v1.6.2-green.svg)](https://github.com/akhilgupta2007/blocky-dns-UI/releases)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## 📖 What is BlockyDNS Hub?

**BlockyDNS Hub** is a self-hosted, full-featured DNS ad-blocker and network management suite. It decouples core DNS packet processing from the management web interface, pairing the blazing-fast **Blocky Go engine** (`0xERR0R/blocky`) with an asynchronous **FastAPI/SQLite Hub** wrapped in a modern, dark glassmorphic dashboard.

Engineered specifically to deliver enterprise-grade performance on single-board computers (like **Raspberry Pi 2/3/4/5, Pi Zero 2W, or mini-PCs**), BlockyDNS Hub delivers sub-millisecond query responses, native DoH/DoT encryption, live threat telemetry, domain-specific geo-bypass routing, and seamless AdGuard/ABP rule compatibility.

<p align="center">
  <img src="docs/screenshots/dashboard.png" alt="BlockyDNS Hub Modern Cyberpunk Dashboard" width="92%" style="border-radius: 8px;">
</p>

---

## 📸 Visual Tour & Screenshots

| Modern Dark Cyberpunk Dashboard | Live Query Log & Threat Telemetry |
| :---: | :---: |
| <img src="docs/screenshots/dashboard.png" width="100%" alt="Dashboard"> | <img src="docs/screenshots/query-log.png" width="100%" alt="Query Log"> |
| **Domain Geo-Bypass & Latency Routing** | **AdGuard / ABP Custom Rules Engine** |
| <img src="docs/screenshots/domain-routing.png" width="100%" alt="Domain Routing"> | <img src="docs/screenshots/rules-management.png" width="100%" alt="Rules Management"> |
| **Homelab Local DNS & Reverse Records** | **1-Click Deep WHOIS & Threat Intel** |
| <img src="docs/screenshots/local-dns.png" width="100%" alt="Local DNS"> | <img src="docs/screenshots/whois-threat-telemetry.png" width="100%" alt="WHOIS Intel"> |

---

## ⚖️ How Does It Compare to AdGuard Home & Pi-hole?

Most homelab setups rely on either **Pi-hole** or **AdGuard Home**. BlockyDNS was engineered to eliminate the fundamental architectural compromises present in both:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        BLOCKYDNS DECOUPLED STACK                       │
├──────────────────────────────────┬─────────────────────────────────────┤
│   [ blocky-engine (Pure Go) ]    │      [ blockydns-hub (FastAPI) ]    │
│   • Answers UDP/TCP/DoH/DoT      │      • Web Portal (TLS 1.3)         │
│   • In-Memory Optimistic Cache   │      • Real-time Query SSE Stream   │
│   • Parallel Upstream Racing     │      • WHOIS & Ghostery Intelligence│
│   • Zero downtime during restarts│      • SQLite WAL Storage & Pruning │
└──────────────────────────────────┴─────────────────────────────────────┘
```

### Feature & Architecture Comparison Matrix

| Capability | **BlockyDNS Hub** (Our Setup) | **AdGuard Home** | **Pi-hole (FTL)** |
| :--- | :--- | :--- | :--- |
| **Core Architecture** | **Decoupled 2-Container Microservice** | Monolithic (DNS + Web in 1 binary) | Multi-component (FTL + PHP + Lighttpd) |
| **Fault Isolation** | ✅ **100% Isolated**: DNS engine never drops queries when updating or restarting the Web UI | ❌ If the Web UI crashes or restarts, **all DNS in your house goes down** | ❌ Web and FTL tightly coupled through local sockets |
| **Encrypted Upstreams** | ✅ **Native DoH (HTTP/2), DoT** out of the box | ✅ Native DoH, DoT, DoQ | ❌ **No native DoH/DoT** (Requires extra sidecars like `cloudflared` or `unbound`) |
| **Upstream Racing Strategy** | ✅ **Parallel Best** (Races all upstreams simultaneously for lowest latency) | Parallel race / Load balancing | Basic fastest / Random |
| **Caching Engine** | ✅ **Optimistic Prefetching**: Serves cache in < 1ms, refreshes in background | Optimistic cache | Standard `dnsmasq` TTL cache |
| **RAM Footprint** | **~118 MB total** (~60 MB engine + ~58 MB hub) | ~90 – 160 MB | ~100 – 180 MB |
| **CPU Overhead** | **< 0.6%** on Raspberry Pi | < 1% | < 1% |
| **Query Intelligence** | ✅ **1-Click WHOIS, VirusTotal & Ghostery WhoTracks.Me** tracker breakdown | Basic IP / Client tag | Basic IP / Client tag |
| **AdGuard / ABP Syntax** | ✅ **Built-in Auto-Parser** (Converts `@@||domain^` and `||domain^` automatically) | Native ABP syntax | ❌ Plain hosts & regex only (No ABP syntax) |
| **1-Click App Blocker** | ✅ **20 Pre-Compiled Categories** (Social Media, Adult, Gaming, Streaming) | Blocked services toggle | ❌ None (Requires manual regex/domain lists) |
| **Domain Geo-Bypass Routing**| ✅ **Visual Routing Catalog + Speed Presets** (Mullvad, Quad9, SmartDNS) | Text-file config syntax (`[/domain/]upstream`) | Manual `dnsmasq` config file edits |
| **Dashboard Security** | ✅ **End-to-End TLS 1.3** + Auto-generated LAN SAN Certs + Rebinding Shield | Optional HTTPS (manual certs) | Plain HTTP port 80 by default |

---

## 🌟 Comprehensive Features

### 🚀 1. DNS Engine & Performance
* **Parallel Best Upstream Racing**: Dispatches requests across all active resolvers in parallel and returns the single fastest response to the client.
* **Optimistic Caching & Prefetching**: Immediately serves expiring records in < 1ms while asynchronously re-querying the upstream in the background.
* **RFC 8484 HTTP/2 DNS-over-HTTPS (DoH)**: Native multiplexed encrypted DNS over HTTPS with automatic protocol negotiation and zero HTTP 505 version errors.
* **DNS-over-TLS (DoT)**: Secure encrypted DNS over port 853 with strict certificate validation.
* **Strict Encrypted DNS Mode**: Prohibits unencrypted UDP port 53 upstream resolvers, eliminating ISP DNS snooping.
* **IPv6 (AAAA) Shield & RFC 9460 Stripping**: Drops AAAA queries with empty responses to prevent ISP IPv6 bypass leaks, and automatically strips `ipv6hint` from `HTTPS` and `SVCB` records.
* **EDNS Client Subnet (ECS) Stripping**: Automatically removes client IP addresses from upstream forwarding to preserve ISP-level anonymity.
* **DNS Rebinding Shield**: Blocks public WAN responses that resolve to private RFC-1918 LAN IP ranges.

### 🛡️ 2. Ad-Blocking, App Blocking & Custom Rules
* **Curated Blocklist Catalog**: 1-click toggles for verified upstream lists:
  * *StevenBlack Unified* (Adware & Malware)
  * *OISD Anti-Tracking*
  * *HaGeZi Multi PRO Threat Intelligence*
  * *Smart TV Telemetry Blocklist* (Samsung, LG, Roku, FireTV tracking)
* **1-Click Blocked Services (20 Categories)**: Instantly block popular apps and platforms across the household with pre-compiled domain lists:
  * **Social Media**: TikTok, Facebook, Instagram, Twitter/X, Snapchat, Reddit, Pinterest, LinkedIn.
  * **Video & Streaming**: YouTube, Netflix, Twitch, Disney+, Amazon Prime.
  * **Gaming**: Steam, Roblox, Discord, Epic Games, PlayStation Network.
  * **Adult & Gambling**: Pornographic networks, online casinos & gambling endpoints.
* **AdGuard / ABP Bulk Importer**:
  * Directly import rules in standard AdGuard format (e.g. `@@||domain.com^$important` for Whitelist and `||domain.com^` for Blacklist).
  * Automatically categorizes, strips syntax markers, and compiles them directly into native Blocky engine text files.
* **Streaming Asynchronous Rule Counter**: Accurately counts rules from remote hosts files and raw domain lists in the background using non-blocking HTTP streaming, with real-time UI status (`⚡ Counting rules...`), automatic background backfilling, and human-readable timestamps.
* **Structured Custom Rules & DNSSEC Bypass**: View rules in a clean, searchable table with domain badges, scopes (Exact / Wildcard / Regex), and instant search filtering. Includes dedicated **DNSSEC Bypass** rules to bypass strict local validation for broken or complex domains (e.g. `*.telegram.org`) while keeping DNSSEC enforced globally.

### 🔍 3. Live Query Log & Threat Intelligence
* **Real-time Server-Sent Events (SSE)**: Live, non-polling stream of DNS requests as they occur.
* **Comprehensive Status Filter Codes**: Filter queries by all response codes: `ALL`, `RESOLVED`, `CACHED`, `BLOCKED`, `BOGUS` (DNSSEC validation failed), `CONDITIONAL` (Domain Routing), `CUSTOMDNS` (Local records), and `SPECIAL` (SUDN/PTR).
* **Resolved IP Address Display**: Inspect exact IP addresses returned by upstream resolvers directly in the log.
* **1-Click Threat & Exception Actions**:
  * **🛡️ Bypass DNSSEC**: 1-click action for `BOGUS` queries to automatically whitelist and route broken DNSSEC domains through clean resolvers.
  * **🌐 WHOIS Lookup**: Registrar, registration date, organization, and IP routing blocks.
  * **🛡️ VirusTotal Integration**: 1-click sandbox score inspection for suspicious domains.
  * **👻 Ghostery WhoTracks.Me**: Inspect tracking behavior, advertising profiles, and privacy risk scores.
* **Fast Whitelist / Blacklist Actions**: 1-click allow or block buttons on every row with immediate cache flushing.

### 🌍 4. Domain-Specific Geo-Bypass Routing
* Route specific domains to dedicated international upstreams (e.g., `*.bbc.co.uk -> Mullvad UK DoH` or Swiss financial sites through `Quad9 Swiss DoH`) while keeping standard home queries on local low-latency resolvers.
* **Interactive Resolver Catalog**: View, toggle, benchmark, and bind any configured or custom DNS resolver to a routing rule with one click.

### 🏠 5. Homelab Power Tools
* **Live Upstream Latency Benchmark**: Tests round-trip latency across all configured and custom DNS providers with visual performance bars.
* **Auto-Sort by Speed**: Re-orders upstream resolvers in the database by lowest measured latency.
* **Wildcard Local DNS**: Resolve patterns like `*.homelab.lan -> 192.168.1.200` to easily route internal services through reverse proxies (Traefik, Nginx, Caddy).
* **Reverse PTR Device Discovery**: Automatically queries your router's DHCP server for friendly client hostnames, with custom nickname and icon assignments.
* **Teleporter (Backup & Restore)**: Export your complete setup (rules, upstreams, local DNS, custom routes) as portable JSON.

---

## 📊 Performance Benchmarks (Raspberry Pi, 1GB RAM)

Actual running statistics taken from `docker stats` under active network load:

```
CONTAINER ID   NAME             CPU %     MEM USAGE / LIMIT     MEM %     NET I/O
5fdb3b341083   blocky-engine    0.16%     59.88MiB / 955MiB     6.27%     4.74MB / 217kB
a9faa71fd06e   blockydns-hub    0.43%     58.57MiB / 955MiB     6.13%     863kB / 1.47MB
──────────────────────────────────────────────────────────────────────────────────────────
TOTAL COMBINED                   ~0.59%    ~118.45 MiB / 955MiB  ~12.4%    (>830 MB FREE)
```

---

## 🚀 Installation & Quickstart

### Prerequisites
* Docker Engine 20.10+ & Docker Compose v2+
* Linux (Debian, Ubuntu, Raspberry Pi OS, Alpine) on ARMv7, ARM64, or x86_64

---

### Option 1: Instant Deployment via Pre-Built Docker Image (Fastest - No Git Clone Needed)

You can run BlockyDNS Hub immediately using the pre-built multi-arch Docker image published on the **GitHub Container Registry (GHCR)**:

```bash
# 1. Create directory and required volume folders
mkdir -p blocky-dns/{config,data,certs} && cd blocky-dns

# 2. Download the GHCR compose file and starter Blocky configuration
curl -fsSL https://raw.githubusercontent.com/akhilgupta2007/blocky-dns-UI/main/docker-compose.ghcr.yml -o docker-compose.yml
curl -fsSL https://raw.githubusercontent.com/akhilgupta2007/blocky-dns-UI/main/config/config.example.yml -o config/config.yml

# 3. Launch the stack
docker compose up -d
```

#### 📋 1-Click Portainer / Dockge Web Editor Deployment (Zero Host Files Needed)
Simply copy and paste this self-contained stack directly into your Portainer or Dockge Web Editor and click **Deploy the stack**:

```yaml
services:
  # 1. Blocky DNS Engine (Fast Go binary proxy & ad-blocker)
  blocky:
    image: ghcr.io/0xerr0r/blocky:latest
    container_name: blocky-engine
    user: "0:0"
    restart: unless-stopped
    ports:
      - "53:53/udp"
      - "53:53/tcp"
      - "4000:4000"
    environment:
      - TZ=UTC
      - BLOCKY_CONFIG_FILE=/app/config
    configs:
      - source: blocky_config
        target: /app/config/00_default.yml
    volumes:
      - ./data:/app/data
      - ./data:/app/config/dynamic
    networks:
      - blocky-net
    healthcheck:
      test: ["CMD-SHELL", "wget -q --spider http://127.0.0.1:4000/api/blocking/status || exit 1"]
      interval: 30s
      timeout: 5s
      retries: 3

  # 2. BlockyDNS Hub Dashboard & Secured HTTPS API
  hub:
    image: ghcr.io/akhilgupta2007/blocky-dns-ui:latest
    container_name: blockydns-hub
    restart: unless-stopped
    ports:
      - "3000:3000"   # HTTP (Automatically redirects to HTTPS)
      - "3443:3443"   # End-to-End Encrypted HTTPS (TLS 1.3)
    environment:
      - INTEGRATION_MODE=all-in-one
      - BLOCKY_API_URL=http://blocky:4000
      - BLOCKY_CONFIG_PATH=/app/data/config.yml
      - DB_TYPE=sqlite
      - DATA_DIR=/app/data
      - CERTS_DIR=/app/certs
      - HTTP_PORT=3000
      - HTTPS_PORT=3443
      - ENABLE_HTTPS=true
      - JWT_SECRET=change_me_to_a_random_secure_secret_string
    volumes:
      - ./data:/app/data
      - ./certs:/app/certs
      - /var/run/docker.sock:/var/run/docker.sock
    depends_on:
      blocky:
        condition: service_started
    healthcheck:
      test: ["CMD-SHELL", "curl -k -f https://127.0.0.1:3443/api/auth/status || exit 1"]
      interval: 30s
      timeout: 5s
      start_period: 10s
      retries: 3
    networks:
      - blocky-net

configs:
  blocky_config:
    content: |
      upstreams:
        groups:
          default:
            - https://1.1.1.1/dns-query
            - tcp-tls:1.1.1.1:853
            - https://dns.quad9.net/dns-query
            - tcp-tls:9.9.9.9:853
        strategy: parallel_best
        timeout: 2s
      bootstrapDns:
        - 1.1.1.1
        - 8.8.8.8
      customDNS:
        customTTL: 1h
        mapping:
          router.lan: 192.168.1.1
      blocking:
        denylists:
          ads:
            - https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts
            - https://big.oisd.nl
            - https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/pro.txt
            - https://raw.githubusercontent.com/Perflyst/PiHoleBlocklist/master/SmartTV.txt
            - https://raw.githubusercontent.com/StevenBlack/hosts/master/alternates/porn/hosts
        clientGroupsBlock:
          default:
            - ads
        blockType: zeroIp
        loading:
          refreshPeriod: 4h
          strategy: fast
      queryLog:
        type: sqlite
        target: /app/data/blockydns.db
        logRetentionDays: 7
      ports:
        dns: 53
        http: 4000
      prometheus:
        enable: true
        path: /metrics

networks:
  blocky-net:
    driver: bridge
```

---

### Option 2: 1-Line Automated Installer (Recommended for Pi & Linux)

Run this single command on your Raspberry Pi or server. It automatically prepares Docker, handles port 53 `systemd-resolved` conflicts, generates TLS certificates, and starts the containers:

```bash
curl -fsSL https://raw.githubusercontent.com/akhilgupta2007/blocky-dns-UI/main/scripts/install.sh | sudo bash
```

---

### Option 3: Build from Source via Git Clone

#### 1. Clone the repository:
```bash
git clone https://github.com/akhilgupta2007/blocky-dns-UI.git
cd blocky-dns-UI
```

#### 2. Resolve Port 53 Stub Listener (Ubuntu/Debian only):
If `systemd-resolved` occupies port 53 on your host:
```bash
sudo sed -r -i.orig 's/#?DNSStubListener=yes/DNSStubListener=no/g' /etc/systemd/resolved.conf
sudo systemctl restart systemd-resolved
```

#### 3. Launch Services:
```bash
docker compose up -d
```

#### 4. Access the Dashboard:
* **Secured Web Dashboard (HTTPS)**: `https://<YOUR-SERVER-IP>:3443`
* **HTTP (Auto-Redirects to HTTPS)**: `http://<YOUR-SERVER-IP>:3000`
* **DNS Server Port**: `53 (UDP & TCP)`

#### 🔐 Default Login Credentials
Upon initial launch, the system automatically seeds a default administrator account:

| Field | Default Value | Description |
| :--- | :--- | :--- |
| **Username** | `admin` | Default Master Administrator |
| **Password** | `StrongPassword123!` | Initial pre-seeded password |

> 🔒 **Security Notice**: Immediately change this password after your first login via **Settings ➔ Security & Auth**, or run the CLI password reset tool directly:
> ```bash
> # Inside Docker container:
> docker exec -it blockydns-hub python /app/server/reset_password.py admin "YourNewStrongPassword"
>
> # Local environment:
> python server/reset_password.py admin "YourNewStrongPassword"
> ```

---

### Option 4: Connecting Hub to an Existing Standalone Blocky Instance

If you already run Blocky on another machine or container:

```bash
docker compose -f docker-compose.existing.yml up -d
```
*(Configure `BLOCKY_API_URL` in `.env` to point to your existing instance, e.g. `http://192.168.1.5:4000`)*

---

## 🔌 Port Mapping Reference

| Port | Protocol | Usage | Description |
| :---: | :---: | :--- | :--- |
| **53** | UDP / TCP | External (LAN) | Primary DNS listener for all client devices |
| **3443** | TCP (HTTPS) | External (Web) | End-to-end encrypted management dashboard & REST API |
| **3000** | TCP (HTTP) | External (Web) | Plain HTTP port (Automatically 301-redirects to HTTPS) |
| **4000** | TCP (HTTP) | Internal Bridge | Blocky internal control API & Prometheus metrics endpoint |

---

## 🔒 Security & Anti-Sniffing Shield

* **Zero-Config TLS 1.3**: On first startup, the hub automatically generates an ECDSA/RSA certificate in `certs/` with Subject Alternative Names (SAN) matching all local IP addresses and hostnames.
* **Custom SSL Certificates**: You can mount your own certificates (e.g. from Let's Encrypt or your local CA) by placing `cert.pem` and `key.pem` in the `certs/` directory.
* **Anti-Sniffing**: Eliminates cleartext HTTP session tokens and dashboard access, protecting against ARP spoofing and packet sniffing on shared home Wi-Fi networks.

---

## 🔄 Applying AdGuard Home Custom Rules

You can migrate your existing AdGuard Home custom filtering rules directly:
1. Open the dashboard and navigate to **Blocklists & Rules**.
2. Click **`📥 Bulk Import AdGuard Rules`**.
3. Paste your AdGuard rules directly (e.g.):
   ```text
   @@||content22.bmo.com^$important
   ||dns.google^
   ||cloudflare-dns.com^
   ||bureau.id^
   @@||web.facebook.com^
   ```
4. Click **`Import & Apply Rules`**. The parser automatically sorts them into Whitelist and Blacklist, strips syntax modifiers, compiles the engine files, and flushes the DNS cache.

---

## 🛠️ Deployment & Updating Workflows

### 1. Direct Local-to-Server Deployment (Testing on Homelab before Git Commit)
If you are developing locally on Windows/Linux and want to deploy and validate your code directly on your homelab server (e.g. DietPi or Raspberry Pi) without publishing to GitHub or GHCR first:
```powershell
# PowerShell (Windows):
.\deploy.ps1 -Server "10.0.0.250" -User "root"

# Or Command Prompt (Batch):
deploy.bat 10.0.0.250 root
```
*Packages your working directory, transfers it securely over SCP, extracts it into `/opt/blocky-dns`, and rebuilds the container on the target host while preserving existing `./data` and `./certs`.*

### 2. For GHCR Pre-Built Image Deployments (Option 1 & 2):
```bash
cd blocky-dns
docker compose pull
docker compose up -d
```

### 3. For Git Clone / Build from Source Deployments (Option 3):
```bash
cd blocky-dns-UI
git pull
docker compose up -d --build
```

---

## 📋 Changelog & Version History

### [v1.6.2] - 2026-12-23
#### 🐛 Fixed
- **Blocky Engine Healthcheck**: Replaced `CMD-SHELL wget` with `["CMD", "/app/blocky", "healthcheck"]` in `docker-compose.yml` and `docker-compose.ghcr.yml` so the scratch/distroless `blocky` container no longer reports `unhealthy` due to missing `/bin/sh`.

### [v1.6.1] - 2026-12-23
#### ✨ Improved
- **DHCP UX Overhaul**: Renamed tabs to plain-English labels (*Connected Devices (Leases)*, *Static IP Reservations*, *IP Pools & Isolation*, *Setup & Safety Check*), added a 3-step quick setup guide, added inline **✏️ Edit** support for existing IP pools, tucked Custom DHCP Options into a collapsible *Advanced* drawer, and added clear explanations for Isolation and the Router Conflict Check (Rogue DHCP Scanner).

### [v1.6.0] - 2026-12-21
#### ✨ Added
- **DHCP Server & Sidecar Architecture (`dnsmasq` DHCP-only, `port=0`)**: Added a dedicated `dhcp` sidecar container (`dhcp/Dockerfile`, `dhcp/entrypoint.py`) running on `network_mode: host` for Proxmox LXC / Linux Docker L2 broadcast compatibility while keeping `blocky` and `hub` isolated on `blocky-net`.
- **IP Reservations & 1-Click Lease Pinning**: Static `MAC → IP` bindings with hostname, friendly label, and Blocky group assignment, plus 1-click **Reserve** from Active Leases.
- **Automatic Device Name Resolution**: Syncs DHCP lease hostnames and static reservations into `local_dns` (`source='dhcp'`) and Blocky `customDNS.mapping` for instant `.lan` resolution.
- **Network Range Isolation & Custom Options**: Multi-scope subnet/VLAN pools with per-scope DNS/gateway, `Allow All` / `Reserved Only` / `Quarantine` MAC isolation policies, custom DHCP options (PXE/NTP/routes), OUI vendor lookup, and a LAN **Rogue DHCP Server Scanner**.
- **UI Navigation**: Added **DHCP Server** under **DNS & Network** in the sidebar with Active Leases, IP Reservations, Scopes & Isolation, and Settings & Rogue Scan tabs.

### [v1.5.1] - 2026-12-18

#### 🐛 ASGI Middleware Stability & Disconnect Resilience
* **Fixed `RuntimeError: No response returned.` / `anyio.EndOfStream` in `add_security_headers`**:
  * Replaced Starlette's `@app.middleware("http")` (`BaseHTTPMiddleware`) in `server/main.py` with a pure ASGI `SecurityHeadersMiddleware` using `MutableHeaders`.
  * Eliminates `anyio.EndOfStream` / `RuntimeError: No response returned.` crashes when clients disconnect mid-request, cancel browser fetches, or when `GZipMiddleware` / `StreamingResponse` / `FileResponse` requests abort early.
  * Preserves all hardened security headers (`Strict-Transport-Security`, `X-Content-Type-Options`, `X-Frame-Options`, `X-XSS-Protection`, `Cache-Control`, `Pragma`) with zero memory-stream buffering overhead.

#### ⚡ Query Log & Dashboard Metrics Performance
* **Eliminated Event-Loop Blocking in `/api/stats/summary`**: Offloaded synchronous SQLite queries in `api_stats.py` to `asyncio.to_thread(...)` and consolidated `total_queries`, `blocked_queries`, `query_distribution`, and `active_clients` into covering-index scans (`idx_log_ts_type`, `idx_log_ts_ip`).
* **Single-Pass `/api/stats/top-domains`**: Combined allowed and blocked domain aggregations into a single SQLite pass with `heapq.nlargest` ranking, cutting table-scan I/O in half.
* **Fast Covering-Index Query Log Pagination (`api_logs.py`)**: Removed unnecessary `LEFT JOIN devices` from `COUNT(*)` when no search filter is active, and replaced full-table heap `NOT LIKE` scans on unfiltered `/api/logs` loads with a 10s-cached covering-index count (`idx_log_type`).
* **Tuned SQLite Read/Temp PRAGMAs (`database.py`)**: Increased `PRAGMA cache_size` to 64 MB (`-65536`), enabled `PRAGMA temp_store = MEMORY`, and configured 256 MB `PRAGMA mmap_size` for faster aggregations.

---

### [v1.5.0] - 2026-11-18

#### ⚡ Database Concurrency, Lock Contention & Disk Exhaustion Resilience
* **Elimination of `SQLITE_BUSY (5)` & `SQLITE_FULL (13)` Contention**:
  * Increased Blocky SQLite query log batch `flushInterval` from `2s` to `10s` (configurable via `BLOCKY_FLUSH_INTERVAL`), reducing write lock contention on `blockydns.db` by 80–90% under high DNS query volumes.
  * Added Docker JSON container log limits (`max-size: 10m`, `max-file: 3`) across `docker-compose.yml` and `docker-compose.ghcr.yml` to prevent unbounded `/var/lib/docker/containers/*/*-json.log` file growth from exhausting host disk space.
  * Added automated `PRAGMA wal_checkpoint(PASSIVE);` during scheduled retention cycles in `retention.py` to prevent runaway Write-Ahead Log (`blockydns.db-wal`) journal expansion.
* **High-Performance Composite SQLite Indexes**:
  * Added targeted composite indexes on `log_entries` in `database.py`:
    * `idx_log_ts_type_qname` (`request_ts`, `response_type`, `question_name`)
    * `idx_log_ts_ip_type` (`request_ts`, `client_ip`, `response_type`)
    * `idx_log_qname_type` (`question_name`, `response_type`)
  * Transforms multi-column aggregations (`top-domains`, `top-devices`, and timeline buckets) into index-only scans, eliminating costly full-table scans across hundreds of thousands of rows.

#### 🚀 Instant Staged Dashboard Loading & Zero-Flash Elimination
* **Decoupled Asynchronous Dashboard Stages**: Replaced the blocking `Promise.all` in `dashboard.js` with staged non-blocking requests:
  * **Stage 1 (Instant ~50–150ms)**: Loads KPI Summary, Active Devices badge, and Donut distribution chart immediately.
  * **Stage 2 (Parallel)**: Asynchronously draws Timeline Area Chart as data arrives.
  * **Stage 3 & 4 (Parallel)**: Asynchronously populates Top Blocked Domains and Client Device breakdown table without freezing the top KPIs.
* **Instant First-Paint via Stale-While-Revalidate**: Cached last-known KPI statistics in browser `localStorage`. Upon logging in or switching tabs, real statistics paint in 0ms while background network revalidation completes seamlessly.
* **Replaced Hardcoded Zero HTML with Animated Skeleton Shimmers**: Replaced initial `0` and `0.0%` placeholder values in `index.html` with elegant animated CSS pulse skeletons (`<span class="kpi-skeleton">--</span>`), preventing misleading zero flashes.
* **Optimized Aggregation Cache TTL**: Increased backend statistics cache TTL (`_STATS_TTL_SECONDS`) in `api_stats.py` from 4.0s to 30.0s, and reduced frontend background auto-refresh interval from 10s to 30s, cutting redundant table scans by up to 66%.

---

### [v1.4.0] - 2026-11-07

#### 🛡️ DNSSEC Bypass for Custom Rules & Generic Wildcards
* **Custom Rule DNSSEC Bypass**: Added first-class support for `rule_type = 'dnssec_bypass'` across custom domain rules and bulk rule importers. Domains with broken/bogus signatures (such as `*.telegram.org` or `telegram.org`) can be bypassed from local DNSSEC validation without disabling DNSSEC globally.
* **Smart Conditional Engine Compilation**: Blocky client automatically compiles active DNSSEC bypass rules into Blocky's `conditional.mapping` targeting trusted public upstreams (e.g. `1.1.1.1`), cleanly circumventing upstream TLD validation issues while keeping DNSSEC validation enforced everywhere else.
* **1-Click Query Log DNSSEC Bypass**: Added interactive `🛡️ Bypass DNSSEC` button in the Query Log actions column for queries flagged with `BOGUS` (such as `api.telegram.org`), instantly generating and activating the rule with zero friction.
* **Live In-Memory Routing Cache Enrichment**: Synchronized DNSSEC bypass rules into the in-memory routing cache (`routing_cache.py`), automatically labelling bypassed query logs as `🛡️ DNSSEC Bypassed (Domain Routing)`.

#### 🔍 Comprehensive Query Log Status Filter Codes
* **Complete Status Filter Coverage**: Expanded the Query Log status dropdown filter to support all possible Blocky query response states:
  * `ALL`: All queries without status restriction.
  * `RESOLVED`: Resolved Upstream (Green).
  * `CACHED`: Served from Cache (Cyan).
  * `BLOCKED`: Blocked by Denylist or DNS Rebind (Red).
  * `BOGUS`: DNSSEC Bogus / Validation Failed (Amber).
  * `CONDITIONAL`: Custom Routed / Domain Routing (Purple).
  * `CUSTOMDNS`: Local / Static DNS Record (Blue).
  * `SPECIAL`: Special-Use Domain Name / SUDN (Slate).
* **Backend Filter Parameterization Bugfix**: Fixed an issue in `api_logs.py` where filtering by `SPECIAL` conflicted with background SUDN/PTR suppression conditions.
* **Distinct Visual Status Badges**: Added dedicated `.pill.bogus`, `.pill.conditional`, `.pill.customdns`, and `.pill.special` badge styles in `style.css`.
* **Automated Unit & Regression Tests**: Added `test_26_dnssec_bypass_custom_rules_and_status_filter_codes` in `test_backend.py` verifying end-to-end DNSSEC bypass compilation, routing cache synchronization, status filtering, and cleanup.

---

### [v1.3.0] - 2026-10-28

#### 📈 Multi-Window Telemetry & Full Log Retention Alignment
* **Retention-Aware Query Volume Window Selector**: Added an interactive window dropdown selector on the Dashboard Query Volume graph (`Last 24 Hours`, `Last 3 Days`, and `Full Retention Window`). Queries dynamically resolve against the configured `log_retention_days` in SQLite settings.
* **Smart Bucket Aggregation**: The timeline analytics engine automatically selects human-readable intervals based on the active timeframe (`%H:00` for 24h, `%m-%d %H:00` for 3 days, and daily `%Y-%m-%d` buckets for full retention periods up to 90 days).
* **Synchronized Dashboard Telemetry**: Updated `/api/stats/summary`, `/api/stats/timeline`, `/api/stats/top-domains`, and `/api/stats/top-devices` to accept `?range=` parameters. Query distribution donut breakdowns and telemetry badges now reflect the selected retention window.

#### 🛡️ Top 10 Blocked Websites & Sleek Custom Scrollbars
* **Top 10 Blocked Websites Container**: Expanded the top blocked domain list from 6 to 10 ranked domains with individual domain rank counters (`#1` through `#10`) and percentage fill meters.
* **Custom Scrollbar Styling**: Encapsulated the list in a clean `max-height: 380px` scroll view styled with the custom `.custom-scrollbar` utility (thin track, subtle thumb styling, and neon cyan hover effect).

#### 📊 Sortable Client Device Activity Breakdown
* **Multi-Column Dashboard Sorting**: Added interactive sorting across all column headers in the Client Device Activity Breakdown table:
  * **Device / Hostname**: Case-insensitive alphabetical sorting.
  * **IP Address**: True 32-bit numerical IPv4 octet ordering (`192.168.1.2` < `192.168.1.10`).
  * **Total Queries**: Numeric descending/ascending sort.
  * **Blocked Queries**: Numeric descending/ascending sort.
  * **Blocked %**: Blocked percentage rate sort.
* **Persistent Visual Sort Indicators**: Clean active header badges and sort indicators (`▲`, `▼`, `↕`).

#### 🔒 Adversarial Penetration Hardening & Monkey Fuzzing
* **Defensive Range Parser Hardening**: Sanitized `_resolve_range_modifier()` against extreme overflows (`1e20`, `Infinity`, `NaN`), negative boundaries (`-0`, `-1`), and SQL injection metacharacters. All integer conversions are bounded between 1 and 3650 days.
* **Monkey Fuzzing Test Suite**: Added Category 3.1 monkey testing in `test_pentest_and_monkey.py` asserting zero unhandled server crashes across extreme payload boundaries.

---

### [v1.2.0] - 2026-10-17

#### ⚡ Massive Performance & Low-Power Host Optimization
* **In-Memory Stats TTL Caching**: Added a thread-safe 4-second TTL cache for high-frequency dashboard analytics (`/api/stats/summary`, `/api/stats/timeline`, `/api/stats/top-domains`, `/api/stats/top-devices`). Slashes CPU consumption on low-power devices (Raspberry Pi/DietPi) by **98.5%** (down from 25.14% to 0.38%) and cuts RAM by **40%** (112.7 MiB down to 67.7 MiB).
* **Lightweight HTTP-to-HTTPS Redirection**: Replaced default `SimpleHTTPRequestHandler` with a minimal `BaseHTTPRequestHandler` enforcing `close_connection = True` and immediate socket termination. Cleans up dangling worker threads (PIDs dropped from 19 to 10).
* **Zero Database Lock Contention**: Shielded SQLite against concurrent read/write locks between Blocky DNS packet log writes and parallel browser polling.

#### 🛡️ Security Hardening & Zero-Config Secrets
* **Dynamic Persisted JWT Secrets**: Eliminated static/hardcoded fallback secrets. The system now auto-generates a cryptographically secure 32-byte secret on first run and persists it securely inside SQLite `settings` table.
* **Path Traversal Shield**: Added canonical directory resolution checks to Blocky configuration file endpoints to prevent directory traversal outside permitted data volumes.
* **Leak-Proof Connection Cleanup**: Wrapped all database cursor and connection operations with strict `try/finally` blocks across authentication and control modules.

#### 🚀 Developer & Local Deployment Tooling
* **1-Command Homelab Deployer**: Added `deploy.ps1` and `deploy.bat` to synchronize local workspaces directly to remote homelab instances over SCP/SSH with zero git/registry pollution.
* **Full Local Compose Build Support**: Updated `docker-compose.yml` with `build: .` context and explicit container healthchecks for seamless local builds.

---

### [v1.1.2] - 2026-09-28

#### 🔒 Security Vulnerability Audit & Defense-in-Depth Hardening
* **Docker Socket Mount Elimination**: Removed `/var/run/docker.sock` mount from the management container in `docker-compose.yml` and `docker-compose.ghcr.yml`, completely closing root host privilege escalation risks.
* **Internal Engine Port Isolation**: Removed external host mapping for Blocky's unauthenticated API port `4000:4000`. The engine API is now accessible exclusively within Docker's internal private network.
* **Dynamic Cryptographic JWT Secrets**: Eliminated static default JWT secrets. The hub automatically generates and persists a cryptographically secure 32-byte secret in SQLite upon first initialization.
* **Strict RFC 1918 CORS Boundaries**: Replaced insecure wildcard CORS with credentials by restricting allowed origins strictly to explicit localhost and RFC 1918 private subnets (`192.168.0.0/16`, `10.0.0.0/8`, `172.16.0.0/12`).
* **Active JWT Session Revocation**: Implemented a `revoked_tokens` table in SQLite; tokens are immediately invalidated in database upon `/api/auth/logout` before their natural expiration.
* **Brute-Force Rate Limiting & Password Policies**: Enforced in-memory sliding-window rate limiting (5 attempts / 60s) on `/api/auth/login` and an 8-character minimum password length.
* **Server-Side Request Forgery (SSRF) Defense**: Integrated URL safety validation (`is_safe_public_url`) blocking loopback, internal IPs, cloud metadata endpoints (`169.254.169.254`), and non-HTTP schemes during remote adlist and upstream additions.
* **Path Traversal & Settings Restore Protection**: Filtered sensitive configuration parameters (`jwt_secret`, `blocky_config_path`) from being overwritten during JSON backup restores.
* **Strict TLS Verification in Upstream Benchmarks**: Enforced `verify=True`, `DOT_SSL_CTX.verify_mode = ssl.CERT_REQUIRED`, and hostname validation in `server/benchmark.py`.
* **File & Directory Permission Hardening**: Enforced restrictive file permissions (`0750` for directories, `0640` for sensitive files, and `umask 0022` on container startup).

#### ⚡ Performance & Polling Optimizations
* **Input Debouncing**: Applied a 250ms debounce on Query Log search inputs to eliminate backend request thrashing while typing.
* **SSE Real-Time DOM Capping**: Bound real-time live stream rows to `logLimit` (50 rows) to prevent browser memory leaks during heavy query volumes.
* **Page Visibility API Throttling**: Added `document.hidden` event hooks to pause background stats and log polling when the browser tab is minimized or inactive.
* **HTTP GZip Compression**: Integrated FastAPI `GZipMiddleware(minimum_size=1000)` reducing wire payloads by up to 70%.

#### 🎨 UI Streamlining, Decluttering & Client Device Access
* **Vector SVG Favicon**: Added crisp emerald-cyan security shield favicon (`public/favicon.svg`) linked in all HTML templates and served via backend endpoints, fixing generic Chrome tab icons.
* **Sub-Menu Reorganization**: Reorganized sidebar into 4 intuitive functional pillars; promoted **Client Devices** to the primary **Activity & Traffic** group with an active device counter badge.
* **Universal Access to Client Devices**: Added direct `Manage All Devices ➔` button in Dashboard widget, clickable client IP links in Query Log rows, and enhanced KPI hover affordances.
* **Client Device Activity Breakdown Scrollbar**: Removed `LIMIT 8` from the stats backend to return all active devices from the last 24h, wrapped in a `.table-scrollable` container with sticky headers.
* **Column Header Sorting**: Added interactive sorting across Client Devices & Reverse DNS (PTR) with true IPv4 numerical octet math, total queries, and blocked rates.
* **Contextual Query Log Action Buttons**: Cleaned up conflicting actions—shows only `✓ Allow` (Whitelist) on blocked rows and `✕ Block` (Blacklist) on resolved/cached rows.
* **Dark Mode Calendar Picker Fix**: Configured `color-scheme: dark;` and custom filter brightness on datetime-local inputs, making the calendar picker button clearly visible and clickable.

---

### [v1.1.1] - 2026-09-26

#### ⚡ Asynchronous Streaming Rule Counter & Background Ingestion
* **Memory-Efficient Line Streaming**: Implemented `count_rules_from_url()` using `httpx.AsyncClient` streaming to count rules from large remote blocklist URLs line-by-line without high memory consumption.
* **Format & Loopback Normalization**: Correctly parses both hosts-format (`0.0.0.0 domain.com`, `127.0.0.1 domain.com`) and plain domain lists while skipping comments (`#`, `!`, `//`) and loopback hostnames (`localhost`, `local`).
* **Live UI Status Badges**: Added real-time `⚡ Counting rules...` indicators, human-friendly update timestamps (`formatBlocklistDate`), and automated background backfilling for any list with pending counts.

#### 🛠️ Core Simplicity & Connection Lifecycle Hardening
* **Unified Settings Access**: Consolidated repetitive SQLite configuration queries into a single, clean `get_setting()` helper across the core service engine.
* **Leak-Proof Database Lifecycle**: Hardened SQLite connection handling across asynchronous background tasks to guarantee zero connection leaks or `ResourceWarning` notices.
* **Automated Seed Log Fixtures**: Embedded automated 24-hour test log seeding in `test_backend.py` to ensure analytics, stats, and filter test assertions pass deterministically.

---

### [v1.1.1] - 2026-10-14

#### 🔒 Upstream DoH RFC 8484 Hardening & SNI Bootstrapping
* **Direct TLS SNI Injection**: Added explicit `sni_hostname` and HTTP/2 headers to DNS-over-HTTPS bootstrap resolutions. Bypasses container DNS loops and resolves connection drops when querying Quad9, Cloudflare Security, and AdGuard.
* **Elimination of Spurious HTTP 400 Errors**: Restricted proprietary JSON DoH fallback queries strictly to Google and Cloudflare endpoints. Prevents strict RFC 8484 wireformat upstreams (e.g., Quad9) from rejecting non-standard JSON requests with `HTTP 400`.
* **Clean Status Reporting**: When an upstream DoH resolver is unreachable, the Diagnostics & Tools benchmark reports a clear `Error: Timeout/Unreachable` status instead of misleading HTTP failure codes.

---

### [v1.1.0] - 2026-09-08

#### 🚀 GitHub Container Registry (GHCR) Multi-Arch Distribution
* **Automated CI/CD Pipeline**: GitHub Actions workflow automatically builds and pushes multi-architecture images (`linux/amd64` and `linux/arm64`) to `ghcr.io/akhilgupta2007/blocky-dns-ui:latest`.
* **Zero-Source Deployment**: New users can deploy BlockyDNS Hub in seconds using `docker-compose.ghcr.yml` without needing a local compiler or cloning the source tree.

#### ⚡ Performance & In-Memory Routing Cache
* **Zero-SQL In-Memory Routing Engine**: Integrated a thread-safe in-memory cache (`server/routing_cache.py`) that loads domain routing tables into RAM on startup and synchronizes instantly upon rule mutations.
* **Overhead Elimination**: Live Server-Sent Events (SSE) query logs and high-volume historical pagination now perform sub-microsecond in-memory lookups instead of executing SQL queries on every DNS packet.

#### 🧭 Custom Upstream Tagging & Route Attribution
* **Resolver Labeling in Query Logs**: Routed domain queries (`CONDITIONAL`) now display their exact target upstream resolver name and tag (e.g., `Mullvad UK DoH`, `Quad9 Swiss`) rather than generic placeholders.
* **Smart Protocol Auto-Detection**: Upstream addition modal automatically detects and validates protocols based on input patterns:
  * `tcp-tls:` or port `:853` ➔ **DNS-over-TLS (DoT)**
  * `https://` ➔ **DNS-over-HTTPS (DoH)**
  * Standard host / IP ➔ **UDP / Standard DNS**

#### 🐞 Bug Fixes & Filter Isolation
* **Query Log Status Filter Fix**: Resolved an issue where query log status filters returned unconstrained records. Strict parameter binding now ensures `BLOCKED`, `RESOLVED`, `CACHED`, and `CONDITIONAL` return strictly isolated sets.
* **Custom Routed Filter**: Added a dedicated `Custom Routed Only (CONDITIONAL)` option in the Query Log status filter dropdown.
* **Cache Busting**: Bumped frontend asset cache versions across HTML templates to guarantee immediate client updates.

#### 📱 Mobile UX & Accessibility
* **Responsive Off-Canvas Navigation**: Smooth slide-over navigation drawer for mobile and tablet viewport widths.
* **Table Wrapping**: Responsive horizontal scroll and flexible metadata badge formatting across homelab device screens.

#### 🏷️ Release Version Tracking Across UI & Containers
* **Visible Release Badges**: Added `v1.1.0` release badges next to the sidebar brand header, in the sidebar footer, and within the General System Settings card.
* **Container Startup Banners**: Added ASCII startup banners to `entrypoint.sh` and `server/main.py` console logs upon container initialization.

---

### [v1.0.0] - 2026-09-01

#### 🌟 Initial Public Release
* **Decoupled 2-Container Stack**: Blazing-fast Blocky Go DNS engine paired with asynchronous FastAPI / SQLite management hub.
* **End-to-End TLS 1.3 Encryption**: Auto-generated LAN SAN SSL certificates, securing internal traffic against local network sniffing.
* **Parallel Upstream Racing & Optimistic Caching**: Multi-resolver simultaneous racing for minimal latency and background cache prefetching.
* **Threat Telemetry & Query Intelligence**: Real-time SSE query stream with 1-click WHOIS, VirusTotal, and Ghostery tracker profiling.
* **AdGuard / ABP Bulk Importer**: Direct parser and compiler for AdGuard-style blocklist syntax into Blocky engine rules.
* **1-Click Service Blocker**: Curated blocking catalog covering 20 popular app and platform categories.
* **Local DNS & Reverse Discovery**: Wildcard local record resolution (`*.lan`) and automated DHCP PTR hostname enrichment.
* **Teleporter**: JSON-based backup and restore for settings, rules, and custom resolvers.

---

## 📄 License

This project is licensed under the [MIT License](LICENSE). Built on the shoulders of the incredible [Blocky DNS](https://github.com/0xERR0R/blocky) project by 0xERR0R.
