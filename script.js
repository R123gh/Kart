/* ═══════════════════════════════════════════════════
   KART SAGE – script.js
   Frontend simulation & interactions
   + Backend API integration (Flask @ port 5000)
═══════════════════════════════════════════════════ */

'use strict';

// ── BACKEND BASE URL ──────────────────────────────
function resolveApiBase() {
  if (window.location.protocol === 'http:' || window.location.protocol === 'https:') {
    return window.location.origin;
  }
  return 'http://127.0.0.1:5000';
}

const API = resolveApiBase();

const MANUAL_DIRECTION_LABELS = {
  forward: 'Forward',
  backward: 'Backward',
  left: 'Left',
  right: 'Right',
  stop: 'Stop',
};

const MANUAL_DRIVE_PROFILES = {
  forward: { label: 'Forward', ms: 0.45, distance: [0.6, 1.6] },
  backward: { label: 'Backward', ms: 0.35, distance: [0.3, 1.1] },
  left: { label: 'Turning Left', ms: 0.2, distance: [0.2, 0.7] },
  right: { label: 'Turning Right', ms: 0.2, distance: [0.2, 0.7] },
};

const MANUAL_BUTTON_ROWS = [
  [{ command: 'forward', label: 'FORWARD' }],
  [
    { command: 'left', label: 'LEFT' },
    { command: 'stop', label: 'STOP', stop: true },
    { command: 'right', label: 'RIGHT' },
  ],
  [{ command: 'backward', label: 'BACKWARD' }],
];

// ── STATE ──────────────────────────────────────────
const state = {
  battery: 88,
  distance: 1.8,
  speed: 'Medium',
  speedMs: 1.2,
  mode: 'Follow Me',
  obstacleDetected: false,
  navActive: false,
  navAngle: 45,
  uptime: 0,
  stopped: false,
  previousMode: 'Follow Me',
  motorRunning: false,
  manualDirection: 'stop',
  serialPort: 'AUTO',
  hardwareConnected: false,
  hardwareMessage: 'Manual drive ready. Motors are OFF.',
};

// ── Cart items (loaded from API) ───────────────────
let items = [];
let nextId = 1000; // used only for optimistic UI before API confirms

const extraItems = [
  'Lays Classic Chips', 'Tropicana Juice 1L', 'Kissan Jam', 'Surf Excel 1kg',
  'Yardley Deo Spray', 'Knorr Soup Mix', 'Nestle KitKat 4Pk', 'Nescafe Classic 50g',
  'Glucon-D Nimbu Pani', 'Head & Shoulders 200ml', 'Vim Dishwash Bar', 'Fevicol SH',
];

// ── INIT ──────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  ensureManualDriveButtons();
  fetchCart();           // Load cart from DB
  updateTimestamp();
  startSpeedGraph();
  startUptimeCounter();
  startStatusPolling(); // Live cart status every 1 second
  rotateCompass();
  window._compassInterval = setInterval(rotateCompass, 3200);
  setInterval(updateTimestamp, 1000);
  buildAdminPanel();    // Render admin UI
  updateManualPanel();
});

// ── TIMESTAMP ──────────────────────────────────────
function updateTimestamp() {
  const now = new Date();
  const ts = now.toLocaleTimeString('en-IN', { hour12: false });
  document.getElementById('timestamp').textContent = `SYS ${ts}`;
}

// ── PAGE SWITCHER ──────────────────────────────────
function setPage(name, el) {
  document.querySelectorAll('.content').forEach(p => p.classList.add('hidden'));
  document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
  const page = document.getElementById('page-' + name);
  if (page) page.classList.remove('hidden');
  if (el) el.classList.add('active');
}

function commandToMode(command) {
  const modeMap = {
    follow: 'Follow Me',
    navigate: 'Navigate',
    manual: 'Manual',
    stop: 'Stopped',
  };
  return modeMap[command] || 'Follow Me';
}

function modeToCommand(mode) {
  const commandMap = {
    'Follow Me': 'follow',
    Navigate: 'navigate',
    Manual: 'manual',
    Stopped: 'stop',
  };
  return commandMap[mode] || 'follow';
}

function manualDirectionLabel(direction) {
  return MANUAL_DIRECTION_LABELS[direction] || 'Stop';
}

function manualButtonId(command) {
  return `manual-${command.replace(/_/g, '-')}-btn`;
}

function createManualDriveButton({ command, label, stop = false }) {
  const button = document.createElement('button');
  button.id = manualButtonId(command);
  button.dataset.driveCommand = command;
  button.textContent = label;
  button.className = stop
    ? 'manual-action-btn stop-action-btn'
    : 'manual-action-btn direction-btn';
  button.addEventListener('click', () => {
    if (stop) {
      triggerStop(button);
      return;
    }
    manualDrive(command, button);
  });
  return button;
}

