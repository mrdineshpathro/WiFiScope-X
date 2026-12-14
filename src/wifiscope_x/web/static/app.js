(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  let apiToken = '';
  let authRequired = false;
  let currentData = null;
  let eventSource = null;
  let pollTimer = null;
  let chartHistory = [];
  let trafficChart = null;
  const colors = { rx: '#45d8df', tx: '#a890ff', grid: 'rgba(138,150,169,.14)' };

  function fmtBytes(value) {
    let n = Math.max(0, Number(value) || 0);
    if (n < 1000) return `${n.toFixed(0)} B`;
    const units = ['kB', 'MB', 'GB', 'TB'];
    let i = -1;
    do { n /= 1000; i++; } while (n >= 1000 && i < units.length - 1);
    return `${n.toFixed(n >= 100 ? 0 : n >= 10 ? 1 : 2)} ${units[i]}`;
  }
  const fmtRate = (value) => `${fmtBytes(value)}/s`;

  function setStatus(online, text) {
    $('connection-label').textContent = text;
    document.querySelector('.live-state').classList.toggle('offline', !online);
  }

  function isLoopbackBrowser() {
    return ['localhost', '127.0.0.1', '::1'].includes(location.hostname.replace(/^\[|\]$/g, '').toLowerCase());
  }

  async function api(url) {
    const headers = {};
    if (apiToken) headers.Authorization = `Bearer ${apiToken}`;
    const response = await fetch(url, { headers, cache: 'no-store' });
    if (response.status === 401) {
      authRequired = true;
      openTokenDialog();
      throw new Error('Authentication required');
    }
    if (!response.ok) throw new Error(`Request failed (${response.status})`);
    return response;
  }

  function openTokenDialog() {
    const dialog = $('token-dialog');
    if (!dialog.open) dialog.showModal();
  }

  function render(data) {
    currentData = data;
    const network = data.network || {};
    const interfaces = (network.interfaces || []).filter((item) => item.kind !== 'loopback');
    const active = interfaces.filter((item) => item.state === 'up');
    const devices = data.devices || [];
    const alerts = data.alerts || [];
    $('metric-interfaces').textContent = String(active.length);
    $('metric-interface-note').textContent = `${interfaces.length} non-loopback interface${interfaces.length === 1 ? '' : 's'} detected`;
    $('metric-devices').textContent = String(devices.length);
    $('metric-alerts').textContent = String(alerts.length);
    $('metric-gateway').textContent = network.default_gateway || 'Unavailable';
    $('metric-gateway-note').textContent = network.default_gateway ? 'From configured default route' : 'No default route detected';
    $('network-status').textContent = network.connection_status ? 'CONFIGURED' : 'NO LINK';
    $('network-status').classList.toggle('offline', !network.connection_status);
    $('wifi-name').textContent = network.active_wifi ? (network.active_wifi.ssid || 'Connected Wi-Fi') : 'Not connected / unavailable';
    const wifi = network.active_wifi || {};
    $('wifi-signal').textContent = wifi.signal_dbm == null ? '' : `${wifi.signal_dbm} dBm`;
    $('local-ip').textContent = (network.local_ipv4 || []).join(', ') || 'No IPv4 address';
    $('dns-list').textContent = (network.dns_servers || []).join(', ') || 'Unavailable';
    $('ipv4-route').textContent = network.ipv4_default_route ? 'Present' : 'None';
    $('ipv6-route').textContent = network.ipv6_default_route ? 'Present' : 'None';
    $('device-count').textContent = String(devices.length);
    const date = new Date((data.generated_at || Date.now() / 1000) * 1000);
    $('updated-at').textContent = date.toLocaleTimeString([], {hour:'2-digit', minute:'2-digit', second:'2-digit'});
    setStatus(true, 'LIVE');
    renderDevices(devices);
    chartHistory = (data.bandwidth || []).slice(-180);
    updateTrafficInterfaces();
    drawChart();
  }

  function renderDevices(devices) {
    const filter = $('device-search').value.trim().toLowerCase();
    const visible = devices.filter((item) => JSON.stringify([
      item.alias, item.hostname, item.mac, item.last_ip,
      ...(item.addresses || []).map((address) => address.address)
    ]).toLowerCase().includes(filter));
    const tbody = $('device-rows');
    tbody.replaceChildren();
    if (!visible.length) {
      const tr = document.createElement('tr'); tr.className = 'empty-row';
      const td = document.createElement('td'); td.colSpan = 6;
      td.textContent = devices.length ? 'No devices match this search.' : 'No neighbor entries observed yet. This does not mean the network is empty.';
      tr.append(td); tbody.append(tr); return;
    }
    visible.slice(0, 100).forEach((device) => {
      const tr = document.createElement('tr');
      const nameCell = document.createElement('td');
      const nameWrap = document.createElement('div'); nameWrap.className = 'device-name-cell';
      const glyph = document.createElement('span'); glyph.className = 'device-glyph'; glyph.textContent = '▣';
      const labelWrap = document.createElement('div');
      const label = document.createElement('strong'); label.textContent = device.alias || device.hostname || device.mac || device.last_ip || device.id || 'Unknown device';
      const sublabel = document.createElement('small'); sublabel.textContent = 'Estimated · review identity';
      labelWrap.append(label, sublabel); nameWrap.append(glyph, labelWrap); nameCell.append(nameWrap);
      const addresses = (device.addresses || []).map((item) => item.address).join(', ') || device.last_ip || '—';
      const addressCell = document.createElement('td'); addressCell.className = 'mono'; addressCell.textContent = addresses;
      const macCell = document.createElement('td'); macCell.className = 'mono'; macCell.textContent = device.mac || '—';
      const interfaceCell = document.createElement('td'); interfaceCell.textContent = device.interface || [...new Set((device.addresses || []).map((address) => address.interface).filter(Boolean))].join(', ') || '—';
      const statusCell = document.createElement('td');
      const state = String(device.neighbor_state || 'LEASE').toUpperCase();
      const live = device.online === true && ['REACHABLE', 'DELAY', 'PROBE'].includes(state);
      const badge = document.createElement('span'); badge.className = `state-pill ${live ? '' : 'stale'}`;
      const dot = document.createElement('i'); dot.className = `status-dot ${live ? 'green-dot' : ''}`;
      badge.append(dot, document.createTextNode(live ? 'ONLINE' : state === 'STALE' ? 'NEIGHBOR CACHE' : 'LEASE / UNKNOWN'));
      statusCell.append(badge);
      const actionCell = document.createElement('td');
      const open = document.createElement('button'); open.className = 'row-open'; open.type = 'button'; open.setAttribute('aria-label', 'View device details'); open.textContent = '›';
      open.addEventListener('click', () => openDevice(device));
      tr.addEventListener('dblclick', () => openDevice(device));
      actionCell.append(open); tr.append(nameCell, addressCell, macCell, interfaceCell, statusCell, actionCell); tbody.append(tr);
    });
  }

  function openDevice(device) {
    const content = $('drawer-content');
    content.replaceChildren();
    const title = document.createElement('h2'); title.textContent = device.alias || device.hostname || device.mac || 'Observed device'; content.append(title);
    const subtitle = document.createElement('p'); subtitle.className = 'drawer-sub'; subtitle.textContent = 'Passive inventory details · not a security identification'; content.append(subtitle);
    const details = [
      ['MAC ADDRESS', device.mac || 'Unavailable'],
      ['IPv4', (device.addresses || []).filter((address) => address.family === 4).map((address) => address.address).join(', ') || device.last_ip || 'Unavailable'],
      ['IPv6', (device.addresses || []).filter((address) => address.family === 6).map((address) => address.address).join(', ') || 'Unavailable'],
      ['INTERFACE', device.addresses?.map((address) => address.interface).filter(Boolean).join(', ') || 'Unavailable'],
      ['CONNECTION TYPE', device.connection_type || 'unknown'],
      ['OBSERVATION SOURCE', device.source || 'system neighbor table'],
      ['FIRST SEEN', device.first_seen || 'Not recorded'], ['LAST SEEN', device.last_seen || 'Not recorded']
    ];
    details.forEach(([name, value]) => {
      const div = document.createElement('div'); div.className = 'drawer-detail';
      const small = document.createElement('small'); small.textContent = name;
      const strong = document.createElement('strong'); strong.textContent = value;
      div.append(small, strong); content.append(div);
    });
    const note = document.createElement('div'); note.className = 'drawer-note';
    note.textContent = 'Per-device bandwidth and DNS attribution are unavailable unless a compatible, authenticated router/DNS source is configured. WiFiScope X never estimates device usage from host interface counters.';
    content.append(note);
    $('device-drawer').classList.add('open'); $('device-drawer').setAttribute('aria-hidden', 'false');
  }

  function updateTrafficInterfaces() {
    const select = $('traffic-interface');
    const names = [...new Set(chartHistory.map((row) => row.interface).filter(Boolean))];
    const previous = select.value;
    select.replaceChildren();
    if (!names.length) {
      const option = document.createElement('option'); option.value = ''; option.textContent = 'No samples'; select.append(option);
    } else {
      names.forEach((name) => { const option = document.createElement('option'); option.value = name; option.textContent = name; select.append(option); });
      const latestName = chartHistory[chartHistory.length - 1].interface;
      select.value = names.includes(previous) ? previous : latestName;
    }
    const rows = chartHistory.filter((row) => row.interface === select.value);
    $('rx-total').textContent = fmtBytes(rows.reduce((sum, row) => sum + (Number(row.rx_delta_bytes) || 0), 0));
    $('tx-total').textContent = fmtBytes(rows.reduce((sum, row) => sum + (Number(row.tx_delta_bytes) || 0), 0));
    const latest = rows[rows.length - 1];
    $('latest-rate').textContent = latest ? `${fmtRate(latest.rx_bytes_per_second)} ↓  ${fmtRate(latest.tx_bytes_per_second)} ↑` : 'Waiting for samples';
    $('chart-empty').textContent = window.Chart ? 'Waiting for the first interface samples…' : 'Chart library unavailable';
    $('chart-empty').style.display = rows.length && window.Chart ? 'none' : 'grid';
  }

  function drawChart() {
    if (!window.Chart) return;
    const selected = $('traffic-interface').value;
    const rows = chartHistory.filter((row) => row.interface === selected).slice(-60);
    const labels = rows.map((row) => new Date(Number(row.captured_at) * 1000).toLocaleTimeString([], {hour:'2-digit', minute:'2-digit', second:'2-digit'}));
    const textColor = document.body.classList.contains('light-mode') ? '#687486' : '#798598';
    const gridColor = document.body.classList.contains('light-mode') ? 'rgba(78,96,117,.14)' : colors.grid;
    const datasets = [
      {label:'Received (RX)', data:rows.map((row) => Number(row.rx_bytes_per_second) || 0), borderColor:colors.rx, borderWidth:2, pointRadius:0, pointHoverRadius:3, tension:.32, fill:false},
      {label:'Transmitted (TX)', data:rows.map((row) => Number(row.tx_bytes_per_second) || 0), borderColor:colors.tx, borderWidth:2, pointRadius:0, pointHoverRadius:3, tension:.32, fill:false}
    ];
    if (!trafficChart) {
      trafficChart = new window.Chart($('traffic-chart'), {
        type:'line', data:{labels, datasets},
        options:{responsive:true, maintainAspectRatio:false, animation:false, interaction:{mode:'index', intersect:false},
          plugins:{legend:{display:false}, tooltip:{backgroundColor:'#111720', borderColor:'#354151', borderWidth:1, titleColor:'#e8eef6', bodyColor:'#b7c2d0', callbacks:{label:(context) => `${context.dataset.label}: ${fmtRate(context.parsed.y)}`}}},
          scales:{x:{grid:{display:false}, ticks:{color:textColor, maxTicksLimit:5, maxRotation:0, font:{size:9}}},
            y:{beginAtZero:true, grid:{color:gridColor}, ticks:{color:textColor, maxTicksLimit:4, font:{size:9}, callback:(value) => fmtRate(value)}}}}
      });
    } else {
      trafficChart.data.labels = labels;
      trafficChart.data.datasets = datasets;
      trafficChart.options.scales.x.ticks.color = textColor;
      trafficChart.options.scales.y.ticks.color = textColor;
      trafficChart.options.scales.y.grid.color = gridColor;
      trafficChart.update('none');
    }
  }

  async function loadSnapshot() {
    try {
      const response = await api('/api/snapshot');
      render(await response.json());
      authRequired = false;
      return true;
    } catch (error) {
      if (error.message !== 'Authentication required') setStatus(false, 'RETRYING');
      return false;
    }
  }

  function startEvents() {
    if (eventSource) { eventSource.close(); eventSource = null; }
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
    if (authRequired && !apiToken) return;
    if (apiToken || !isLoopbackBrowser() || typeof EventSource === 'undefined') {
      pollTimer = setInterval(loadSnapshot, 5000);
      return;
    }
    eventSource = new EventSource('/api/events');
    eventSource.addEventListener('snapshot', (event) => {
      try { render(JSON.parse(event.data)); } catch (_) { /* discard malformed event */ }
    });
    eventSource.onerror = () => setStatus(false, 'RECONNECTING');
  }

  $('device-search').addEventListener('input', () => currentData && renderDevices(currentData.devices || []));
  $('traffic-interface').addEventListener('change', () => { updateTrafficInterfaces(); drawChart(); });
  $('theme-toggle').addEventListener('click', () => {
    document.body.classList.toggle('light-mode');
    localStorage.setItem('wifiscope-theme', document.body.classList.contains('light-mode') ? 'light' : 'dark');
    drawChart();
  });
  if (localStorage.getItem('wifiscope-theme') === 'light') document.body.classList.add('light-mode');
  $('drawer-close').addEventListener('click', () => { $('device-drawer').classList.remove('open'); $('device-drawer').setAttribute('aria-hidden', 'true'); });

  async function downloadExport(format, filename) {
    try {
      const response = await api(`/api/export?format=${encodeURIComponent(format)}`);
      const blob = await response.blob(); const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a'); anchor.href = url; anchor.download = filename; anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (_) { /* API error is already reflected by the UI */ }
  }
  $('export-csv').addEventListener('click', () => downloadExport('csv', 'wifiscope-report.csv'));
  $('download-report').addEventListener('click', () => downloadExport('html', 'wifiscope-report.html'));
  $('token-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    apiToken = $('api-token').value.trim(); $('api-token').value = '';
    $('token-error').textContent = ''; $('token-dialog').close();
    const loaded = await loadSnapshot();
    if (loaded || (apiToken && !authRequired)) startEvents();
  });
  $('token-dialog').addEventListener('close', () => { if (!apiToken && !currentData) setStatus(false, 'AUTH REQUIRED'); });
  window.addEventListener('resize', drawChart);
  loadSnapshot().then((loaded) => { if (loaded || (isLoopbackBrowser() && !authRequired)) startEvents(); });
})();
