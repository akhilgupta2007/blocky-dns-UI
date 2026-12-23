// ==========================================================
// DHCP SERVER CONTROLLER (Proxmox LXC dnsmasq Sidecar)
// ==========================================================

let dhcpStatusCache = null;
let dhcpScopesCache = [];

function switchDhcpSubTab(tabName, shouldLoad = true) {
  window.currentDhcpTab = tabName;
  document.querySelectorAll("#viewDhcp .subnav-pill").forEach(p => p.classList.remove("active"));
  document.querySelectorAll("#viewDhcp .sub-pane").forEach(p => p.classList.remove("active"));

  const cap = tabName.charAt(0).toUpperCase() + tabName.slice(1);
  const btn = document.getElementById("subtabBtnDhcp" + cap);
  const pane = document.getElementById("subpaneDhcp" + cap);
  if (btn) btn.classList.add("active");
  if (pane) pane.classList.add("active");

  if (shouldLoad) loadDhcpView();
}
window.switchDhcpSubTab = switchDhcpSubTab;

async function loadDhcpView() {
  try {
    const [status, leases, reservations, scopes, options] = await Promise.all([
      apiRequest("/api/dhcp/status"),
      apiRequest("/api/dhcp/leases"),
      apiRequest("/api/dhcp/reservations"),
      apiRequest("/api/dhcp/scopes"),
      apiRequest("/api/dhcp/options"),
    ]);

    if (status) renderDhcpStatus(status);
    if (leases) renderDhcpLeases(leases);
    if (reservations) renderDhcpReservations(reservations);
    if (scopes) renderDhcpScopes(scopes);
    if (options) renderDhcpOptions(options);
  } catch (err) {
    console.error("Error loading DHCP view:", err);
  }
}
window.loadDhcpView = loadDhcpView;

function renderDhcpStatus(status) {
  dhcpStatusCache = status;
  const cfg = status.settings || {};
  const stats = status.stats || {};
  const sidecar = status.sidecar || {};

  const pill = document.getElementById("dhcpStatusPill");
  const navBadge = document.getElementById("dhcpNavBadge");
  const quickBtn = document.getElementById("dhcpQuickToggleBtn");

  if (cfg.enabled) {
    const running = sidecar.running;
    if (pill) {
      pill.textContent = running ? "DHCP: Active (dnsmasq)" : "DHCP: Enabled (Sidecar Offline)";
      pill.style.background = running ? "rgba(16, 185, 129, 0.15)" : "rgba(245, 158, 11, 0.15)";
      pill.style.color = running ? "#34d399" : "#fbbf24";
    }
    if (navBadge) {
      navBadge.textContent = String(stats.active_leases || 0);
      navBadge.style.background = "rgba(16, 185, 129, 0.2)";
      navBadge.style.color = "#34d399";
    }
    if (quickBtn) {
      quickBtn.textContent = "Disable DHCP";
      quickBtn.className = "btn btn-danger btn-sm";
    }
  } else {
    if (pill) {
      pill.textContent = "DHCP: Disabled";
      pill.style.background = "rgba(148, 163, 184, 0.15)";
      pill.style.color = "#94a3b8";
    }
    if (navBadge) {
      navBadge.textContent = "OFF";
      navBadge.style.background = "rgba(148, 163, 184, 0.15)";
      navBadge.style.color = "#94a3b8";
    }
    if (quickBtn) {
      quickBtn.textContent = "Enable DHCP";
      quickBtn.className = "btn btn-primary btn-sm";
    }
  }

  const elLeases = document.getElementById("dhcpStatLeases");
  const elRes = document.getElementById("dhcpStatReservations");
  const elUtil = document.getElementById("dhcpStatUtil");
  if (elLeases) elLeases.textContent = stats.active_leases ?? 0;
  if (elRes) elRes.textContent = stats.reservations ?? 0;
  if (elUtil) elUtil.textContent = `${stats.utilization_pct ?? 0}% (${stats.total_pool_size ?? 0} IPs)`;

  // Populate Settings form
  const chkEn = document.getElementById("dhcpSetEnabled");
  const chkDns = document.getElementById("dhcpSetAutoDns");
  const chkAuth = document.getElementById("dhcpSetAuth");
  const inpIface = document.getElementById("dhcpSetInterface");
  const inpDom = document.getElementById("dhcpSetDomain");
  if (chkEn) chkEn.checked = !!cfg.enabled;
  if (chkDns) chkDns.checked = cfg.auto_dns !== false;
  if (chkAuth) chkAuth.checked = cfg.authoritative !== false;
  if (inpIface) inpIface.value = cfg.interface || "";
  if (inpDom) inpDom.value = cfg.local_domain || "lan";
}