function ensureManualDriveButtons() {
  // If the new motor control dashboard is present, buttons are already defined in HTML
  const drivePadCard = document.querySelector('.drive-pad-card');
  if (drivePadCard) return;

  const drivePad = document.querySelector('.manual-drive-pad');
  if (!drivePad || drivePad.dataset.enhanced === 'true') return;

  drivePad.dataset.enhanced = 'true';
  drivePad.replaceChildren();

  MANUAL_BUTTON_ROWS.forEach(buttonRow => {
    const row = document.createElement('div');
    row.className = 'manual-drive-row';
    buttonRow.forEach(config => row.appendChild(createManualDriveButton(config)));
    drivePad.appendChild(row);
  });

  const note = el('manual-hardware-message');
  if (note) {
    note.textContent = 'Choose any direction to drive. STOP turns both motors fully OFF.';
  }
}

function setActiveControl(command) {
  const buttonMap = {
    follow: 'btn-follow',
    navigate: 'btn-navigate',
    manual: 'btn-manual',
  };

  document.querySelectorAll('.ctrl-btn:not(.stop-btn)').forEach(b => b.classList.remove('active-ctrl'));
  const activeButtonId = buttonMap[command];
  if (activeButtonId) {
    const activeButton = el(activeButtonId);
    if (activeButton) activeButton.classList.add('active-ctrl');
  }
}

function resetNavigationUI() {
  state.navActive = false;
  el('nav-start-btn').classList.remove('active');
  el('nav-btn-text').textContent = 'Start Navigation';
  el('nav-dest-text').textContent = 'Directional Arrow — AirTag Style';
  el('route-info').style.display = 'none';
  clearInterval(window._compassInterval);
  window._compassInterval = setInterval(rotateCompass, 3200);
}

function syncModeUI(mode, stopped) {
  if ((stopped || mode !== 'Navigate') && state.navActive) {
    resetNavigationUI();
  }

  if (stopped) {
    state.stopped = true;
    state.mode = 'Stopped';
    state.motorRunning = false;
    state.manualDirection = 'stop';
    el('csb-mode').textContent = 'Stopped';
    el('csb-status').textContent = 'Halted';
    el('csb-status').style.color = 'var(--red)';
    el('stat-mode').textContent = 'Stop';
    setActiveControl('');
    return;
  }

  state.stopped = false;
  state.mode = mode;
  if (!state.navActive) state.previousMode = mode;
  el('csb-mode').textContent = mode;
  el('csb-status').textContent = 'Running';
  el('csb-status').style.color = 'var(--green)';
  el('stat-mode').textContent = mode.split(' ')[0];
  setActiveControl(modeToCommand(mode));
}

function updateManualPanel() {
  const serialEl = el('manual-serial-status');
  const motorEl = el('manual-motor-status');
  const directionEl = el('manual-direction-status');
  const messageEl = el('manual-hardware-message');

  if (serialEl) {
    const linkState = state.hardwareConnected ? 'Connected' : 'Standby';
    serialEl.textContent = `Serial: ${state.serialPort} · ${linkState}`;
  }

  if (motorEl) {
    motorEl.textContent = `Motor: ${state.motorRunning ? 'RUNNING' : 'OFF'}`;
    motorEl.classList.toggle('running', state.motorRunning);
  }

  if (directionEl) {
    directionEl.textContent = `Direction: ${manualDirectionLabel(state.manualDirection).toUpperCase()}`;
  }

  if (messageEl) {
    messageEl.textContent = state.hardwareMessage;
  }

  // Serial connection dot & block
  const serialDot = el('serial-dot');
  const serialBlock = el('serial-status-block');
  const serialPortDisplay = el('serial-port-display');
  if (serialDot) {
    serialDot.classList.toggle('online', state.hardwareConnected);
  }
  if (serialBlock) {
    serialBlock.classList.toggle('connected', state.hardwareConnected);
  }
  if (serialPortDisplay) {
    serialPortDisplay.textContent = `Port: ${state.serialPort}`;
  }

  // Last command display
  const lastCmdMap = { forward: 'F', backward: 'B', left: 'L', right: 'R', stop: 'S' };
  const lastCmdEl = el('last-cmd-display');
  if (lastCmdEl) {
    lastCmdEl.textContent = lastCmdMap[state.manualDirection] || 'S';
  }

  document.querySelectorAll('[data-drive-command]').forEach(button => {
    const command = button.dataset.driveCommand;
    const isActive = state.motorRunning
      ? command === state.manualDirection
      : command === 'stop';
    button.classList.toggle('active', isActive);
  });

  updateMotorVisualizer();
}

