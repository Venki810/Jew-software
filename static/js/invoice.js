/* Billing screen. The maths mirrors utils/billing.py; the server recomputes everything on save. */
const app = $('#billApp'), GM = +app.dataset.gm, GK = +app.dataset.gk;
$('#lbGm').textContent = GM; $('#lbGk').textContent = GK;
let RATES = {Gold24: 0, Gold22: 0, Silver: 0, Platinum: 0};
const r2 = x => Math.round((x + 1e-9) * 100) / 100;

function ratePerGm(cat, purity) {
  const p = (purity || '').toUpperCase();
  if (cat === 'Silver') return RATES.Silver / 1000 * (p === '925' ? 0.925 / 0.999 : 1);
  if (cat === 'Platinum') return RATES.Platinum;
  let k = 22; if (p.endsWith('K')) k = parseInt(p) || 22;
  return RATES.Gold24 * k / 24;
}

fetch('/api/rates').then(r => r.json()).then(rows => { rows.forEach(r => RATES[r.metal] = r.rate); recalc(); });

/* ---- item rows ---- */
function addRow(it = {}) {
  const tr = document.createElement('tr');
  const catSel = CATS.map((c, i) => `<option value="${CAT_IDS[i]}" ${it.category_id == CAT_IDS[i] ? 'selected' : ''}>${c}</option>`).join('');
  tr.dataset.itemId = it.id || '';
  tr.innerHTML = `
    <td><input class="form-control tag" style="width:80px" value="${esc(it.tag_no || '')}"></td>
    <td><input class="form-control desc" style="min-width:150px" value="${esc(it.name || '')}" placeholder="Item name"></td>
    <td><select class="form-select cat">${catSel}</select></td>
    <td><input class="form-control pur" style="width:64px" value="${esc(it.purity || '22K')}"></td>
    <td><input type="number" step="0.001" min="0" class="form-control gross" style="width:82px" value="${it.gross_wt ?? ''}"></td>
    <td><input type="number" step="0.001" min="0" class="form-control net" style="width:82px" value="${it.net_wt ?? ''}"></td>
    <td><input type="number" step="0.001" min="0" class="form-control stonewt" style="width:72px" value="${it.stone_wt ?? 0}"></td>
    <td><input type="number" step="0.01" min="0" class="form-control rate" style="width:92px" value="${it.rate ?? ''}"></td>
    <td><div class="input-group input-group-sm flex-nowrap"><input type="number" step="0.01" min="0" class="form-control mk" style="width:64px" value="${it.making_value ?? 0}"><select class="form-select mkt" style="width:56px"><option value="%" ${it.making_type !== 'gm' ? 'selected' : ''}>%</option><option value="gm" ${it.making_type === 'gm' ? 'selected' : ''}>₹/g</option></select></div></td>
    <td><input type="number" step="0.01" min="0" class="form-control waste" style="width:66px" value="${it.wastage_pct ?? 0}"></td>
    <td><input type="number" step="0.01" min="0" class="form-control stone" style="width:84px" value="${it.stone_charge ?? 0}"></td>
    <td class="text-end fw-semibold line">₹ 0</td>
    <td><button type="button" class="btn btn-sm btn-outline-danger del"><i class="bi bi-x-lg"></i></button></td>`;
  $('#rows').appendChild(tr);
  // manual row: when category/purity change, refresh the live rate
  if (it.rate === undefined) tr.querySelector('.rate').value = r2(ratePerGm(CATS[CAT_IDS.indexOf(+tr.querySelector('.cat').value)], tr.querySelector('.pur').value));
  tr.querySelector('.del').onclick = () => { tr.remove(); recalc(); };
  tr.querySelector('.gross').addEventListener('input', () => { const n = tr.querySelector('.net'); if (!n.value) { n.value = tr.querySelector('.gross').value; recalc(); } });
  ['.cat', '.pur'].forEach(s => tr.querySelector(s).addEventListener('change', () => {
    tr.querySelector('.rate').value = r2(ratePerGm(CATS[CAT_IDS.indexOf(+tr.querySelector('.cat').value)], tr.querySelector('.pur').value)); recalc();
  }));
  tr.addEventListener('input', recalc);
  recalc();
}
$('#addRow').onclick = () => addRow();

