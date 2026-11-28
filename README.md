# JBSM - Jewellery Billing Software Management
*Develop by Venkatesh.k* · Flask + SQLite (DB Browser) · Bootstrap 5 · Chart.js · Inter/Poppins · Bootstrap Icons

A complete billing system for a jewellery shop: live-rate login page, PIN / keypad / thumb sign-in, GST invoices
(A4 + thermal PDF, WhatsApp share), purchases, inventory with barcode tags, ledgers, GST reports, multi-branch,
role-based access, Excel/PDF exports and one-click backup. **Every dashboard number is computed live from the database.**

---------------------------------------------------------------------------
## 1. Run it (5 minutes)

Requirements: **Python 3.10+** (https://python.org - tick "Add Python to PATH" on Windows).

```bash
# 1. open a terminal in this folder (the one containing app.py)
python -m venv venv                 # create an isolated environment
venv\Scripts\activate               # Windows      (Mac/Linux:  source venv/bin/activate)
pip install -r requirements.txt     # Flask, openpyxl, reportlab
python app.py                       # starts the server
```
Open **http://127.0.0.1:5000** - the first start creates `database.db` and fills it with demo data
(1 year of sales, purchases, customers, stock...). All JS/CSS/fonts are bundled in `static/vendor`, so it works **offline**.

To let other PCs on the shop network use it: `set JBSM_HOST=0.0.0.0` (Windows) / `export JBSM_HOST=0.0.0.0`, then open
`http://<this-pc-ip>:5000` from the other machines. For real shop use, run it behind a production server, e.g. `pip install waitress` then
`waitress-serve --port=5000 app:app`.

### Demo logins
| User ID | Password | PIN | Role |
|---|---|---|---|
| admin | admin123 | 1234 | Admin (everything) |
| manager | manager123 | 2468 | Manager |
| sales | sales123 | 1357 | Salesperson (billing, customers, view stock) |
| sales2 | sales123 | 9753 | Salesperson (Jayanagar) |
| accountant | acc123 | 8642 | Accountant (accounts, GST, reports, view sales) |

**Change these passwords/PINs before real use** (profile menu → "PIN, password & fingerprint", or Employees page).
Set a private secret key: `set JBSM_SECRET=some-long-random-text`.

---------------------------------------------------------------------------
## 2. Login page

* **Top ticker** - scrolling live Gold 24K / 22K / Silver / Platinum rates with ▲▼ % change, read from the `metal_rates` table.
* **Password** tab - User ID + password, **Remind me** (remembers the User ID in the browser and keeps you signed in for 30 days).
* **PIN** tab - on-screen numeric keypad, 4-6 digit PIN (stored hashed) - no more typing long passwords 50 times a day.
* **Thumb** tab - USB fingerprint scanner sign-in (see §5).
* **Create** tab - sign-up (stored in the `users` table). Verification is either:
  * **Admin Password** - an admin types their password; the account is active immediately, or
  * **Date of Birth** - the account is created *pending*; an Admin activates it on the Employees page.
  (The very first account on an empty database becomes the Admin.)
* Full-page muted diamond/gold background with sparkles + a looping background video, and a centred glass login card.
  **Replace `static/video/craftsmanship.mp4`** with your own diamond-cutting / goldsmith footage (any short MP4, ≤ 10 MB, muted loop);
  the bundled file is only a soft abstract gold shimmer. Replace `static/img/bg.svg` the same way for the still background.
* Next time: login is matched against the database (hashed passwords/PINs) and opens the main dashboard.
* Safety: 5 wrong attempts lock that ID for 5 minutes, CSRF protection, hashed secrets, role checks on every page and API call.

---------------------------------------------------------------------------
## 3. What is where

```
app.py                 create_app(), blueprint registration, per-request transaction
config.py              settings (env-var overridable)
requirements.txt
database.db            SQLite file - open it in "DB Browser for SQLite"
models/schema.py       all 16 tables, foreign keys, indexes
models/db.py           small query helpers
models/seed.py         demo data generator (runs once on an empty DB)
routes/auth.py         login / PIN / fingerprint / sign-up / public rate ticker API
routes/dashboard.py    /api/dashboard/*  JSON for every KPI and chart
routes/billing.py      invoices, purchases, receipts, ledgers, cash/bank books, branch summary
routes/crud.py         generic JSON CRUD: customers, suppliers, items, branches, expenses, employees
routes/reports.py      sales/profit/stock/collection/outstanding + GSTR-1, GSTR-3B, HSN (+ Excel/PDF)
routes/admin.py        settings, live rates, backup/restore, profile, search, notifications
routes/pages.py        HTML pages and the sidebar menu
utils/billing.py       the invoice maths (one place)  |  utils/invoice_pdf.py  A4 + thermal PDFs
utils/exporters.py     Excel / PDF export  |  utils/format.py  Indian ₹ formatting, amount in words
utils/auth.py          roles, CSRF, lock-out, fingerprint matching hook
templates/ static/     Jinja pages, css, js, bundled Bootstrap/Chart.js/icons/fonts
backups/               database backups
```

### Database tables
users, roles, branches, customers, suppliers, categories, items, stock_movements, sales, sale_items, purchases,
purchase_items, payments, metal_rates, expenses, settings (foreign keys ON, indexes on dates/parties/items).

### How billing is calculated (utils/billing.py)
`metal = net wt × rate` · `making = metal × % (or net wt × ₹/gm)` · `wastage = net wt × wastage% × rate` · `+ stone charge`
→ discount reduces taxable value → **GST 3 %** on metal + wastage + stone, **5 %** on making → minus old-gold exchange
(weight × purity × live rate) → rounded to the rupee (round-off shown). Payments can be split Cash/UPI/Card/Bank; the
unpaid part becomes the customer's outstanding (walk-in customers must pay in full). The server recalculates every
bill itself - it never trusts browser totals. Stock reduces automatically and writes `stock_movements`.
GST rates, shop name, GSTIN, invoice prefix and default A4/thermal format are editable in **Settings**.

---------------------------------------------------------------------------
## 4. Daily use

1. **Settings → Live metal rates**: type today's Gold 24K/22K, Silver (per kg), Platinum each morning. History is kept, the ticker,
   sidebar card and new bills pick it up immediately.
2. **Sales → New Invoice**: search/scan a tag, rates fill in, adjust making/discount/old gold, add split payments, Save → print A4,
   print thermal (80 mm PDF) or **Share on WhatsApp**.
3. **Customers**: click a name for the ledger, record receipts against outstanding. **Suppliers**: same for payables.
4. **Backup** page: one-click backup (consistent copy even while staff are billing) + restore from a file. Do it daily.

Role access: Admin everything · Manager all business modules · Salesperson dashboard/sales/customers + view-only stock ·
Accountant accounts/GST/reports/purchase/suppliers + view-only sales. Settings, Backup and Employees are Admin-only.

---------------------------------------------------------------------------
## 5. Fingerprint (Morpho / Mantra / other USB scanners)

A web page cannot talk to USB directly. The industry-standard route is the scanner vendor's **RD Service** (Mantra MFS100 / Morpho
MSO etc.), which runs on each staff PC at `http://127.0.0.1:11100`. Install the vendor's driver + RD Service, plug in the scanner,
and the **Thumb** button captures through it (`static/js/app.js → captureFingerprint`).