// ── MOTOR VISUALIZER ─────────────────────────────────
function updateMotorVisualizer() {
  const wheelL = el('wheel-left');
  const wheelR = el('wheel-right');
  const dirL = el('motor-dir-left');
  const dirR = el('motor-dir-right');
  const dirText = el('cart-direction-text');
  const vizDirBadge = el('viz-dir-badge');
  const vizPwmBadge = el('viz-pwm-badge');

  if (!wheelL || !wheelR) return;

  // Motor direction lookup:
  //   forward:  L=fwd, R=fwd
  //   backward: L=rev, R=rev
  //   left:     L=rev, R=fwd
  //   right:    L=fwd, R=rev
  const motorStates = {
    forward:  { left: 'fwd', right: 'fwd', label: 'FORWARD' },
    backward: { left: 'rev', right: 'rev', label: 'BACKWARD' },
    left:     { left: 'rev', right: 'fwd', label: 'TURNING LEFT' },
    right:    { left: 'fwd', right: 'rev', label: 'TURNING RIGHT' },
    stop:     { left: 'off', right: 'off', label: 'STOPPED' },
  };

  const ms = state.motorRunning
    ? (motorStates[state.manualDirection] || motorStates.stop)
    : motorStates.stop;

  // Wheels
  wheelL.className = 'motor-wheel' + (ms.left === 'fwd' ? ' spinning' : ms.left === 'rev' ? ' spinning-reverse' : '');
  wheelR.className = 'motor-wheel' + (ms.right === 'fwd' ? ' spinning' : ms.right === 'rev' ? ' spinning-reverse' : '');

  // Direction arrows
  if (dirL) {
    dirL.className = 'motor-dir-arrow' + (ms.left === 'fwd' ? ' arrow-up' : ms.left === 'rev' ? ' arrow-down' : '');
  }
  if (dirR) {
    dirR.className = 'motor-dir-arrow' + (ms.right === 'fwd' ? ' arrow-up' : ms.right === 'rev' ? ' arrow-down' : '');
  }

  // Direction text
  if (dirText) {
    dirText.textContent = ms.label;
    dirText.className = 'cart-direction-text' + (
      state.motorRunning ? ' active-dir' :
      state.stopped ? ' stopped-dir' : ''
    );
  }

  // Badges
  if (vizDirBadge) vizDirBadge.textContent = ms.label;
  if (vizPwmBadge) {
    const slider = el('speed-slider');
    vizPwmBadge.textContent = `PWM ${slider ? slider.value : 180}`;
  }

  // H-bridge table row highlighting
  const cmdRowMap = { forward: 'F', backward: 'B', left: 'L', right: 'R', stop: 'S' };
  const activeCmd = state.motorRunning ? (cmdRowMap[state.manualDirection] || 'S') : 'S';
  document.querySelectorAll('.hbridge-table tbody tr').forEach(row => {
    row.classList.toggle('active-row', row.id === `hb-row-${activeCmd}`);
  });
}

// ── SPEED SLIDER ─────────────────────────────────────
function updateSpeedSlider(val) {
  const display = el('speed-slider-val');
  const badge = el('viz-pwm-badge');
  if (display) display.textContent = val;
  if (badge) badge.textContent = `PWM ${val}`;

  // Send speed to backend (fire-and-forget)
  fetch(`${API}/api/control`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ command: 'speed', value: parseInt(val) }),
  }).catch(() => {});
}


function setButtonBusy(btn, busy) {
  if (!btn) return;
  btn.disabled = busy;
}

async function readJsonResponse(res) {
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const message = data.message || data.error || `Request failed (${res.status})`;
    throw new Error(message);
  }
  return data;
}

async function postControlCommand(command) {
  const res = await fetch(`${API}/api/control`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ command }),
  });
  return readJsonResponse(res);
}

// ══════════════════════════════════════════════════════
//  1. LIVE STATUS POLLING  —  GET /api/status
// ══════════════════════════════════════════════════════
function startStatusPolling() {
  fetchStatus(); // immediate first call
  setInterval(fetchStatus, 1000);
}

async function fetchStatus() {
  try {
    const res  = await fetch(`${API}/api/status`);
    const data = await res.json();
    applyStatus(data);
  } catch (e) {
    // Server offline – fall back to local simulation tick
    localSimulationTick();
  }
}

function applyStatus(data) {
  syncModeUI(data.mode, data.stopped);

  // Distance
  state.distance = data.distance;
  el('stat-distance').innerHTML = data.distance + '<span class="stat-unit">m</span>';

  // Speed
  state.speed   = data.speed;
  state.speedMs = data.speed_ms;
  el('stat-speed').textContent    = data.speed;
  el('stat-speed-ms').textContent = data.speed_ms + ' m/s';

  // Battery
  state.battery = data.battery;
  const bat = Math.round(data.battery);
  el('stat-battery').innerHTML    = bat + '<span class="stat-unit">%</span>';
  el('topbar-battery').textContent = bat + '%';
  el('battery-bar').style.width   = bat + '%';

  // Obstacle
  state.obstacleDetected = data.obstacle;
  const alertEl = el('obstacle-alert');
  alertEl.className = 'obstacle-alert ' + (data.obstacle ? 'warn' : 'safe');
  el('alert-sub').textContent = data.obstacle
    ? '⚠ Obstacle Detected — Stopping Cart'
    : 'No Obstacles Detected · Path Clear';
  el('alert-title').textContent = 'OBSTACLE ALERT';

  // Uptime from server (keeps it accurate even after refresh)
  state.uptime = data.uptime_seconds;

  if ('motor_running' in data) state.motorRunning = Boolean(data.motor_running);
  if ('manual_direction' in data) {
    state.manualDirection = data.manual_direction || 'stop';
  } else if (!state.motorRunning) {
    state.manualDirection = 'stop';
  }
  if (data.serial_port) state.serialPort = data.serial_port;
  if ('hardware_connected' in data) state.hardwareConnected = Boolean(data.hardware_connected);
  if (data.hardware_message) state.hardwareMessage = data.hardware_message;
  updateManualPanel();
}

