# SAM ERP — نظام زيوت سما المتكامل

Integrated ERP for **SAMA Oil**: one oil-blending factory, 5 branches in KSA and salesmen selling from van warehouses.
Arabic first (RTL) with English, mobile friendly, search on every page.

**Stack:** Django 5 + Django REST Framework + PostgreSQL (backend) · Next.js 16 static export (frontend) · Caddy (HTTPS) · Windows Server 2022.

## Modules

| Area | What is in it |
|---|---|
| Factory & production | BOM / formulas with blend and pack stages, production orders: release → issue base oils from tanks + additives → blend QC → fill & pack → final QC → finished lot in FG store. Automatic batch numbers, actual cost (materials + packaging + conversion), variance vs standard, full lot traceability (finished lot → batch → tank draws → supplier lots). |
| Quality | Incoming, blend and final inspections (viscosity, flash point, pour point, TBN, density, water). Received lots stay in **quarantine** and cannot be issued until approved. |
| Purchasing | Requisitions → approval → purchase orders → goods receipt (per tank / store, supplier lot, expiry) → supplier payments. AP aging and statements. |
| Inventory | Items (base oils, additives, packaging per size, consumables, finished SKUs), warehouses of every kind (raw, additives, packaging, tanks with capacity and allowed material, blending kettles, FG, branch, van), lots, stock ledger, transfers factory → branch → van and van returns, stock counts with automatic adjustment entries. No negative stock, tank capacity enforced, FIFO by lot. |
| Sales & CRM | Customers (cash / credit, credit limit, segment, salesman), special prices, invoices with min-price control and credit-limit check, returns, receipts, salesman cash custody and handover to branch, targets and commissions. **Van sales screen** for phones. ZATCA phase-1 QR, UUID and hash chain on every invoice, printable A4 tax invoice. |
| Accounting | Chart of accounts, automatic journal entries from every document, manual entries, expenses with VAT, trial balance, income statement, balance sheet, branch profitability, VAT return, AR/AP aging, partner statements. |
| HR & payroll | Departments, employees (Saudi allowances, GOSI), attendance, leave approvals, monthly payroll generation and posting. |
| Assets & fleet | Fixed assets with monthly depreciation run, vehicles linked to van warehouses and drivers, fuel/maintenance log, maintenance orders. |
| Reports | Stock balance (by lot), stock ledger, tanks, van stock, low stock, lot trace, production cost, QC summary, sales by branch/salesman/product/customer/family/day with profit, salesman performance, financial statements, VAT. All exportable to Excel. |
| Platform | Roles & permissions per module (view/add/change/delete/approve), branch and salesman data scoping, audit log, global search, Excel/CSV import with templates and Excel/CSV export on every list, JSON backup/restore from the UI and daily `pg_dump` on the server. |

## Demo users (password `Sama@2026`)

| User | Role |
|---|---|
| admin | System admin (everything) |
| gm | General manager (view + approve everything) |
| factory | Factory manager |
| production | Production supervisor |
| qc | QC lab |
| purchasing | Purchasing officer |
| store | Factory storekeeper |
| salesmanager | Central sales manager (all branches) |
| sup_ruh, sup_jed, sup_dmm, sup_qas, sup_abh | Branch supervisors |
| rep_ruh1, rep_ruh2, rep_jed1, rep_jed2, rep_dmm1, rep_qas1, rep_abh1 | Salesmen with vans |
| accountant | Accountant |
| hr | HR officer |

Demo data includes 6 base oils in 6 tanks, 11 additives, all packaging sizes from the production reference, 16 finished SKUs (gasoline, diesel, hydraulic), approved BOMs, 16 completed production batches plus orders at each stage, transfers to all branches (one still in transit), van loads, ~200 invoices over 30 days, receipts, cash handovers, a return, expenses, payroll and depreciation.

## Run locally

```bash
cd backend
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo          # add --reset to wipe and reload
python manage.py runserver 8000

cd ../frontend
npm ci
NEXT_PUBLIC_API=http://localhost:8000/api npm run dev   # http://localhost:3000
```

Without `SAM_DB_NAME` the backend uses SQLite; set the `SAM_DB_*` variables (or `backend/.env`) for PostgreSQL.
Tests: `python manage.py test erp`.

## Deploy on Windows Server 2022

1. RDP to the server, open PowerShell **as Administrator**.
2. `winget install Git.Git` then `git clone -b claude/project-thread-yibdiq https://github.com/xxSami1995/SAM- C:\SAM`
3. Point the DNS A record of `game.samalube-oil.com` to the server IP and make sure ports 80/443 are open.
4. Run:
   ```powershell
   Set-ExecutionPolicy -Scope Process Bypass -Force
   C:\SAM\deploy\windows\install.ps1 -DbPassword "ChooseAStrongPassword"
   ```
   This installs Python, PostgreSQL 16, Node.js, Caddy and NSSM, creates the database, loads demo data (skip with `-NoDemo`),
   builds the frontend, registers the `SAM-API` (waitress, port 8010) and `SAM-Caddy` services, opens the firewall and schedules a daily backup at 02:00 into `C:\SAM\backups`.
   If the server already runs Caddy for other sites, add `-SharedCaddyfile "C:\path\to\Caddyfile"` so SAM is appended to it instead of installing a second Caddy.
5. Open `https://game.samalube-oil.com`. Change the demo passwords from *Settings → Users*.

Update later with `C:\SAM\deploy\windows\update.ps1 -Branch <branch>` (it backs up first).

## How the main flows connect

```
Supplier → PR → PO → GRN (lot in QUARANTINE, tank/store) → Incoming QC → APPROVED stock
  → Production order (approved BOM) → issue tanks + additives → Blend QC → Fill & pack → Final QC
  → Finished lot in factory FG store → Transfer to branch → Van load → Van invoice (cash/credit, ZATCA QR)
  → Receipt / cash handover → Journal entries posted automatically at every step
```