function readRow(tr) {
  const v = s => parseFloat(tr.querySelector(s).value) || 0;
  return {item_id: tr.dataset.itemId || null, tag_no: tr.querySelector('.tag').value, description: tr.querySelector('.desc').value, category_id: +tr.querySelector('.cat').value,
    purity: tr.querySelector('.pur').value, gross_wt: v('.gross'), net_wt: v('.net'), stone_wt: v('.stonewt'), rate: v('.rate'), making_value: v('.mk'),
    making_type: tr.querySelector('.mkt').value, wastage_pct: v('.waste'), stone_charge: v('.stone')};
}
function calcLine(l) {
  const metal = l.net_wt * l.rate, making = l.making_type === '%' ? metal * l.making_value / 100 : l.net_wt * l.making_value;
  const wastage = l.net_wt * l.wastage_pct / 100 * l.rate;
  return {metal, making, wastage, stone: l.stone_charge, total: metal + making + wastage + l.stone_charge, metalBase: metal + wastage + l.stone_charge, makingBase: making};
}

let T = {total: 0};
function recalc() {
  const rows = $$('#rows tr'); $('#emptyHint').style.display = rows.length ? 'none' : '';
  let metal = 0, other = 0, sub = 0, mb = 0, kb = 0;
  rows.forEach(tr => { const c = calcLine(readRow(tr)); tr.querySelector('.line').textContent = inr(c.total, 2); metal += c.metal; other += c.making + c.wastage + c.stone; sub += c.total; mb += c.metalBase; kb += c.makingBase; });
  const disc = Math.min(Math.max(parseFloat($('#discount').value) || 0, 0), sub), f = sub ? (sub - disc) / sub : 1;
  const gm = r2(mb * f * GM / 100), gk = r2(kb * f * GK / 100), taxable = r2(sub - disc);
  const ogW = parseFloat($('#ogWt').value) || 0, ogV = ogW > 0 ? r2(ogW * ratePerGm('Gold', $('#ogPur').value)) : 0;
  const gross = taxable + gm + gk - ogV, total = Math.round(gross);
  T = {metal, other, sub, disc, taxable, gm, gk, ogV, round: r2(total - gross), total};
  $('#tMetal').textContent = inr(metal, 2); $('#tOther').textContent = inr(other, 2); $('#tSub').textContent = inr(sub, 2); $('#tTax').textContent = inr(taxable, 2);
  $('#tGm').textContent = inr(gm, 2); $('#tGk').textContent = inr(gk, 2); $('#tOg').textContent = '- ' + inr(ogV, 2);
  $('#tRound').textContent = (T.round >= 0 ? '+' : '-') + inr(Math.abs(T.round), 2).slice(2).padStart(0); $('#tTotal').textContent = inr(total, 0);
  payTotals();
}
['#discount', '#ogWt', '#ogPur'].forEach(s => $(s).addEventListener('input', recalc));

/* ---- payments (split) ---- */
function addPay(mode = 'Cash', amt = '') {
  const d = document.createElement('div'); d.className = 'input-group input-group-sm mb-1';
  d.innerHTML = `<select class="form-select pm" style="max-width:112px">${['Cash', 'UPI/QR', 'Card', 'Bank Transfer'].map(m => `<option ${m === mode ? 'selected' : ''}>${m}</option>`).join('')}</select>
    <input type="number" min="0" step="0.01" class="form-control pa text-end" placeholder="Amount" value="${amt}"><button class="btn btn-outline-danger" type="button"><i class="bi bi-x"></i></button>`;
  d.querySelector('button').onclick = () => { d.remove(); payTotals(); };
  d.addEventListener('input', payTotals);
  $('#payRows').appendChild(d);
}
function payTotals() {
  const paid = $$('#payRows .pa').reduce((s, i) => s + (parseFloat(i.value) || 0), 0);
  $('#tPaid').textContent = inr(paid, 2); const bal = T.total - paid;
  $('#tBal').textContent = inr(Math.max(bal, 0), 2); $('#tBal').className = bal > 0.5 ? 'text-danger' : 'text-success';
  if (bal < -0.5) $('#tBal').textContent = 'Over-paid by ' + inr(-bal, 2);
}
$('#addPay').onclick = () => addPay('UPI/QR');
$('#payFull').onclick = () => { $('#payRows').innerHTML = ''; addPay('Cash', T.total); payTotals(); };
addPay();