// Fallback simulation if backend is offline
function localSimulationTick() {
  const speeds = [
    { label:'Slow',   ms: 0.5 },
    { label:'Medium', ms: 1.2 },
    { label:'Fast',   ms: 2.1 },
  ];
  if (state.stopped) return;
  if (state.mode === 'Manual') {
    if (state.motorRunning) {
      const profile = MANUAL_DRIVE_PROFILES[state.manualDirection] || MANUAL_DRIVE_PROFILES.forward;
      const [minDistance, maxDistance] = profile.distance;
      state.distance = +(Math.random() * (maxDistance - minDistance) + minDistance).toFixed(1);
      state.speed = profile.label;
      state.speedMs = profile.ms;
    } else {
      state.distance = 0;
      state.speed = 'Idle';
      state.speedMs = 0;
      state.manualDirection = 'stop';
    }
    el('stat-distance').innerHTML = state.distance + '<span class="stat-unit">m</span>';
    el('stat-speed').textContent = state.speed;
    el('stat-speed-ms').textContent = state.speedMs + ' m/s';
    if (state.battery > 5 && state.motorRunning) state.battery = +(state.battery - 0.03).toFixed(2);
    const bat = Math.round(state.battery);
    el('stat-battery').innerHTML = bat + '<span class="stat-unit">%</span>';
    el('topbar-battery').textContent = bat + '%';
    el('battery-bar').style.width = bat + '%';
    const alertEl = el('obstacle-alert');
    alertEl.className = 'obstacle-alert safe';
    el('alert-sub').textContent = 'No Obstacles Detected - Path Clear';
    updateManualPanel();
    return;
  }
  state.distance = +(Math.random() * 2.5 + 0.5).toFixed(1);
  const s = speeds[Math.floor(Math.random() * speeds.length)];
  state.speed = s.label; state.speedMs = s.ms;
  el('stat-distance').innerHTML   = state.distance + '<span class="stat-unit">m</span>';
  el('stat-speed').textContent    = s.label;
  el('stat-speed-ms').textContent = s.ms + ' m/s';
  if (state.battery > 5) state.battery = +(state.battery - 0.05).toFixed(2);
  const bat = Math.round(state.battery);
  el('stat-battery').innerHTML     = bat + '<span class="stat-unit">%</span>';
  el('topbar-battery').textContent = bat + '%';
  el('battery-bar').style.width    = bat + '%';
  const obs = Math.random() < 0.08;
  const alertEl = el('obstacle-alert');
  alertEl.className = 'obstacle-alert ' + (obs ? 'warn' : 'safe');
  el('alert-sub').textContent = obs
    ? '⚠ Obstacle Detected — Stopping Cart'
    : 'No Obstacles Detected · Path Clear';
  updateManualPanel();
}

// ── UPTIME COUNTER ─────────────────────────────────
function startUptimeCounter() {
  setInterval(() => {
    state.uptime++;
    const h = String(Math.floor(state.uptime / 3600)).padStart(2,'0');
    const m = String(Math.floor((state.uptime % 3600) / 60)).padStart(2,'0');
    const s = String(state.uptime % 60).padStart(2,'0');
    el('csb-uptime').textContent = `${h}:${m}:${s}`;
  }, 1000);
}

// ── SPEED GRAPH ────────────────────────────────────
const graphHistory = Array(26).fill(0.5);
function startSpeedGraph() {
  const canvas = document.getElementById('speedGraph');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  function draw() {
    const w = canvas.width, h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    graphHistory.push(+(Math.random() * 0.8 + 0.1).toFixed(2));
    if (graphHistory.length > 26) graphHistory.shift();
    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, 'rgba(0,229,255,0.4)');
    grad.addColorStop(1, 'rgba(0,229,255,0)');
    ctx.fillStyle = grad;
    ctx.beginPath();
    graphHistory.forEach((v, i) => {
      const x = (i / (graphHistory.length - 1)) * w;
      const y = h - v * h;
      i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    });
    ctx.lineTo(w, h); ctx.lineTo(0, h);
    ctx.closePath(); ctx.fill();
    ctx.strokeStyle = '#00e5ff';
    ctx.lineWidth = 1.5;
    ctx.shadowColor = '#00e5ff';
    ctx.shadowBlur = 6;
    ctx.beginPath();
    graphHistory.forEach((v, i) => {
      const x = (i / (graphHistory.length - 1)) * w;
      const y = h - v * h;
      i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    });
    ctx.stroke();
    ctx.shadowBlur = 0;
  }
  draw();
  setInterval(draw, 1200);
}

