/* JBSM shared front-end helpers: fetch wrapper, Indian formatting, toasts, sidebar, search, rates, theme */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const CSRF = () => document.querySelector('meta[name=csrf-token]')?.content || '';

/* ---- Indian formatting ---- */
const inr = (v, d = 0) => '₹ ' + Number(v || 0).toLocaleString('en-IN', {minimumFractionDigits: d, maximumFractionDigits: d});
const num = (v, d = 0) => Number(v || 0).toLocaleString('en-IN', {minimumFractionDigits: d, maximumFractionDigits: d});
const wt3 = v => Number(v || 0).toLocaleString('en-IN', {minimumFractionDigits: 3, maximumFractionDigits: 3});
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

/* ---- fetch wrapper: JSON in/out, CSRF header, friendly errors ---- */
async function api(url, opts = {}) {
  const o = {method: 'GET', headers: {}, ...opts};
  if (o.body && !(o.body instanceof FormData)) {
    o.headers['Content-Type'] = 'application/json';
    o.body = JSON.stringify(o.body);
  }
  if (o.method !== 'GET') o.headers['X-CSRF-Token'] = CSRF();
  let r;
  try { r = await fetch(url, o); } catch (e) { throw new Error('Cannot reach the server'); }
  if (r.status === 401) { location.href = '/login'; throw new Error('Signed out'); }
  let data = {};
  try { data = await r.json(); } catch (e) {}
  if (!r.ok || data.ok === false) throw new Error(data.error || 'Request failed (' + r.status + ')');
  return data;
}

function toast(msg, type = 'success') {
  let w = $('.toast-wrap');
  if (!w) { w = document.createElement('div'); w.className = 'toast-wrap'; document.body.appendChild(w); }
  const el = document.createElement('div');
  el.className = `toast align-items-center text-bg-${type} border-0 show`;
  el.innerHTML = `<div class="d-flex"><div class="toast-body">${esc(msg)}</div><button class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button></div>`;
  w.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}
const fail = e => toast(e.message || String(e), 'danger');

/* ---- theme / sidebar / fullscreen ---- */
(function () {
  try { if (localStorage.getItem('jbsm-theme') === 'dark') document.documentElement.setAttribute('data-bs-theme', 'dark'); } catch (e) {}
})();
document.addEventListener('DOMContentLoaded', () => {
  const themeBtn = $('#themeToggle');
  const syncIcon = () => { if (themeBtn) themeBtn.innerHTML = document.documentElement.dataset.bsTheme === 'dark' ? '<i class="bi bi-sun"></i>' : '<i class="bi bi-moon-stars"></i>'; };
  syncIcon();
  themeBtn?.addEventListener('click', () => {
    const dark = document.documentElement.dataset.bsTheme !== 'dark';
    document.documentElement.dataset.bsTheme = dark ? 'dark' : 'light';
    try { localStorage.setItem('jbsm-theme', dark ? 'dark' : 'light'); } catch (e) {}
    syncIcon(); window.dispatchEvent(new Event('themechange'));
  });
  try { if (innerWidth >= 992 && localStorage.getItem('jbsm-mini') === '1') document.body.classList.add('side-mini'); } catch (e) {}
  $('#sidebarToggle')?.addEventListener('click', () => {
    if (innerWidth < 992) document.body.classList.toggle('side-open');
    else { document.body.classList.toggle('side-mini'); try { localStorage.setItem('jbsm-mini', document.body.classList.contains('side-mini') ? '1' : '0'); } catch (e) {} }
  });
  document.addEventListener('click', e => { if (document.body.classList.contains('side-open') && !e.target.closest('.sidebar,#sidebarToggle')) document.body.classList.remove('side-open'); });
  $('#fullscreenToggle')?.addEventListener('click', () => { document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen?.(); });

  /* navbar date picker (drives the dashboard) */
  const gd = $('#globalDate');
  if (gd) {
    let saved = null; try { saved = sessionStorage.getItem('jbsm-date'); } catch (e) {}
    gd.value = saved || gd.dataset.today;
    gd.addEventListener('change', () => { try { sessionStorage.setItem('jbsm-date', gd.value || ''); } catch (e) {} window.dispatchEvent(new Event('datechange')); });
  }
  loadRates(); setInterval(loadRates, 60000);
  loadNotifications();
  initSearch();
  initProfile();
});
const selectedDate = () => $('#globalDate')?.value || '';

