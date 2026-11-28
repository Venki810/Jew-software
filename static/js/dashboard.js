/* Dashboard: every widget fetches live JSON from /api/dashboard/* */
const charts = {};
const D = path => api('/api/dashboard/' + path + (path.includes('?') ? '&' : '?') + 'date=' + encodeURIComponent(selectedDate() || ''));
const COLORS = {Gold: '#E0A800', Diamond: '#1E6CF0', Silver: '#94A3B8', Platinum: '#7C3AED'};

function themeChartDefaults() {
  const dark = document.documentElement.dataset.bsTheme === 'dark';
  Chart.defaults.color = dark ? '#aab3c5' : '#6b7280';
  Chart.defaults.borderColor = dark ? 'rgba(255,255,255,.08)' : 'rgba(0,0,0,.06)';
  Chart.defaults.font.family = 'Inter, system-ui, sans-serif';
}
function draw(id, cfg) { charts[id]?.destroy(); charts[id] = new Chart(document.getElementById(id), cfg); }
const compact = v => v >= 1e7 ? '₹' + (v / 1e7).toFixed(1) + 'Cr' : v >= 1e5 ? '₹' + (v / 1e5).toFixed(1) + 'L' : v >= 1e3 ? '₹' + (v / 1e3).toFixed(0) + 'K' : '₹' + v;

function spark(vals) {
  const w = 100, h = 34, mx = Math.max(...vals), mn = Math.min(...vals), rng = (mx - mn) || 1;
  const pts = vals.map((v, i) => `${(i / (vals.length - 1) * w).toFixed(1)},${(h - 3 - (v - mn) / rng * (h - 8)).toFixed(1)}`).join(' ');
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none"><polyline points="${pts}" fill="none" stroke="rgba(255,255,255,.95)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
}

const KPI_STYLE = {today_sales: ['g-purple', 'currency-rupee'], month_sales: ['g-green', 'calendar2-check'], today_profit: ['g-orange', 'graph-up-arrow'],
  stock_value: ['g-blue', 'box-seam'], customers: ['g-pink', 'people'], outstanding: ['g-teal', 'wallet2']};