// ══════════════════════════════════════════════════════
//  2. QUICK CONTROLS  —  POST /api/control
// ══════════════════════════════════════════════════════
async function activateCtrl(mode, btn) {
  if (mode === 'stop') return;

  // Optimistic UI update
  if (mode === 'manual') {
    setPage('manual', document.querySelector('[data-page="manual"]'));
  }
  if (mode !== 'navigate' && state.navActive) resetNavigationUI();
  state.stopped = false;
  state.mode = commandToMode(mode);
  syncModeUI(state.mode, false);
  if (mode === 'manual') {
    state.motorRunning = false;
    state.manualDirection = 'stop';
    state.hardwareMessage = 'Manual mode selected. Waiting for a direction command...';
    updateManualPanel();
  }

  // Send to backend
  try {
    const data = await postControlCommand(mode);
    applyStatus(data);
    showToast(`Mode switched to: ${state.mode}`);
  } catch (e) {
    showToast(`Control error: ${e.message}`);
    fetchStatus();
    console.warn('Control API error:', e);
  }
}

async function manualDrive(command, btn) {
  if (state.navActive) resetNavigationUI();

  const label = manualDirectionLabel(command);
  const isStop = command === 'stop';

  setButtonBusy(btn, true);
  state.stopped = isStop;
  state.mode = isStop ? 'Stopped' : 'Manual';
  state.motorRunning = !isStop;
  state.manualDirection = isStop ? 'stop' : command;
  syncModeUI(state.mode, state.stopped);
  state.hardwareMessage = isStop
    ? 'Sending stop command to Arduino...'
    : `Sending ${label.toLowerCase()} command to Arduino...`;
  updateManualPanel();

  try {
    const data = await postControlCommand(command);
    applyStatus(data);
    showToast(isStop ? 'Cart stopped' : `${label} command sent`);
  } catch (e) {
    showToast(`${label} failed: ${e.message}`);
    fetchStatus();
    console.warn(`${label} API error:`, e);
  } finally {
    setButtonBusy(btn, false);
  }
}

async function triggerStop(btn) {
  if (btn) {
    btn.style.transform = 'scale(0.95)';
    setTimeout(() => btn.style.transform = '', 200);
  }
  return manualDrive('stop', btn);
}

// ══════════════════════════════════════════════════════
//  3. NAVIGATION SEARCH  —  GET /api/search?item=...
// ══════════════════════════════════════════════════════
async function searchItem(val) {
  if (!val.trim()) return;
  el('nav-dest-text').textContent = `Searching: "${val}"`;
  showToast(`🔍 Locating: ${val}`);

  try {
    const res  = await fetch(`${API}/api/search?item=${encodeURIComponent(val)}`);
    const data = await res.json();

    el('nav-dest-text').textContent = `Found "${data.name}" at ${data.aisle}`;
    el('route-eta').textContent     = `~${data.eta}`;
    el('route-dist').textContent    = `~${data.distance}`;
    el('route-aisle').textContent   = data.aisle;

    // Rotate compass to item direction
    state.navAngle = data.direction;
    const arrow = document.getElementById('compass-arrow');
    if (arrow) arrow.style.transform = `rotate(${state.navAngle}deg)`;

    // Show route info panel
    el('route-info').style.display = 'flex';
  } catch (e) {
    // Fallback simulation
    const aisle = 'Aisle ' + String.fromCharCode(65 + Math.floor(Math.random() * 8));
    el('nav-dest-text').textContent = `Found "${val}" at ${aisle}`;
  }
}

// ══════════════════════════════════════════════════════
//  4. START NAVIGATION  —  POST /api/navigate
// ══════════════════════════════════════════════════════
async function startNavigation() {
  const btn  = el('nav-start-btn');
  const dest = el('nav-search').value.trim() || 'Nearest aisle';
  state.navActive = !state.navActive;

  if (state.navActive) {
    state.previousMode = state.stopped ? 'Stopped' : state.mode;
    btn.classList.add('active');
    el('nav-btn-text').textContent  = 'Stop Navigation';
    el('nav-dest-text').textContent = `Navigating to: ${dest}`;
    el('route-info').style.display  = 'flex';
    showToast(`🧭 Navigation started: ${dest}`);

    // Notify backend
    try {
      const res  = await fetch(`${API}/api/navigate`, { method: 'POST' });
      const data = await res.json();
      applyStatus(data);
    } catch (e) {
      console.warn('Navigate API unreachable.');
    }

    // Compass spin during navigation
    clearInterval(window._compassInterval);
    window._compassInterval = setInterval(() => {
      state.navAngle = (state.navAngle + 8) % 360;
      const arrow = document.getElementById('compass-arrow');
      if (arrow) arrow.style.transform = `rotate(${state.navAngle}deg)`;
    }, 150);

    // Also search the item if typed
    if (el('nav-search').value.trim()) {
      searchItem(el('nav-search').value.trim());
    } else {
      el('route-eta').textContent   = '~' + (Math.floor(Math.random() * 4) + 1) + ' min';
      el('route-dist').textContent  = '~' + (Math.floor(Math.random() * 60) + 15) + 'm';
      el('route-aisle').textContent = 'A-' + (Math.floor(Math.random() * 8) + 1);
    }
  } else {
    resetNavigationUI();
    showToast('Navigation stopped');

    const resumeMode = state.previousMode && state.previousMode !== 'Navigate'
      ? state.previousMode
      : 'Follow Me';

    try {
      const res = await fetch(`${API}/api/control`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ command: modeToCommand(resumeMode) }),
      });
      const data = await res.json();
      applyStatus(data);
    } catch (e) {
      syncModeUI(resumeMode, resumeMode === 'Stopped');
      console.warn('Unable to restore the previous mode after navigation stopped.');
    }
  }
}