/* ---- live rate card in the sidebar ---- */
async function loadRates() {
  const box = $('#rateCard'); if (!box) return;
  try {
    const rows = await (await fetch('/api/rates')).json();
    const want = ['Gold24', 'Gold22', 'Silver'];
    box.querySelector('.rate-body').innerHTML = rows.filter(r => want.includes(r.metal)).map(r => {
      const up = r.change_pct >= 0;
      return `<div class="rate-row"><div>${r.label}<br><small>${r.unit}</small></div><div><b>${inr(r.rate)}</b><span class="${up ? 'chg-up' : 'chg-down'}"><i class="bi bi-caret-${up ? 'up' : 'down'}-fill"></i> ${Math.abs(r.change_pct).toFixed(2)}%</span></div></div>`;
    }).join('');
    const u = rows[0]?.updated; if (u) $('#rateUpdated').textContent = 'Last updated: ' + new Date(u.replace(' ', 'T')).toLocaleString('en-IN', {day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit'});
  } catch (e) {}
}

async function loadNotifications() {
  const b = $('#notifBadge'); if (!b) return;
  try {
    const d = await api('/api/notifications');
    b.textContent = d.count; b.style.display = d.count ? 'grid' : 'none';
    $('#notifList').innerHTML = d.items.length ? d.items.map(i => `<a class="dropdown-item d-flex gap-2 align-items-start py-2" href="${i.url}"><i class="bi bi-${i.icon} text-${i.color} mt-1"></i><span class="small text-wrap">${esc(i.text)}</span></a>`).join('') : '<div class="dropdown-item-text small text-muted">You are all caught up 🎉</div>';
  } catch (e) {}
}

function initSearch() {
  const inp = $('#globalSearch'), box = $('#searchResults'); if (!inp) return;
  let t;
  inp.addEventListener('input', () => {
    clearTimeout(t);
    t = setTimeout(async () => {
      if (inp.value.trim().length < 2) { box.style.display = 'none'; return; }
      try {
        const d = await api('/api/search?q=' + encodeURIComponent(inp.value.trim()));
        box.innerHTML = d.results.length ? d.results.map(r => `<a href="${r.url}"><i class="bi bi-${r.icon} text-primary"></i><div><div class="fw-semibold">${esc(r.label)}</div><small class="text-muted">${r.kind} · ${esc(r.sub || '')}</small></div></a>`).join('') : '<div class="p-3 text-muted small">No matches</div>';
        box.style.display = 'block';
      } catch (e) {}
    }, 250);
  });
  document.addEventListener('click', e => { if (!e.target.closest('.global-search')) box.style.display = 'none'; });
}

/* ---- profile: change PIN / password / enroll fingerprint ---- */
function initProfile() {
  $('#pfPinForm')?.addEventListener('submit', async e => {
    e.preventDefault();
    try { await api('/api/profile/pin', {method: 'POST', body: {password: $('#pfPinPw').value, pin: $('#pfPin').value}}); toast('PIN updated'); e.target.reset(); } catch (x) { fail(x); }
  });
  $('#pfPwForm')?.addEventListener('submit', async e => {
    e.preventDefault();
    try { await api('/api/profile/password', {method: 'POST', body: {password: $('#pfOldPw').value, new_password: $('#pfNewPw').value}}); toast('Password updated'); e.target.reset(); } catch (x) { fail(x); }
  });
  $('#pfFpBtn')?.addEventListener('click', async () => {
    try {
      const pw = $('#pfFpPw').value; if (!pw) throw new Error('Enter your password first');
      const cap = await captureFingerprint(true);
      await api('/api/profile/fingerprint', {method: 'POST', body: {password: pw, template: cap.template, demo: cap.demo}});
      toast('Fingerprint enrolled - you can now sign in with your thumb');
    } catch (x) { fail(x); }
  });
}

/* ---- USB fingerprint scanner via the vendor's RD Service (Mantra / Morpho / Startek ...) ----
   The vendor's RD Service runs on the staff PC at http://127.0.0.1:11100-11120 and answers
   a CAPTURE request with a PID block. Browser JS cannot talk to USB directly - this is the
   standard way. If no scanner/service is found we offer the "demo thumb code" (dev only). */
async function captureFingerprint(allowDemo) {
  const pid = '<PidOptions ver="1.0"><Opts fCount="1" fType="2" iCount="0" pCount="0" format="0" pidVer="2.0" timeout="10000" posh="UNKNOWN" env="P"/></PidOptions>';
  for (let port = 11100; port <= 11102; port++) {
    try {
      const r = await fetch(`http://127.0.0.1:${port}/rd/capture`, {method: 'CAPTURE', body: pid, headers: {'Content-Type': 'text/xml; charset=utf-8'}});
      const xml = new DOMParser().parseFromString(await r.text(), 'text/xml');
      const resp = xml.querySelector('Resp');
      if (resp && resp.getAttribute('errCode') !== '0') throw new Error(resp.getAttribute('errInfo') || 'Scan failed - place the thumb again');
      const data = xml.querySelector('Data')?.textContent;
      if (data) return {template: data, demo: false};
    } catch (e) { if (e.message && !/Failed to fetch|NetworkError|Load failed/.test(e.message)) throw e; }
  }
  if (allowDemo && window.JBSM_FP_DEMO) {
    const code = prompt('No USB fingerprint scanner / RD Service detected.\n\nDEMO MODE: type any secret thumb code (4+ characters). Use the same code to sign in later.');
    if (code && code.length >= 4) return {template: 'DEMO:' + code, demo: true};
    throw new Error('Cancelled');
  }
  throw new Error('No fingerprint scanner found. Plug in the device and start its RD Service.');
}