function renderDhcpLeases(leases) {
  const tbody = document.getElementById("dhcpLeasesTableBody");
  if (!tbody) return;
  if (leases.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align: center; color: var(--text-dim); padding: 20px;">No active DHCP leases yet.</td></tr>`;
    return;
  }

  tbody.innerHTML = leases.map(l => {
    const mac = escapeHtml(l.mac_address);
    const ip = escapeHtml(l.ip_address);
    const host = escapeHtml(l.hostname || "Unknown");
    const vendor = escapeHtml(l.vendor || "");
    const scope = escapeHtml(l.scope_name || "Default");
    const state = escapeHtml(l.state || "ACTIVE");
    const exp = escapeHtml(l.lease_end || "-");
    const stateColor = state === "RESERVED" ? "#60a5fa" : (state === "ACTIVE" ? "#34d399" : "#94a3b8");

    return `
      <tr>
        <td><code style="color: var(--accent-cyan); font-weight: 600;">${ip}</code></td>
        <td><code style="font-size: 0.8rem;">${mac}</code></td>
        <td>
          <div style="font-weight: 600;">${host}</div>
          ${vendor ? `<div style="font-size: 0.74rem; color: var(--text-dim);">${vendor}</div>` : ""}
        </td>
        <td><span class="pill" style="background: rgba(255,255,255,0.06);">${scope}</span></td>
        <td><span class="pill" style="color: ${stateColor}; background: rgba(255,255,255,0.05);">${state}</span></td>
        <td style="font-size: 0.78rem; color: var(--text-muted);">${exp}</td>
        <td style="display: flex; gap: 6px;">
          ${state !== "RESERVED" ? `<button class="btn btn-secondary btn-sm" onclick="quickReserveFromLease('${mac}', '${ip}', '${host}')">📌 Reserve</button>` : ""}
          <button class="btn btn-danger btn-sm" onclick="handleRevokeLease('${mac}')">✕ Revoke</button>
        </td>
      </tr>
    `;
  }).join("");
}

function renderDhcpReservations(reservations) {
  const tbody = document.getElementById("dhcpReservationsTableBody");
  if (!tbody) return;
  if (reservations.length === 0) {
    tbody.innerHTML = `<tr><td colspan="5" style="text-align: center; color: var(--text-dim); padding: 20px;">No static IP reservations configured.</td></tr>`;
    return;
  }
  tbody.innerHTML = reservations.map(r => `
    <tr>
      <td><code style="color: var(--accent-green); font-weight: 600;">${escapeHtml(r.ip_address)}</code></td>
      <td><code style="font-size: 0.8rem;">${escapeHtml(r.mac_address)}</code></td>
      <td>
        <div style="font-weight: 600;">${escapeHtml(r.hostname || r.friendly_name || "-")}</div>
        ${r.friendly_name && r.hostname ? `<div style="font-size: 0.74rem; color: var(--text-dim);">${escapeHtml(r.friendly_name)}</div>` : ""}
      </td>
      <td><span class="pill">${escapeHtml(r.scope_name || "Default")}</span></td>
      <td><button class="btn btn-danger btn-sm" onclick="handleDeleteDhcpReservation(${Number(r.id)})">✕ Remove</button></td>
    </tr>
  `).join("");
}

function renderDhcpScopes(scopes) {
  dhcpScopesCache = scopes || [];
  const tbody = document.getElementById("dhcpScopesTableBody");
  const select = document.getElementById("resScopeId");
  if (select) {
    select.innerHTML = `<option value="">-- Auto-match by IP Subnet --</option>` +
      scopes.map(s => `<option value="${Number(s.id)}">${escapeHtml(s.name)} (${escapeHtml(s.subnet_cidr)})</option>`).join("");
  }
  if (!tbody) return;
  if (scopes.length === 0) {
    tbody.innerHTML = `<tr><td colspan="4" style="text-align: center; color: var(--text-dim); padding: 20px;">No IP pools configured.</td></tr>`;
    return;
  }
  const policyLabels = {
    allow_all: "Allow All",
    reserved_only: "Reserved Only (Isolated)",
    quarantine: "Quarantine Unknowns",
  };
  tbody.innerHTML = scopes.map(s => `
    <tr>
      <td>
        <div style="font-weight: 600;">${escapeHtml(s.name)}</div>
        <div style="font-size: 0.74rem; color: var(--text-dim);">.${escapeHtml(s.domain_name || "lan")}${s.interface ? " &bull; " + escapeHtml(s.interface) : ""}</div>
      </td>
      <td>
        <code style="font-size: 0.8rem;">${escapeHtml(s.start_ip)} – ${escapeHtml(s.end_ip)}</code>
        <div style="font-size: 0.74rem; color: var(--text-muted);">GW: ${escapeHtml(s.gateway)} &bull; DNS: ${escapeHtml(s.dns_servers)}</div>
      </td>
      <td><span class="pill">${escapeHtml(policyLabels[s.unknown_mac_policy] || s.unknown_mac_policy)}</span></td>
      <td style="display: flex; gap: 6px;">
        <button class="btn btn-secondary btn-sm" onclick="editDhcpScope(${Number(s.id)})">✏️ Edit</button>
        <button class="btn btn-danger btn-sm" onclick="handleDeleteDhcpScope(${Number(s.id)})">✕</button>
      </td>
    </tr>
  `).join("");
}