// ── COMPASS ────────────────────────────────────────
function rotateCompass() {
  state.navAngle = (state.navAngle + Math.floor(Math.random() * 80 - 30) + 360) % 360;
  const arrow = document.getElementById('compass-arrow');
  if (arrow) arrow.style.transform = `rotate(${state.navAngle}deg)`;
}

// ══════════════════════════════════════════════════════
//  5. BILLING  —  GET /api/cart  +  POST /api/cart/remove
// ══════════════════════════════════════════════════════
async function fetchCart() {
  try {
    const res  = await fetch(`${API}/api/cart`);
    const data = await res.json();
    // Convert DB format to local items array format
    items = data.items.map(row => ({
      id:    row.id,          // cart row id (used for removal)
      name:  row.name,
      qty:   `${row.qty}x`,
      price: row.price,
    }));
    renderItems();
  } catch (e) {
    // Backend offline – keep default empty or use hardcoded seed
    console.warn('Cart API unreachable, using local state.');
    renderItems();
  }
}

function calcTotal() {
  return items.reduce((s, i) => s + i.price, 0);
}

function renderItems() {
  const list = el('items-list');
  list.innerHTML = '';
  items.forEach(item => {
    const row = document.createElement('div');
    row.className = 'item-row';
    row.dataset.id = item.id;
    row.innerHTML = `
      <span class="item-name">${item.name}</span>
      <div class="item-meta">
        <span class="item-qty">${item.qty}</span>
        <span class="item-price">₹${item.price.toFixed(2)}</span>
        <button class="item-del" onclick="removeItem(${item.id})" title="Remove">✕</button>
      </div>
    `;
    list.appendChild(row);
  });
  updateBillTotals();
}

function updateBillTotals() {
  const total = calcTotal();
  el('bill-total').textContent = total.toLocaleString('en-IN', { minimumFractionDigits: 2 });
  el('bill-count').textContent = items.length;
}

async function removeItem(cartId) {
  const idx = items.findIndex(i => i.id === cartId);
  if (idx < 0) return;
  const name = items[idx].name;

  // Optimistic remove
  items.splice(idx, 1);
  renderItems();
  showToast(`Removed: ${name}`);

  // Tell backend
  try {
    const res  = await fetch(`${API}/api/cart/remove`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ cart_id: cartId }),
    });
    const data = await res.json();
    // Sync with server truth
    items = data.items.map(row => ({
      id:    row.id,
      name:  row.name,
      qty:   `${row.qty}x`,
      price: row.price,
    }));
    renderItems();
  } catch (e) {
    console.warn('Remove API unreachable, optimistic update kept.');
  }
}

// Add a random item from catalogue via admin-added items
async function addRandomItem() {
  // Fetch available catalogue items and pick one not in cart
  try {
    const res  = await fetch(`${API}/api/admin/items`);
    const data = await res.json();
    const cartIds = items.map(i => i.name);
    const available = data.items.filter(it => !cartIds.includes(it.name));

    if (!available.length) {
      showToast('All catalogue items already in cart!');
      return;
    }

    const pick = available[Math.floor(Math.random() * available.length)];
    const qty  = Math.floor(Math.random() * 3) + 1;

    const addRes = await fetch(`${API}/api/cart/add`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ item_id: pick.id, qty }),
    });
    const addData = await addRes.json();
    items = addData.items.map(row => ({
      id:    row.id,
      name:  row.name,
      qty:   `${row.qty}x`,
      price: row.price,
    }));
    renderItems();
    showToast(`Added: ${pick.name}`);
  } catch (e) {
    // Fallback: purely local add
    const name  = extraItems[Math.floor(Math.random() * extraItems.length)];
    const qty   = Math.floor(Math.random() * 3) + 1;
    const price = +(Math.random() * 300 + 30).toFixed(2);
    items.push({ id: nextId++, name, qty: `${qty}x`, price });
    renderItems();
    showToast(`Added: ${name}`);
  }
}

// ── BILL MODAL ──────────────────────────────────────
function openBillModal() {
  const body = el('modal-body');
  body.innerHTML = '';
  items.forEach(item => {
    const row = document.createElement('div');
    row.className = 'modal-item-row';
    row.innerHTML = `
      <span style="font-family:var(--font-body);font-size:13px;color:var(--text-mid)">${item.name}</span>
      <div style="display:flex;gap:14px;align-items:center">
        <span style="font-family:var(--font-mono);font-size:11px;color:var(--text-dim)">${item.qty}</span>
        <span style="font-family:var(--font-mono);font-size:13px;color:var(--cyan)">₹${item.price.toFixed(2)}</span>
      </div>
    `;
    body.appendChild(row);
  });
  const total = calcTotal();
  el('modal-total').textContent = total.toLocaleString('en-IN', { minimumFractionDigits: 2 });
  el('bill-modal').classList.add('open');
}

