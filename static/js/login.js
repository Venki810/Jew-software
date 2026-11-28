/* Login page behaviour: rate ticker, tabs, password, PIN keypad, fingerprint, sign-up */
const msg = (t, kind = 'err') => { const m = $('#msg'); m.textContent = t || ''; m.className = 'msg ' + (t ? kind : ''); };
const store = {get: k => { try { return localStorage.getItem(k); } catch (e) { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} }, del: k => { try { localStorage.removeItem(k); } catch (e) {} }};

/* ---- live rate ticker ---- */
async function loadTicker() {
  try {
    const rows = await (await fetch('/api/rates')).json();
    const one = rows.map(r => {
      const up = r.change_pct >= 0;
      return `<span class="t-item"><span class="m">${r.label}</span><b>${inr(r.rate)}</b><span class="u">${r.unit}</span><span class="${up ? 'up' : 'down'}"><i class="bi bi-caret-${up ? 'up' : 'down'}-fill"></i> ${Math.abs(r.change_pct).toFixed(2)}%</span></span>`;
    }).join('');
    const upd = rows[0] ? new Date(rows[0].updated.replace(' ', 'T')).toLocaleString('en-IN', {day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit'}) : '';
    const stamp = `<span class="t-item"><span class="u"><i class="bi bi-clock me-1"></i>Updated ${upd}</span></span>`;
    const block = one + stamp;
    $('#tickerTrack').innerHTML = block + block + block + block;     // repeated so the scroll loops seamlessly
  } catch (e) { $('#tickerTrack').innerHTML = '<span class="t-item">Rates unavailable</span>'; }
}
loadTicker(); setInterval(loadTicker, 60000);

/* ---- sparkles ---- */
(() => {
  const s = $('#sparkles');
  for (let i = 0; i < 28; i++) { const e = document.createElement('i'); e.style.left = Math.random() * 100 + '%'; e.style.top = Math.random() * 100 + '%'; e.style.animationDelay = (Math.random() * 4) + 's'; e.style.animationDuration = (3 + Math.random() * 4) + 's'; s.appendChild(e); }
})();

/* ---- tabs ---- */
$$('.nav-tabs-j button').forEach(b => b.addEventListener('click', () => {
  $$('.nav-tabs-j button').forEach(x => x.classList.toggle('on', x === b));
  $$('.pane').forEach(p => p.classList.toggle('on', p.id === b.dataset.pane));
  msg('');
  if (b.dataset.pane === 'pPin') (($('#uid2').value ? null : $('#uid2')) || {focus() {}}).focus();
}));

/* ---- remind me ---- */
const savedUid = store.get('jbsm-uid');
if (savedUid) { $('#uid1').value = savedUid; $('#uid2').value = savedUid; $('#remind').checked = true; $('#pw1').focus(); }
const remember = () => $('#remind').checked;
const rememberUid = uid => { if (remember()) store.set('jbsm-uid', uid); else store.del('jbsm-uid'); };
$('#uid1').addEventListener('input', () => { $('#uid2').value = $('#uid1').value; });
$('#showPw').addEventListener('click', () => { const p = $('#pw1'); p.type = p.type === 'password' ? 'text' : 'password'; });

async function submit(btn, url, body) {
  btn.disabled = true; msg('');
  try {
    const d = await api(url, {method: 'POST', body});
    msg('Welcome! Opening your dashboard…', 'ok');
    location.href = d.redirect;
  } catch (e) { msg(e.message); btn.disabled = false; return null; }
}

/* ---- 1. password ---- */
$('#pPass').addEventListener('submit', e => {
  e.preventDefault();
  const uid = $('#uid1').value.trim(); rememberUid(uid);
  submit($('#btnPass'), '/auth/login', {user_id: uid, password: $('#pw1').value, remember: remember()});
});

/* ---- 2. PIN keypad ---- */
let pin = '';
const drawPin = () => { $$('#pinDots span').forEach((d, i) => d.classList.toggle('f', i < pin.length)); $('#btnPin').disabled = pin.length < 4; };
function keyIn(k) {
  if (k === 'clear') pin = ''; else if (k === 'back') pin = pin.slice(0, -1); else if (pin.length < 6) pin += k;
  drawPin();
}
$$('#keypad button').forEach(b => b.addEventListener('click', () => keyIn(b.dataset.k)));
document.addEventListener('keydown', e => {
  if (!$('#pPin').classList.contains('on') || e.target.matches('input')) return;
  if (/^\d$/.test(e.key)) keyIn(e.key); else if (e.key === 'Backspace') keyIn('back'); else if (e.key === 'Enter' && pin.length >= 4) $('#btnPin').click();
});
$('#btnPin').addEventListener('click', async () => {
  const uid = $('#uid2').value.trim();
  if (!uid) { msg('Enter your User ID first'); return; }
  rememberUid(uid);
  const r = await submit($('#btnPin'), '/auth/pin', {user_id: uid, pin, remember: remember()});
  if (r === null) { pin = ''; drawPin(); }
});

/* ---- 3. fingerprint ---- */
async function scan() {
  const th = $('#thumb'); th.classList.add('scan'); msg('Place your thumb on the scanner…', 'ok');
  try {
    const cap = await captureFingerprint(true);
    await submit($('#btnFp'), '/auth/fingerprint', {template: cap.template, demo: cap.demo, remember: remember()});
  } catch (e) { msg(e.message); }
  th.classList.remove('scan');
}
$('#btnFp').addEventListener('click', scan);
$('#thumb').addEventListener('click', scan);

/* ---- 4. create account ---- */
let method = 'admin';
$$('.seg button').forEach(b => b.addEventListener('click', () => {
  method = b.dataset.v;
  $$('.seg button').forEach(x => x.classList.toggle('on', x === b));
  $('#vAdmin').style.display = method === 'admin' ? '' : 'none';
  $('#vDob').style.display = method === 'dob' ? '' : 'none';
}));
$('#pNew').addEventListener('submit', async e => {
  e.preventDefault();
  const btn = $('#btnNew'); btn.disabled = true; msg('');
  try {
    const d = await api('/auth/signup', {method: 'POST', body: {
      full_name: $('#nName').value, user_id: $('#nUid').value, phone: $('#nPhone').value, password: $('#nPw').value, pin: $('#nPin').value,
      verify_method: method, admin_password: $('#nAdminPw')?.value, dob: $('#nDob')?.value}});
    msg(d.message, 'ok');
    $('#uid1').value = $('#uid2').value = $('#nUid').value;
    e.target.reset();
    setTimeout(() => $$('.nav-tabs-j button')[0].click(), 1200);
    setTimeout(() => msg(d.message, 'ok'), 1300);
  } catch (x) { msg(x.message); }
  btn.disabled = false;
});
$('#forgot').addEventListener('click', e => { e.preventDefault(); msg('Forgot your password or PIN? Ask an Admin to reset it from Employees.', 'ok'); });