function renderDhcpOptions(options) {
  const tbody = document.getElementById("dhcpOptionsTableBody");
  if (!tbody) return;
  if (options.length === 0) {
    tbody.innerHTML = `<tr><td colspan="4" style="text-align: center; color: var(--text-dim); padding: 12px;">No custom DHCP options.</td></tr>`;
    return;
  }
  tbody.innerHTML = options.map(o => `
    <tr>
      <td><code>${Number(o.option_code)}</code></td>
      <td>${escapeHtml(o.option_name)}</td>
      <td><code>${escapeHtml(o.option_value)}</code></td>
      <td><button class="btn btn-danger btn-sm" onclick="handleDeleteDhcpOption(${Number(o.id)})">✕</button></td>
    </tr>
  `).join("");
}

async function toggleDhcpEnabledQuick() {
  const cfg = (dhcpStatusCache && dhcpStatusCache.settings) || {};
  await apiRequest("/api/dhcp/settings", {
    method: "POST",
    body: JSON.stringify({
      enabled: !cfg.enabled,
      auto_dns: cfg.auto_dns !== false,
      authoritative: cfg.authoritative !== false,
      interface: cfg.interface || "",
      local_domain: cfg.local_domain || "lan",
    }),
  });
  showToast(!cfg.enabled ? "DHCP Server enabled" : "DHCP Server disabled");
  await loadDhcpView();
}
window.toggleDhcpEnabledQuick = toggleDhcpEnabledQuick;

async function handleSaveDhcpSettings(event) {
  event.preventDefault();
  await apiRequest("/api/dhcp/settings", {
    method: "POST",
    body: JSON.stringify({
      enabled: document.getElementById("dhcpSetEnabled").checked,
      auto_dns: document.getElementById("dhcpSetAutoDns").checked,
      authoritative: document.getElementById("dhcpSetAuth").checked,
      interface: document.getElementById("dhcpSetInterface").value.trim(),
      local_domain: document.getElementById("dhcpSetDomain").value.trim() || "lan",
    }),
  });
  showToast("DHCP settings saved & applied");
  await loadDhcpView();
}
window.handleSaveDhcpSettings = handleSaveDhcpSettings;

async function handleAddDhcpReservation(event) {
  event.preventDefault();
  const scopeVal = document.getElementById("resScopeId").value;
  await apiRequest("/api/dhcp/reservations/add", {
    method: "POST",
    body: JSON.stringify({
      mac_address: document.getElementById("resMac").value.trim(),
      ip_address: document.getElementById("resIp").value.trim(),
      hostname: document.getElementById("resHostname").value.trim(),
      friendly_name: document.getElementById("resFriendly").value.trim(),
      scope_id: scopeVal ? Number(scopeVal) : null,
    }),
  });
  showToast("Static IP reservation saved");
  event.target.reset();
  await loadDhcpView();
}
window.handleAddDhcpReservation = handleAddDhcpReservation;

async function quickReserveFromLease(mac, ip, hostname) {
  await apiRequest("/api/dhcp/reservations/add", {
    method: "POST",
    body: JSON.stringify({
      mac_address: mac,
      ip_address: ip,
      hostname: hostname === "Unknown" ? "" : hostname,
    }),
  });
  showToast(`Reserved ${ip} for ${mac}`);
  await loadDhcpView();
}
window.quickReserveFromLease = quickReserveFromLease;

async function handleDeleteDhcpReservation(id) {
  await apiRequest(`/api/dhcp/reservations/${id}`, { method: "DELETE" });
  showToast("Reservation removed");
  await loadDhcpView();
}
window.handleDeleteDhcpReservation = handleDeleteDhcpReservation;

async function handleRevokeLease(mac) {
  await apiRequest(`/api/dhcp/leases/${encodeURIComponent(mac)}`, { method: "DELETE" });
  showToast(`Revoked lease for ${mac}`);
  await loadDhcpView();
}
window.handleRevokeLease = handleRevokeLease;