function closeBillModal(e) {
  if (!e || e.target === el('bill-modal')) {
    el('bill-modal').classList.remove('open');
  }
}

// ══════════════════════════════════════════════════════
//  6. CHECKOUT / QR  —  GET /api/checkout
// ══════════════════════════════════════════════════════
async function triggerCheckout() {
  showToast('⏳ Generating payment QR…');
  try {
    const res  = await fetch(`${API}/api/checkout`);
    const data = await res.json();
    showQRModal(data);
  } catch (e) {
    showToast('❌ Checkout failed – backend offline');
  }
}

function showQRModal(data) {
  // Build a temporary overlay with the QR code
  const existing = document.getElementById('qr-overlay');
  if (existing) existing.remove();

  const overlay = document.createElement('div');
  overlay.id = 'qr-overlay';
  overlay.style.cssText = `
    position:fixed;inset:0;background:rgba(0,0,0,0.85);
    display:flex;align-items:center;justify-content:center;z-index:9999;
    backdrop-filter:blur(8px);
  `;
  overlay.innerHTML = `
    <div style="background:#0d1117;border:1px solid #00e5ff44;border-radius:16px;
                padding:36px;text-align:center;max-width:340px;width:90%;
                box-shadow:0 0 60px #00e5ff22;">
      <div style="font-family:var(--font-display,monospace);color:#00e5ff;
                  font-size:14px;letter-spacing:3px;margin-bottom:6px;">UPI PAYMENT</div>
      <div style="font-family:monospace;color:#6c7a8a;font-size:12px;margin-bottom:20px;">
        Scan with any UPI app
      </div>
      <img src="data:image/png;base64,${data.qr_base64}"
           style="width:200px;height:200px;border-radius:8px;border:2px solid #00e5ff33;" />
      <div style="font-family:monospace;color:#00e5ff;font-size:22px;
                  margin-top:20px;font-weight:700;">
        ₹${data.total.toLocaleString('en-IN',{minimumFractionDigits:2})}
      </div>
      <div style="font-family:monospace;color:#4a5a6a;font-size:11px;margin-top:6px;">
        ${data.item_count} items · kartsage@upi
      </div>
      <button onclick="document.getElementById('qr-overlay').remove()"
              style="margin-top:24px;padding:10px 32px;background:transparent;
                     border:1px solid #00e5ff;color:#00e5ff;border-radius:8px;
                     font-family:monospace;font-size:13px;cursor:pointer;
                     letter-spacing:2px;">
        CLOSE
      </button>
    </div>
  `;
  overlay.addEventListener('click', e => {
    if (e.target === overlay) overlay.remove();
  });
  document.body.appendChild(overlay);
}

// Wire "PAY NOW" button in existing modal to checkout
document.addEventListener('DOMContentLoaded', () => {
  // Replace the existing PAY NOW button's onclick
  const payBtn = document.querySelector('#bill-modal .nav-start-btn');
  if (payBtn) {
    payBtn.onclick = () => {
      closeBillModal();
      triggerCheckout();
    };
  }
});