**Important - be aware:** real scanners give a slightly different template on every scan, so exact comparison cannot work in production.
`utils/auth.py → identify_by_fingerprint()` is the single place to plug in your vendor's matching SDK (compare the probe template against
stored templates with a score threshold). Until you do that:
* with `JBSM_FP_DEMO=1` (default) a typed "thumb code" stands in for a scan so you can demo the full flow (enrol in the profile menu, then sign in);
* set `JBSM_FP_DEMO=0` for production so the demo code can't be used as a back door.
I could not test against physical Morpho/Mantra hardware here - that part needs your device and SDK.

---------------------------------------------------------------------------
## 6. Notes & limits
* Live rates: rates are what you type in Settings (not pulled from the internet). The demo values are sample numbers, not today's market.
* GST reports (GSTR-1, GSTR-3B, HSN) are working summaries for your accountant to check - not a filing-ready return. Intra-state CGST/SGST split only.
* Profit uses an estimated cost model (labelled so in the report) unless you enter real purchase costs per item.
* Sample HSN is 7113 (articles of jewellery). Check HSN/GST treatment of old-gold exchange with your CA.
* Tailwind: the detailed spec asks for Bootstrap 5, so the whole app uses Bootstrap (mixing both frameworks clashes).
* Forgot admin password? Delete `database.db` for a fresh demo DB (loses data) or edit the `users` row in DB Browser.

---------------------------------------------------------------------------
## 7. Deploying to Vercel (demo only)
Vercel's project folder is **read-only** and functions are **stateless**: on Vercel the app (detected via the `VERCEL` env var) copies the bundled
`database.db` into `/tmp` on cold start. Data saved there is lost on restart - use Vercel only to show the project.

1. The repo root must contain `api/index.py`, `vercel.json`, `app.py`, `requirements.txt`, `database.db`, `templates/`, `static/` (not nested in a sub-folder;
   otherwise set *Settings → General → Root Directory* to that folder). Make sure `database.db` is NOT in `.gitignore`.
2. Settings → Environment Variables: `JBSM_SECRET` = long random text, `JBSM_FP_DEMO` = `0`.
3. Push to `main` (Deployments → Redeploy, untick "Use existing Build Cache").
4. Test `https://<your-app>.vercel.app/healthz` → must show `{"ok":true,...}`, then open `/login`.
5. If you get a 500: open **Logs** (look for `JBSM STARTUP FAILED`), or set `JBSM_SHOW_ERRORS=1`, redeploy and reload to see the error on the page.