function editDhcpScope(id) {
  const sc = dhcpScopesCache.find(s => Number(s.id) === Number(id));
  if (!sc) return;
  document.getElementById("editingScopeId").value = sc.id;
  document.getElementById("scopeName").value = sc.name || "";
  document.getElementById("scopeCidr").value = sc.subnet_cidr || "";
  document.getElementById("scopeStartIp").value = sc.start_ip || "";
  document.getElementById("scopeEndIp").value = sc.end_ip || "";
  document.getElementById("scopeGateway").value = sc.gateway || "";
  document.getElementById("scopeDns").value = sc.dns_servers || "";
  document.getElementById("scopeInterface").value = sc.interface || "";
  document.getElementById("scopePolicy").value = sc.unknown_mac_policy || "allow_all";
  document.getElementById("scopeDomain").value = sc.domain_name || "lan";
  document.getElementById("scopeLeaseSec").value = sc.lease_time_sec || 86400;

  document.getElementById("scopeFormTitle").textContent = `Edit IP Pool: ${sc.name}`;
  document.getElementById("scopeSubmitBtn").textContent = "Save Pool Changes";
  document.getElementById("scopeCancelEditBtn").style.display = "inline-block";
}
window.editDhcpScope = editDhcpScope;

function cancelEditDhcpScope() {
  document.getElementById("editingScopeId").value = "";
  document.getElementById("scopeFormTitle").textContent = "Add New IP Pool / VLAN";
  document.getElementById("scopeSubmitBtn").textContent = "Create IP Pool";
  document.getElementById("scopeCancelEditBtn").style.display = "none";
  const form = document.getElementById("scopeName").closest("form");
  if (form) form.reset();
}
window.cancelEditDhcpScope = cancelEditDhcpScope;

async function handleSaveDhcpScope(event) {
  event.preventDefault();
  const editingId = document.getElementById("editingScopeId").value;
  const payload = {
    name: document.getElementById("scopeName").value.trim(),
    subnet_cidr: document.getElementById("scopeCidr").value.trim(),
    start_ip: document.getElementById("scopeStartIp").value.trim(),
    end_ip: document.getElementById("scopeEndIp").value.trim(),
    gateway: document.getElementById("scopeGateway").value.trim(),
    dns_servers: document.getElementById("scopeDns").value.trim(),
    interface: document.getElementById("scopeInterface").value.trim(),
    unknown_mac_policy: document.getElementById("scopePolicy").value,
    domain_name: document.getElementById("scopeDomain").value.trim() || "lan",
    lease_time_sec: Number(document.getElementById("scopeLeaseSec").value) || 86400,
    enabled: true,
  };

  if (editingId) {
    await apiRequest(`/api/dhcp/scopes/${editingId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    showToast("IP pool updated");
    cancelEditDhcpScope();
  } else {
    await apiRequest("/api/dhcp/scopes/add", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    showToast("IP pool created");
    event.target.reset();
  }
  await loadDhcpView();
}
window.handleSaveDhcpScope = handleSaveDhcpScope;
window.handleAddDhcpScope = handleSaveDhcpScope;

async function handleDeleteDhcpScope(id) {
  await apiRequest(`/api/dhcp/scopes/${id}`, { method: "DELETE" });
  showToast("DHCP scope deleted");
  await loadDhcpView();
}
window.handleDeleteDhcpScope = handleDeleteDhcpScope;

async function handleAddDhcpOption(event) {
  event.preventDefault();
  await apiRequest("/api/dhcp/options/add", {
    method: "POST",
    body: JSON.stringify({
      option_code: Number(document.getElementById("optCode").value),
      option_name: document.getElementById("optName").value.trim(),
      option_value: document.getElementById("optValue").value.trim(),
    }),
  });
  showToast("Custom DHCP option added");
  event.target.reset();
  await loadDhcpView();
}
window.handleAddDhcpOption = handleAddDhcpOption;

async function handleDeleteDhcpOption(id) {
  await apiRequest(`/api/dhcp/options/${id}`, { method: "DELETE" });
  showToast("Custom DHCP option removed");
  await loadDhcpView();
}
window.handleDeleteDhcpOption = handleDeleteDhcpOption;

async function handleScanRogueDhcp() {
  const el = document.getElementById("rogueScanResults");
  if (el) el.textContent = "Scanning LAN for foreign DHCP servers (2s)...";
  const res = await apiRequest("/api/dhcp/scan-rogue", { method: "POST" });
  if (!el) return;
  if (res && res.offline) {
    el.innerHTML = `<span style="color: #fbbf24;">⚠️ Sidecar offline (cannot send L2 broadcast outside Docker host network).</span>`;
    return;
  }
  const servers = (res && res.servers) || [];
  if (servers.length === 0) {
    el.innerHTML = `<span style="color: #34d399;">✅ No rogue DHCP servers detected on the LAN.</span>`;
  } else {
    el.innerHTML = `<span style="color: #f87171;">⚠️ Found ${servers.length} DHCP server(s): ` +
      servers.map(s => `<code>${escapeHtml(s.server_ip)}</code> (offered <code>${escapeHtml(s.offered_ip)}</code>)`).join(", ") +
      `</span>`;
  }
}
window.handleScanRogueDhcp = handleScanRogueDhcp;