// ══════════════════════════════════════════════════════
//  7. ADMIN PANEL  —  POST /api/admin/add-item
// ══════════════════════════════════════════════════════
function buildAdminPanel() {
  const adminPage = document.getElementById('page-admin');
  if (!adminPage) return;

  // Inject admin form into the placeholder-page div
  const placeholder = adminPage.querySelector('.placeholder-page');
  if (!placeholder) return;

  placeholder.innerHTML = `
    <div class="placeholder-icon">
      <svg width="60" height="60" viewBox="0 0 24 24" fill="none" stroke="#00e5ff" stroke-width="1">
        <circle cx="12" cy="12" r="3"/>
        <path d="M19.07 4.93a10 10 0 0 1 0 14.14M4.93 19.07a10 10 0 0 1 0-14.14"/>
      </svg>
    </div>
    <p style="margin-bottom:28px">System diagnostics, cart management, and admin configuration.</p>

    <div id="admin-form-wrap" style="
      max-width:480px;margin:0 auto;text-align:left;
      background:#0d1117;border:1px solid #00e5ff22;border-radius:12px;padding:28px;
    ">
      <div style="font-family:var(--font-display,monospace);color:#00e5ff;
                  font-size:12px;letter-spacing:3px;margin-bottom:20px;">
        ADD ITEM TO CATALOGUE
      </div>

      <div style="display:flex;flex-direction:column;gap:14px;">
        <div>
          <label style="font-family:monospace;font-size:11px;color:#6c7a8a;
                        letter-spacing:1px;display:block;margin-bottom:6px;">
            ITEM NAME
          </label>
          <input id="admin-name" type="text" placeholder="e.g. Amul Butter 100g"
                 class="nav-search" style="width:100%;box-sizing:border-box;" />
        </div>
        <div style="display:flex;gap:12px;">
          <div style="flex:1;">
            <label style="font-family:monospace;font-size:11px;color:#6c7a8a;
                          letter-spacing:1px;display:block;margin-bottom:6px;">
              PRICE (₹)
            </label>
            <input id="admin-price" type="number" min="0" step="0.01"
                   placeholder="e.g. 75.00"
                   class="nav-search" style="width:100%;box-sizing:border-box;" />
          </div>
          <div style="flex:1;">
            <label style="font-family:monospace;font-size:11px;color:#6c7a8a;
                          letter-spacing:1px;display:block;margin-bottom:6px;">
              AISLE / POSITION
            </label>
            <input id="admin-pos" type="text" placeholder="e.g. B4"
                   class="nav-search" style="width:100%;box-sizing:border-box;" />
          </div>
        </div>
        <button onclick="adminAddItem()"
                class="nav-start-btn" style="margin-top:8px;width:100%;">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none"
               stroke="currentColor" stroke-width="2">
            <line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>
          </svg>
          <span>ADD TO CATALOGUE</span>
        </button>
      </div>
    </div>

    <div id="admin-catalogue" style="max-width:480px;margin:24px auto 0;text-align:left;">
      <div style="font-family:monospace;font-size:11px;color:#6c7a8a;
                  letter-spacing:2px;margin-bottom:12px;">
        CURRENT CATALOGUE
      </div>
      <div id="admin-items-list" style="display:flex;flex-direction:column;gap:6px;">
        <div style="font-family:monospace;font-size:12px;color:#4a5a6a;">Loading…</div>
      </div>
    </div>
  `;

  loadAdminCatalogue();
}

async function loadAdminCatalogue() {
  const listEl = el('admin-items-list');
  if (!listEl) return;
  try {
    const res  = await fetch(`${API}/api/admin/items`);
    const data = await res.json();
    listEl.innerHTML = '';
    data.items.forEach(item => {
      const row = document.createElement('div');
      row.style.cssText = `
        display:flex;justify-content:space-between;align-items:center;
        background:#111827;border:1px solid #1a2233;border-radius:8px;
        padding:10px 14px;
      `;
      row.innerHTML = `
        <span style="font-family:monospace;font-size:12px;color:#b0bec5;">${item.name}</span>
        <div style="display:flex;gap:14px;align-items:center;">
          <span style="font-family:monospace;font-size:11px;color:#4a5a6a;">${item.position}</span>
          <span style="font-family:monospace;font-size:12px;color:#00e5ff;">₹${item.price.toFixed(2)}</span>
        </div>
      `;
      listEl.appendChild(row);
    });
  } catch (e) {
    if (listEl) listEl.innerHTML =
      '<div style="font-family:monospace;font-size:12px;color:#ef4444;">Backend offline</div>';
  }
}

async function adminAddItem() {
  const name  = (el('admin-name').value  || '').trim();
  const price = parseFloat(el('admin-price').value);
  const pos   = (el('admin-pos').value   || '').trim().toUpperCase();

  if (!name || isNaN(price) || !pos) {
    showToast('⚠ Fill in all fields');
    return;
  }

  try {
    const res  = await fetch(`${API}/api/admin/add-item`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, price, position: pos }),
    });
    const data = await res.json();
    if (data.success) {
      showToast(`✅ Added: ${data.item.name}`);
      el('admin-name').value  = '';
      el('admin-price').value = '';
      el('admin-pos').value   = '';
      loadAdminCatalogue(); // Refresh list
    } else {
      showToast('❌ Error: ' + (data.error || 'Unknown'));
    }
  } catch (e) {
    showToast('❌ Backend offline');
  }
}

// ── TOAST ──────────────────────────────────────────
let _toastTimer;
function showToast(msg) {
  const t = el('toast');
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => t.classList.remove('show'), 2600);
}

// ── UTILS ──────────────────────────────────────────
function el(id) { return document.getElementById(id); }

// ── KEYBOARD SHORTCUTS ──────────────────────────────
document.addEventListener('keydown', e => {
  if (['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)) return;
  const arrowMap = {
    ArrowUp: 'forward',
    ArrowDown: 'backward',
    ArrowLeft: 'left',
    ArrowRight: 'right',
  };
  if (arrowMap[e.key]) {
    e.preventDefault();
    if (e.repeat) return;
    manualDrive(arrowMap[e.key], document.getElementById(`manual-${arrowMap[e.key]}-btn`));
    return;
  }
  if (e.key === 'f' || e.key === 'F') activateCtrl('follow',   document.getElementById('btn-follow'));
  if (e.key === 'n' || e.key === 'N') activateCtrl('navigate', document.getElementById('btn-navigate'));
  if (e.key === 'm' || e.key === 'M') activateCtrl('manual',   document.getElementById('btn-manual'));
  if (e.key === 's' || e.key === 'S') triggerStop(document.getElementById('btn-stop'));
  if (e.key === 'Escape') closeBillModal();
});