/* ---- stock search / barcode scan: type or scan a tag, press Enter to add the first match ---- */
let st;
const inp = $('#itemSearch'), box = $('#itemResults');
async function search() {
  const d = await api('/api/item-lookup?q=' + encodeURIComponent(inp.value.trim()));
  box.innerHTML = d.rows.length ? d.rows.map(r => `<a href="#" data-id="${r.id}"><i class="bi bi-gem text-warning"></i><div class="flex-grow-1"><div class="fw-semibold">${esc(r.name)}</div><small class="text-muted">${esc(r.tag_no)} · ${esc(r.purity || '')} · ${wt3(r.net_wt)} g · stock ${r.stock_qty}</small></div></a>`).join('') : '<div class="p-3 small text-muted">No in-stock match</div>';
  box.style.display = 'block'; box._rows = d.rows;
}
inp.addEventListener('input', () => { clearTimeout(st); st = setTimeout(() => search().catch(fail), 200); });
inp.addEventListener('focus', () => search().catch(() => {}));
inp.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); const r = box._rows?.[0]; if (r) pick(r); } });
box.addEventListener('click', e => { const a = e.target.closest('a'); if (!a) return; e.preventDefault(); pick(box._rows.find(r => r.id == a.dataset.id)); });
document.addEventListener('click', e => { if (!e.target.closest('#itemSearch,#itemResults')) box.style.display = 'none'; });
function pick(r) {
  // same piece cannot be added twice
  if ($$('#rows tr').some(tr => tr.dataset.itemId == r.id && r.stock_qty <= $$('#rows tr').filter(x => x.dataset.itemId == r.id).length)) { toast('No more stock of ' + r.name, 'warning'); return; }
  addRow(r); inp.value = ''; box.style.display = 'none'; inp.focus();
}

/* ---- quick add customer ---- */
$('#custForm').addEventListener('submit', async e => {
  e.preventDefault();
  try {
    const d = await api('/api/crud/customers', {method: 'POST', body: {name: $('#cName').value, phone: $('#cPhone').value, city: $('#cCity').value}});
    const o = new Option($('#cName').value + ($('#cPhone').value ? ' · ' + $('#cPhone').value : ''), d.id, true, true); $('#customer').add(o);
    bootstrap.Modal.getInstance($('#custModal')).hide(); e.target.reset(); toast('Customer added');
  } catch (x) { fail(x); }
});

/* ---- save ---- */
$('#saveInv').addEventListener('click', async () => {
  const items = $$('#rows tr').map(readRow);
  if (!items.length) return toast('Add at least one item', 'warning');
  const payments = $$('#payRows > div').map(d => ({mode: d.querySelector('.pm').value, amount: parseFloat(d.querySelector('.pa').value) || 0})).filter(p => p.amount > 0);
  const btn = $('#saveInv'); btn.disabled = true;
  try {
    const d = await api('/api/invoices', {method: 'POST', body: {customer_id: +$('#customer').value, branch_id: +$('#branch').value, date: $('#invDate').value, items,
      discount: parseFloat($('#discount').value) || 0, old_gold_wt: parseFloat($('#ogWt').value) || 0, old_gold_purity: $('#ogPur').value, payments, notes: $('#notes').value}});
    toast('Invoice ' + d.invoice_no + ' saved'); location.href = '/invoice/' + d.id;
  } catch (x) { fail(x); btn.disabled = false; }
});