async function loadKpis() {
  const d = await D('kpis');
  $('#asOf').textContent = 'Figures as of ' + new Date(d.date + 'T00:00').toLocaleDateString('en-IN', {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'});
  $('#kpiRow').innerHTML = d.cards.map(c => {
    const [g, ic] = KPI_STYLE[c.key], up = c.change >= 0;
    return `<div class="col-6 col-md-4 col-xl-2"><div class="kpi ${g}"><div class="d-flex justify-content-between align-items-start"><div class="kpi-icon"><i class="bi bi-${ic}"></i></div></div>
      <div class="kpi-label mt-2">${c.label}</div><div class="kpi-value">${c.fmt === 'num' ? num(c.value) : inr(c.value)}</div>
      <span class="kpi-chg"><i class="bi bi-arrow-${up ? 'up' : 'down'}-short"></i>${Math.abs(c.change)}% ${c.sub}</span>${spark(c.spark)}</div></div>`;
  }).join('');
}

async function loadOverview() {
  const d = await D('sales-overview?range=' + $('#ovRange').value);
  draw('chOverview', {type: 'line', data: {labels: d.labels, datasets: [
    {label: 'Sales', data: d.sales, borderColor: '#1E6CF0', backgroundColor: 'rgba(30,108,240,.16)', fill: true, tension: .35, pointRadius: 2},
    {label: 'Profit', data: d.profit, borderColor: '#1db954', backgroundColor: 'rgba(29,185,84,.14)', fill: true, tension: .35, pointRadius: 2}]},
    options: {maintainAspectRatio: false, interaction: {mode: 'index', intersect: false}, plugins: {legend: {position: 'top', align: 'end', labels: {usePointStyle: true, boxWidth: 8}},
      tooltip: {callbacks: {label: c => ` ${c.dataset.label}: ${inr(c.parsed.y)}`}}}, scales: {y: {beginAtZero: true, ticks: {callback: compact}}, x: {grid: {display: false}}}}});
}

async function loadCategory() {
  const d = await D('category-sales');
  $('#catPeriod').textContent = d.period;
  draw('chCategory', {type: 'doughnut', data: {labels: d.items.map(i => i.name), datasets: [{data: d.items.map(i => i.amount), backgroundColor: d.items.map(i => COLORS[i.name]), borderWidth: 2, borderColor: 'transparent'}]},
    options: {maintainAspectRatio: false, cutout: '68%', plugins: {legend: {display: false}, tooltip: {callbacks: {label: c => ` ${c.label}: ${inr(c.parsed)}`}}}}});
  $('#catLegend').innerHTML = d.items.map(i => `<div class="legend-row"><span><span class="dot" style="background:${COLORS[i.name]}"></span>${i.name}</span><span><b>${inr(i.amount)}</b> <small class="text-muted">(${i.pct}%)</small></span></div>`).join('');
}

async function loadCollection() {
  const d = await D('collection');
  $('#colPeriod').textContent = d.period;
  const ic = {'Cash': ['cash-stack', '#e7f8ee', '#1db954'], 'UPI/QR': ['qr-code', '#f0e9ff', '#7b4dff'], 'Card': ['credit-card-2-front', '#e5efff', '#1E6CF0'], 'Bank Transfer': ['bank', '#fff1e0', '#ff8a00']};
  $('#collection').innerHTML = d.modes.map(m => `<div class="pay-row"><div class="pay-ic" style="background:${ic[m.mode][1]};color:${ic[m.mode][2]}"><i class="bi bi-${ic[m.mode][0]}"></i></div>
    <div class="flex-grow-1"><div class="fw-semibold">${m.mode}</div><small class="text-muted">${m.pct}%</small></div><div class="fw-semibold num">${inr(m.amount)}</div></div>`).join('') +
    `<div class="d-flex justify-content-between pt-3 fs-6 fw-bold"><span>Total Collection</span><span>${inr(d.total)}</span></div>`;
}

async function loadTop() {
  const d = await D('top-items');
  $('#topPeriod').textContent = d.period;
  $('#topItems').innerHTML = d.items.length ? d.items.map(i => `<tr><td>${esc(i.name)}</td><td class="num">${wt3(i.net_wt)}</td><td class="num fw-semibold">${inr(i.amount)}</td></tr>`).join('') : '<tr><td colspan=3 class="text-muted text-center">No sales in this period</td></tr>';
}

async function loadStock() {
  const d = await D('stock-summary');
  const row = (ic, bg, fg, label, val) => `<div class="pay-row"><div class="pay-ic" style="background:${bg};color:${fg}"><i class="bi bi-${ic}"></i></div><div class="flex-grow-1">${label}</div><div class="fw-semibold num">${val}</div></div>`;
  $('#stockSummary').innerHTML = row('box-seam', '#e5efff', '#1E6CF0', 'Total Items', num(d.total_items)) + row('speedometer2', '#f0e9ff', '#7b4dff', 'Total Net Weight (gm)', wt3(d.total_net_wt)) +
    row('coin', '#fff6d6', '#c99a1e', 'Gold Stock Value', inr(d.gold)) + row('circle-half', '#eef1f5', '#64748b', 'Silver Stock Value', inr(d.silver)) + row('gem', '#e0f2fe', '#0284c7', 'Diamond Stock Value', inr(d.diamond)) +
    `<a href="/reports/stock" class="small fw-semibold text-decoration-none d-inline-block mt-2">View Stock Report <i class="bi bi-arrow-right"></i></a>`;
}

async function loadLow() {
  const d = await D('low-stock');
  $('#lowCount').textContent = d.count;
  $('#lowItems').innerHTML = d.items.length ? d.items.map(i => `<tr><td>${esc(i.name)}</td><td>${esc(i.purity || '')}</td><td class="num">${wt3(i.net_wt)}</td>
    <td><span class="badge ${i.status === 'Critical' ? 'text-bg-warning' : 'text-bg-danger'}">${i.status}</span></td></tr>`).join('') : '<tr><td colspan=4 class="text-center text-muted">All stock levels are healthy</td></tr>';
}

async function loadProfit() {
  const y = $('#pfYear').value;
  const d = await D('profit-trend' + (y ? '?year=' + y : ''));
  if (!$('#pfYear').options.length) $('#pfYear').innerHTML = d.years.map(v => `<option>${v}</option>`).join('');
  $('#pfYear').value = d.year;
  draw('chProfit', {type: 'bar', data: {labels: d.labels, datasets: [{label: 'Profit', data: d.values, backgroundColor: '#1db954', borderRadius: 6, maxBarThickness: 26}]},
    options: {maintainAspectRatio: false, plugins: {legend: {display: false}, tooltip: {callbacks: {label: c => ' ' + inr(c.parsed.y)}}}, scales: {y: {beginAtZero: true, ticks: {callback: compact}}, x: {grid: {display: false}}}}});
}

async function loadRecent() {
  const d = await D('recent');
  const st = {sale: ['receipt', '#e7f8ee', '#1db954', 'Sale'], purchase: ['cart-plus', '#fff1e0', '#ff8a00', 'Purchase'], receipt: ['cash-coin', '#e5efff', '#1E6CF0', 'Receipt']};
  const fmt = ts => { const dt = new Date(ts.replace(' ', 'T')), td = new Date(); return dt.toDateString() === td.toDateString() ? dt.toLocaleTimeString('en-IN', {hour: '2-digit', minute: '2-digit'}) : dt.toLocaleDateString('en-IN', {day: '2-digit', month: 'short'}); };
  $('#recent').innerHTML = d.items.map(r => `<a class="recent-row" href="${r.url}"><div class="pay-ic" style="background:${st[r.type][1]};color:${st[r.type][2]}"><i class="bi bi-${st[r.type][0]}"></i></div>
    <div class="flex-grow-1 min-w-0"><div class="fw-semibold">${esc(r.ref)}</div><small class="text-muted text-truncate d-block">${esc(r.party)}</small></div>
    <div class="text-end"><div class="fw-semibold">${inr(r.amount)}</div><small class="text-muted">${fmt(r.ts)}</small></div></a>`).join('');
}

async function loadBranch() {
  const d = await D('branch-sales');
  $('#brPeriod').textContent = d.period;
  const pal = ['#1E6CF0', '#7b4dff', '#1db954', '#ff8a00', '#f0488c', '#0d9488'];
  draw('chBranch', {type: 'bar', data: {labels: d.items.map(i => i.name.replace(' Branch', '')), datasets: [{data: d.items.map(i => i.amt), backgroundColor: d.items.map((_, i) => pal[i % pal.length]), borderRadius: 6}]},
    options: {indexAxis: 'y', maintainAspectRatio: false, plugins: {legend: {display: false}, tooltip: {callbacks: {label: c => ' ' + inr(c.parsed.x)}}}, scales: {x: {beginAtZero: true, ticks: {callback: compact}}, y: {grid: {display: false}}}}});
}

const safe = fn => fn().catch(fail);
function loadAll() { themeChartDefaults(); [loadKpis, loadOverview, loadCategory, loadCollection, loadTop, loadStock, loadLow, loadProfit, loadRecent, loadBranch].forEach(safe); }
document.addEventListener('DOMContentLoaded', () => {
  $('#ovRange').addEventListener('change', () => safe(loadOverview));
  $('#pfYear').addEventListener('change', () => safe(loadProfit));
  window.addEventListener('datechange', loadAll);
  window.addEventListener('themechange', loadAll);
  loadAll();
  setInterval(loadAll, 120000);            // refresh live numbers every 2 minutes
});
