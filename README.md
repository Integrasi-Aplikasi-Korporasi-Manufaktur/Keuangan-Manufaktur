# Keuangan Manufaktur

Modul Keuangan untuk tugas Integrasi Aplikasi Korporasi: invoice, AP/AR, pembayaran, anggaran, jurnal, dan laporan. Repo ini sumber kebenaran nilai uang; modul SCM, CRM, dan HRM memanggilnya lewat REST `/v1`. Kontrak antar-divisi ada di `../proposal-divisi/API-CONTRACT.md`; aturan kerja agent ada di `AGENTS.md`.

## Project ini apa

- **Scope**: piutang, utang, uang muka customer, credit note, vendor debit note, pembayaran maker–checker, reservasi anggaran, payroll accrual, period close, jurnal, laba rugi, neraca, dan *aging*.
- **Runtime**: PostgreSQL 18 + FastAPI (SQLAlchemy 2.0, Alembic) + Vue 3, dijalankan lewat Docker Compose. Dashboard disajikan API pada origin yang sama.
- **Status**: runtime tunggal FastAPI + PostgreSQL 18 + Vue 3. Endpoint invoice, kredit, DP, credit note, payment maker–checker, budget, PO/GR, vendor bill, HPP, debit note, payroll, period close, dan laporan sudah berjalan.
- **Keputusan arsitektur**: [`docs/adr/0006`](docs/adr/0006-stack-postgres-fastapi-vue.md) dan [`docs/adr/0007`](docs/adr/0007-kepemilikan-data-dan-persistensi.md).

---

## Prasyarat

| Kebutuhan | Versi | Untuk apa |
|---|---|---|
| Docker Desktop (Windows/macOS) dengan integrasi WSL2, atau Docker Engine + Compose v2 (Linux) | Compose v2 | Menjalankan PostgreSQL dan API |
| Port `8000` bebas | — | API dan dashboard |
| Node.js | 22+ | Frontend, test browser, dan seluruh perintah npm |
| `uv` | 0.13+ | Backend host (`npm run dev:backend`); opsional bila semua lewat Docker |
| `make` | — | Pintasan perintah (opsional) |

Cek prasyarat:

```bash
docker compose version
docker info >/dev/null && echo "docker siap"
node --version   # wajib untuk jalur npm
uv --version     # wajib untuk npm run dev:backend
```

Perkiraan ruang disk: ±1,5 GB untuk image PostgreSQL, Python, dan Node.

---

## Setup awal

Salin contoh konfigurasi. `.env.example` di-commit; `.env` berisi nilai lokal dan diabaikan git.

```bash
cp .env.example .env
```

**Jalur Docker penuh** — tanpa Python/Node di host:

```bash
docker compose up -d --build
docker compose --profile dev ps
curl -fsS http://127.0.0.1:8000/healthz
```

**Jalur npm** — backend Python di host, database tetap di Docker:

```bash
npm install        # root + web (postinstall)
uv sync
npm run db:up      # PostgreSQL lewat compose.host.yaml, loopback :5433
npm run dev:all    # backend :8000 + frontend :5173
```

| Variabel | Default | Fungsi |
|---|---|---|
| `POSTGRES_USER` | `keuangan` | User database dan pemilik database test |
| `POSTGRES_PASSWORD` | `keuangan` | Password database; gunakan karakter URL-safe (huruf, angka, `-`, `_`) |
| `POSTGRES_DB` | `keuangan` | Nama database utama; database test otomatis `<nilai>_test` |
| `POSTGRES_PORT` | `5433` | Port PostgreSQL di `127.0.0.1` untuk backend host |
| `DATABASE_URL` | `postgresql+psycopg://keuangan:keuangan@127.0.0.1:5433/keuangan` | Koneksi backend host; samakan bila kredensial atau port diubah |
| `CRM_BASE_URL` | `http://127.0.0.1:9000` | Base URL callback `PaymentStatus` ke CRM, tanpa `/` di akhir |
| `SCM_BASE_URL` | `http://127.0.0.1:9001` | Base URL callback status vendor bill dan vendor debit note ke SCM |
| `HRM_BASE_URL` | `http://127.0.0.1:9002` | Base URL callback `PaymentStatus` payroll ke HRM |
| `HRM_CLIENT_ID` / `HRM_CLIENT_SECRET` | `kel2_keuangan` / `secret-kel2-keuangan` | Kredensial OAuth demo untuk callback ke HRM |
| `CRM_API_KEY` / `SCM_API_KEY` | `secret-crm-demo` / `secret-scm-demo` | Kunci callback ke CRM/SCM; ganti dengan key asli dari mitra |
| `CALLBACK_ALLOW_UNAUTHENTICATED` | `1` | `1` hanya untuk demo; produksi `0` agar callback tanpa key gagal dan masuk retry |

Tanpa `.env`, Compose memakai default yang sama; `npm run dev:backend` membutuhkan `.env` karena membaca `DATABASE_URL` dari sana.

Ringkasnya:

| Kebutuhan | Jalur |
|---|---|
| Demo cepat, tanpa toolchain host | Docker penuh (`docker compose up -d --build`) |
| Debug backend dengan IDE/breakpoint | npm (`npm run db:up` + `npm run dev:all`) |
| Operasi container harian | make atau `docker compose` langsung |

Build pertama hanya terjadi di jalur Docker dan mengunduh image (beberapa menit); jalur npm langsung memakai Vite. Buka **http://127.0.0.1:8000/** (Docker) atau **http://127.0.0.1:5173/** (npm), lalu masuk dengan kredensial demo:

| Klien | Secret | Scope |
|---|---|---|
| `fin-demo` | `demo` | semua, termasuk `internal:write` |
| `crm-kel7` | `demo` | `ar:write` |
| `scm-kel8` | `demo` | `ap:write` |
| `hrm-kel12` | `demo` | `payroll:write` |
| `fin-checker` | `demo` | `internal:write`; checker pembayaran, tidak boleh sama dengan maker |

Semua klien punya `dashboard:read`. Token disimpan di `sessionStorage` browser.

Hentikan tanpa menghapus data:

```bash
docker compose --profile dev down
```

Hapus container **dan volume database** (data hilang):

```bash
docker compose --profile dev down -v
```

---

## Demo LAN

`compose.yaml` hanya mempublish port API `8000`; PostgreSQL tetap di jaringan Compose dan tidak dapat dijangkau dari perangkat lain. Backend host memakai overlay `compose.host.yaml` yang membuka database hanya di `127.0.0.1`.

Runbook lengkap ada di [`docs/deploy-lan.md`](docs/deploy-lan.md): alamat LAN, firewall Windows, port forward WSL2, callback ke perangkat divisi lain, dan risiko *client isolation* Wi-Fi kampus.

```bash
make up
curl -fsS http://127.0.0.1:8000/healthz
# dari perangkat kedua:
curl -fsS http://<ip-lan-server>:8000/healthz
```

Tunnel internet tidak termasuk demo ini; keputusan #21 terpisah.

---

## Perintah Docker langsung (tanpa make)

Perintah mentah untuk menjalankan dan mengelola stack. Untuk backend di host memakai npm, lihat bagian npm di bawah.

**Harian**

```bash
docker compose up -d --build                    # build bila kode berubah
docker compose --profile dev ps                 # status container
docker compose --profile dev logs -f            # ikuti log
docker compose --profile dev down               # hentikan, data tetap
docker compose --profile dev down -v            # reset database
curl -fsS http://127.0.0.1:8000/healthz
```

**Dev backend (reload tanpa rebuild)**

```bash
docker compose --profile dev up -d --build api-dev
```

`api-dev` adalah service dengan profile `dev`: me-mount `src/`, `migrations/`, `tests/`, dan `alembic.ini`, lalu menjalankan uvicorn dengan `--reload`. Profile hanya aktif saat diminta, jadi `docker compose up` biasa tetap mode produksi.

Backend punya dua jalur setara. `make dev` menjalankan uvicorn di dalam container dengan `src/` di-mount dan `--reload`, tanpa perlu Python di host. `npm run dev:backend` menjalankan uvicorn di host memakai `.env`; PostgreSQL tersedia di `127.0.0.1:${POSTGRES_PORT}` (loopback saja, tidak terbuka ke LAN). Efek reload keduanya sama.

Kedua mode memakai port 8000, jadi hanya satu yang boleh hidup. `make up` menyalakan `db` + `api` untuk demo LAN; `make dev` menggantikan `api` dengan `api-dev`. Untuk jalur host, hentikan container `api`/`api-dev` dengan `docker compose stop api api-dev` sebelum menjalankan backend. Uvicorn host dihentikan dengan `Ctrl+C` bila ingin kembali ke Docker; Makefile tidak menghentikan proses host.

**Dev frontend (Vite)**

```bash
cd web
npm ci
npm run dev        # http://127.0.0.1:5173, proxy /v1 dan /oauth ke :8000
```

**Test**

```bash
docker compose --profile dev run --rm -T api-dev uv run pytest -q

cd web
npx playwright install chromium   # sekali
npx playwright test               # API harus hidup
```

**Migrasi database**

```bash
docker compose --profile dev run --rm -T api-dev uv run alembic upgrade head
docker compose --profile dev run --rm -T api-dev uv run alembic current
docker compose --profile dev run --rm -T api-dev uv run alembic revision -m "tambah tabel x"
```

**Token demo**

```bash
TOKEN=$(curl -sS -X POST http://127.0.0.1:8000/oauth/token \
  -H 'Content-Type: application/json' \
  -d '{"client_id":"fin-demo","client_secret":"demo"}' \
  | sed -E 's/.*"access_token":"([^"]+)".*/\1/')
```

---

## Perintah dengan npm (backend host)

Root `package.json` menjalankan frontend dan backend sebagai proses terpisah. Jalur ini butuh `.env` dan `uv`; `npm install` juga memasang dependency `web/` lewat `postinstall`.

Gunakan jalur ini bila ingin debugger/IDE menempel ke proses Python di host. Bila tidak ingin Python di host, pakai `make dev` (Docker + mount `src/`).

```bash
npm install            # sekali: dependency root + web
uv sync                # sekali, untuk backend host

# terminal 1
npm run db:up          # atau: make db-up — DB saja di 127.0.0.1:5433
npm run dev:backend    # FastAPI host :8000 dengan reload

# terminal 2
npm run dev            # Vite :5173, proxy ke :8000
```

Atau sekali jalan:

```bash
npm run dev:all        # jalankan setelah DB aktif
```

| Perintah | Fungsi |
|---|---|
| `npm run db:up` | Nyalakan PostgreSQL di Docker |
| `npm run dev` | Frontend Vite `:5173` |
| `npm run dev:backend` | Backend host `:8000`, `uvicorn --reload` |
| `npm run dev:all` | Backend + frontend dengan label log |
| `npm run build` | Build `web/dist` |
| `npm run test:e2e` | Playwright (API harus hidup) |

`dev:backend` hanya menjalankan uvicorn dari virtualenv `uv` memakai `.env`; ia tidak menyentuh Docker. Pastikan container `api`/`api-dev` sudah dihentikan dan DB aktif lewat `npm run db:up` atau `make db-up`, karena `DATABASE_URL` di `.env` menunjuk `127.0.0.1:${POSTGRES_PORT}`. Uvicorn host harus dihentikan dengan `Ctrl+C` bila ingin pindah ke `make dev` atau `make up`.

`make dev` tetap setara, tetapi backend-nya berjalan di Docker dengan mount `src/`. Pilih salah satu; jangan keduanya.

---

## Perintah dengan Makefile

Semua perintah di atas punya pintasan:

```bash
make up          # build + jalankan
make dev         # backend reload (mount src/)
make db-up       # PostgreSQL saja lewat overlay host :5433
make down
make reset       # hapus volume database
make ps
make logs
make health
make test
make migrate
make token
make web-install
make web-dev     # Vite :5173
make web-build
make e2e-install
make e2e
make demo        # contoh HTTP ke API yang berjalan
```

**Alur pengembangan dua terminal**

```bash
# terminal 1
make dev

# terminal 2
make web-install   # sekali saja
make web-dev
```

Buka **http://127.0.0.1:5173**. Vite mem-proxy `/v1` dan `/oauth` ke `:8000`, jadi login dan dashboard memakai API yang sama. `make down` menghentikan backend dan database; Vite dihentikan dengan `Ctrl+C` di terminal 2.

Image Docker menyalin kode saat build, jadi `make up` tidak otomatis melihat perubahan file. Saat memakai `make dev` dan `make web-dev`, perubahan kode langsung terlihat:

| Yang diubah | Perlu build ulang? |
|---|---|
| `src/`, `migrations/`, `tests/`, `alembic.ini` | Tidak saat `make dev`; uvicorn reload |
| `web/src/`, `web/index.html` | Tidak; Vite HMR |
| `pyproject.toml`, `uv.lock` | Ya: `make dev`, atau `uv sync` lalu restart `npm run dev:backend` |
| `.env` | Restart proses backend (`make dev` atau `npm run dev:backend`) |
| `web/package.json`, `web/package-lock.json` | Ya: `make up` |
| `Dockerfile`, `compose.yaml` | Ya: `make up` |

Dashboard di `:8000` menyajikan `web/dist` dari image, bukan sumber Vite. Saat mengembangkan frontend pakai `:5173`; untuk memeriksa hasil produksi jalankan `make up` lalu buka `:8000`.

---

## Daftar perintah Makefile

| Target | Fungsi | Perintah yang dijalankan |
|---|---|---|
| `make up` | Build + jalankan | `docker compose up -d --build` |
| `make dev` | Backend reload | `docker compose --profile dev up -d --build api-dev` |
| `make db-up` | PostgreSQL saja | `docker compose -f compose.yaml -f compose.host.yaml up -d db` |
| `make down` | Hentikan | `docker compose --profile dev down` |
| `make reset` | Hapus volume database | `docker compose --profile dev down -v` |
| `make ps` | Status container | `docker compose --profile dev ps` |
| `make logs` | Log API | `docker compose --profile dev logs -f` |
| `make health` | Health check | `curl -fsS http://127.0.0.1:8000/healthz` |
| `make token` | Token `fin-demo` | `curl .../oauth/token` lalu ambil `access_token` dengan `sed` |
| `make test` | pytest | `docker compose --profile dev run --rm -T api-dev uv run pytest -q` |
| `make migrate` | Alembic upgrade | `docker compose --profile dev run --rm -T api-dev uv run alembic upgrade head` |
| `make web-install` | Pasang dependency web | `cd web && npm ci` |
| `make web-dev` | Vite dev server | `cd web && npm run dev` |
| `make web-build` | Build `web/dist` | `cd web && npm run build` |
| `make e2e-install` | Pasang Chromium | `cd web && npx playwright install chromium` |
| `make e2e` | Test browser | `cd web && npx playwright test` |
| `make demo` | Demo HTTP ke API berjalan | `uv run python examples/api_demo.py` |

`make help` mencetak daftar target.

---

## Dokumentasi

### API endpoint

Semua endpoint bisnis menerima `Authorization: Bearer <token>` atau `X-API-Key`. Token ditukar lewat `POST /oauth/token` dengan client demo; scope per divisi: `ar:write` (CRM), `ap:write` (SCM), `payroll:write` (HRM), `internal:write` (Keuangan), `dashboard:read` (dashboard). Kontrak kanonik lintas divisi ada di `../proposal-divisi/API-CONTRACT.md`.

API key masuk disimpan sebagai hash di tabel `api_keys` dan dibuat sekali dengan:

```bash
docker compose run --rm -T api python scripts/manage_api_key.py create \
  --name keuangan \
  --scopes dashboard:read,ar:write,ap:write,payroll:write,internal:write
```

Plaintext key hanya dicetak sekali. `list` dan `revoke` tersedia di skrip yang sama.

#### Dipanggil CRM

| Method | Path | Scope | Idempotency-Key | Fungsi |
|---|---|---|---|---|
| POST | `/v1/credit-checks` | `ar:write` | — (stateless) | Cek exposure terhadap limit kredit |
| POST | `/v1/discounts/calculate` | `ar:write` | — (stateless) | Hitung diskon quotation per item |
| POST | `/v1/customer-advances` | `ar:write` | `customer-advance:{sales_order_id}` | Catat DP customer |
| POST | `/v1/invoices` | `ar:write` | `invoice:{sales_order_id}` | Terbitkan invoice saat SO `SHIPPED` |
| POST | `/v1/credit-notes` | `ar:write` | `credit-note:{complaint_id}` | Potong piutang dari komplain kualitas |
| GET | `/v1/reports/aging?as_of=YYYY-MM-DD` | `ar:write` | — | Aging piutang per customer |

#### Dipanggil HRM

| Method | Path | Scope | Idempotency-Key | Fungsi |
|---|---|---|---|---|
| POST | `/v1/budget-reservations` | `payroll:write` | `budget-reservation:{manpower_request_id}` | Reservasi komitmen gaji |
| POST | `/v1/payroll-accruals` | `payroll:write` | `payroll-accrual:{payroll_run_id}:{period}` | Posting beban gaji |
| GET | `/v1/payroll-accruals/{run_id}` | `payroll:write` | — | Status accrual dan `payment_status` |
| GET | `/v1/budgets/{cost_center}/remaining?period=YYYY-MM` | `payroll:write` atau `ap:write` | — | Sisa anggaran per cost center |
| GET | `/v1/reports/budget?period=YYYY-MM` | `payroll:write` atau `ap:write` | — | Laporan anggaran |

#### Dipanggil SCM

| Method | Path | Scope | Idempotency-Key | Fungsi |
|---|---|---|---|---|
| POST | `/v1/material-budget-reservations` | `ap:write` | `material-budget:{po_code}` | Reservasi anggaran bahan |
| POST | `/v1/purchase-orders` | `ap:write` | `purchase-order:{po_code}` | PO sebagai dasar three-way match |
| POST | `/v1/goods-receipts` | `ap:write` | `goods-receipt:{gr_code}` | Penerimaan barang |
| POST | `/v1/vendor-bills` | `ap:write` | `vendor-bill:{supplier_invoice_no}` | Tagihan supplier |
| POST | `/v1/material-consumptions` | `ap:write` | `material-consumption:{consumption_id}` | Utang dan HPP konsinyasi |
| POST | `/v1/production-costs` | `ap:write` | `production-cost:{order_code}` | Biaya produksi per order |
| POST | `/v1/vendor-debit-notes` | `ap:write` | `vendor-debit-note:{complaint_id}` | Klaim balik ke supplier |
| GET | `/v1/budgets/{cost_center}/remaining?period=YYYY-MM` | `ap:write` | — | Sisa anggaran untuk blokir pengiriman |
| GET | `/v1/reports/budget?period=YYYY-MM` | `ap:write` | — | Laporan anggaran |

#### Internal Keuangan dan operasional

| Method | Path | Scope | Fungsi |
|---|---|---|---|
| GET | `/healthz` | terbuka | Health check |
| POST | `/oauth/token` | terbuka | Tukar client ID/secret demo jadi token |
| GET | `/v1/dashboard?period=&as_of=&limit=` | `dashboard:read` | Read model dashboard |
| POST | `/v1/payments` | `internal:write` | Buat pembayaran (maker) |
| POST | `/v1/payments/{payment_id}/approve` | `internal:write` | Setujui pembayaran (checker) |
| POST | `/v1/periods/{period}/close` | `internal:write` | Tutup buku |
| POST | `/v1/periods/{period}/reopen` | `internal:write` | Buka buku dengan `approval_ref` |
| GET | `/v1/reports/profit-loss?period=YYYY-MM` | `internal:write` | Laba rugi |
| GET | `/v1/reports/balance-sheet?as_of=YYYY-MM-DD` | `internal:write` | Neraca |
| GET | `/v1/journal-entries?period=&account=&limit=&offset=` | `internal:write` | Daftar jurnal |
| GET | `/v1/journal-entries/{entry_id}` | `internal:write` | Detail jurnal |
| GET | `/` dan aset | — | Dashboard Vue |

`POST /v1/payments` memakai `Idempotency-Key: payment:{reference_type}:{reference_id}`; approval memakai `payment-approve:{payment_id}`. Filter dashboard: `period`, `as_of`, `limit` (1–200).

#### Callback dari Keuangan ke mitra

Callback dikirim setelah approval pembayaran atau posting dokumen, dengan key asli peristiwa dan `X-Request-ID`. Gagal kirim → masuk `callback_attempts` dan di-retry tiap `CALLBACK_RETRY_SECONDS` (default 5 detik); transaksi tidak dibatalkan.

| Tujuan | Method dan path | Auth | Idempotency-Key | Payload |
|---|---|---|---|---|
| CRM | POST `/api/v1/external/invoices/{invoice_no}/payment-callback` | `X-API-Key: $CRM_API_KEY` | `invoice:{sales_order_id}` | `invoice_no`, `sales_order_id`, `status` (`UNPAID`/`PARTIAL`/`PAID`), `paid_minor`, `outstanding_minor`, `currency` |
| HRM | POST `/api/v1/external/payroll/{run_id}/payment-callback` | Bearer OAuth client `kel2_keuangan` | `payroll-accrual:{run_id}:{period}` | `payment_status` (`UNPAID`/`PAID`), `finance_ref`, `amount_minor`, `currency`, `note` |
| SCM | POST `/api/v1/external/vendor-bills/{bill_no}/status` | `Authorization: Bearer $SCM_API_KEY` | `vendor-bill:{supplier_invoice_no}` | `bill_no`, `status` (`UNPAID`/`PAID`), `payable_minor`, `currency` |
| SCM | POST `/api/v1/external/vendor-debit-notes/{debit_note_no}` | `Authorization: Bearer $SCM_API_KEY` | `vendor-debit-note:{complaint_id}` | `lot_no`, `supplier_code`, `amount_minor`, `currency` |

`{run_id}`, `payroll_run_id`, dan `batch_code` adalah nilai batch payroll yang sama. Keuangan belum memanggil `PATCH /sales-orders/{id}/status`; status pelunasan invoice hanya dikirim lewat payment-callback CRM. Dengan `CALLBACK_ALLOW_UNAUTHENTICATED=0`, callback tanpa kredensial tidak dikirim dan tetap `PENDING` dengan `last_error`.

#### Status boundary

| Objek | Status internal Keuangan | Nilai yang dikirim ke mitra |
|---|---|---|
| Invoice | `ISSUED` → `PARTIALLY_PAID` → `PAID` | `UNPAID` → `PARTIAL` → `PAID` |
| Vendor bill | `MATCHED` → `UNPAID` → `PAID` | `UNPAID` → `PAID` |
| Payroll | `POSTED` → `PAID` | `UNPAID` → `PAID` |

`PARTIALLY_PAID` bukan nilai callback; gunakan `PARTIAL`. `OVERDUE` dihitung saat dibaca dari `due_date`, tidak disimpan.

#### Aturan bersama

- Error selalu `{"error": {"code", "message", "request_id"}}`: `400` payload, `401`/`403` auth, `404` tidak ada, `409` konflik/idempotensi, `422` aturan bisnis.
- `Idempotency-Key` wajib pada semua mutasi di tabel; key sama + payload sama → response lama, payload beda → `409`.
- `X-Request-ID` dibuat bila tidak dikirim dan diteruskan ke response serta callback.
- Uang selalu integer satuan minor (`amount_minor`) dengan `currency` `IDR`.
- Diskon quotation dihitung stateless: kuantitas `>=500` = 10%, `>=100` = 5%, selain itu 0%. CRM yang menerapkan ke `line_total`.

Contoh:

```bash
TOKEN=$(make -s token)   # atau blok curl pada bagian Perintah normal
curl -sS "http://127.0.0.1:8000/v1/dashboard?period=2026-01&limit=20" \
  -H "Authorization: Bearer $TOKEN"
```

Posting invoice. Key idempotensi kanonik: `invoice:{sales_order_id}`. Satu sales order hanya boleh punya satu invoice; kirim ulang key dan payload yang sama mengembalikan response tersimpan.

```bash
curl -sS -X POST http://127.0.0.1:8000/v1/invoices \
  -H "Authorization: Bearer $TOKEN" \
  -H "Idempotency-Key: invoice:SO-1001" \
  -H "Content-Type: application/json" \
  -d '{
    "sales_order_id": "SO-1001",
    "customer_id": "CUST-01",
    "invoice_date": "2026-11-29",
    "term_days": 30,
    "items": [
      {"description": "Bracket", "quantity": 2, "unit_price_minor": 5000000}
    ]
  }'
```

Response `201`: `invoice_no`, `status` (`ISSUED`/`PARTIALLY_PAID`/`PAID`), `due_date`, `subtotal_minor`, `tax_minor` (11%), `total_minor`, `advance_applied_minor`, `receivable_minor`, `journal_entry_id`, dan `items`. Jika ada `CustomerAdvance` untuk sales order yang sama, DP dipotong otomatis dari total bruto dan jurnal menjadi `Dr Piutang (neto) / Dr CustomerAdvance / Cr Pendapatan / Cr PPN Keluar`; callback CRM `PARTIAL`/`PAID` ikut diantrekan. Header `Idempotency-Key` hilang → `400 IDEMPOTENCY_KEY_REQUIRED`; key sama payload beda → `409 IDEMPOTENCY_CONFLICT`; sales order sudah punya invoice → `409 INVOICE_EXISTS`.

Cek kredit memakai piutang belum lunas dan `CustomerAdvance` yang belum terpakai:

```bash
curl -sS -X POST http://127.0.0.1:8000/v1/credit-checks \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{
    "sales_order_id": "SO-1002", "customer_id": "CUST-01",
    "credit_limit_minor": 50000000, "order_amount_minor": 20000000
  }'
```

Respons `200` berisi `decision` `APPROVED`/`REJECTED`, `reason`, `exposure_minor`, `remaining_limit_minor`, `unpaid_invoices_minor`, dan `advance_available_minor`. `exposure = max(0, piutang belum lunas + nilai SO − advance tersedia)`.

Uang muka customer dicatat sebagai liabilitas dengan jurnal `Dr Kas / Cr CustomerAdvance`:

```bash
curl -sS -X POST http://127.0.0.1:8000/v1/customer-advances \
  -H "Authorization: Bearer $TOKEN" \
  -H "Idempotency-Key: customer-advance:SO-1002" \
  -H "Content-Type: application/json" \
  -d '{"sales_order_id":"SO-1002","customer_id":"CUST-01","received_on":"2026-11-29","amount_minor":5000000}'
```

Respons `201`: `advance_id`, `status` (`OPEN`/`APPLIED`), `remaining_minor`, `journal_entry_id`; jika invoice untuk sales order itu sudah ada dan belum lunas, respons juga memuat `advance_applied_minor`, `applied_invoice_no`, dan `application_journal_entry_id`. Sales order yang sama dengan key baru → `409 ADVANCE_EXISTS`.

Credit note memotong piutang karena komplain kualitas. Key kanonik `credit-note:{complaint_id}`:

```bash
curl -sS -X POST http://127.0.0.1:8000/v1/credit-notes \
  -H "Authorization: Bearer $TOKEN" \
  -H "Idempotency-Key: credit-note:CMP-1" \
  -H "Content-Type: application/json" \
  -d '{"complaint_id":"CMP-1","invoice_no":"INV-SO-1001","issued_on":"2026-11-25","amount_minor":2250000}'
```

Respons `201`: `tax_minor` 11%, `total_minor`, `receivable_minor`, `journal_entry_id`. Jurnal `Dr Retur Penjualan / Dr PPN Keluar / Cr Piutang`. Total melebihi sisa piutang → `422 CREDIT_NOTE_EXCEEDS_RECEIVABLE`; invoice tidak ada → `404 INVOICE_NOT_FOUND`.

Aging dihitung dari `due_date`, bukan tanggal invoice:

```bash
curl -sS "http://127.0.0.1:8000/v1/reports/aging?as_of=2027-04-01" \
  -H "Authorization: Bearer $TOKEN"
```

Respons berisi `buckets_minor` (`0-30`, `31-60`, `61-90`, `>90`), `customers[].buckets_minor`, dan `customers[].overdue_minor`. `OVERDUE` dihitung saat dibaca dari `due_date < as_of`, tidak disimpan sebagai status.

Pembayaran dibuat maker lalu disetujui checker berbeda. Status awal `PENDING`:

```bash
curl -sS -X POST http://127.0.0.1:8000/v1/payments \
  -H "Authorization: Bearer $TOKEN_MAKER" \
  -H "Idempotency-Key: payment:INVOICE:INV-SO-1001" \
  -H "Content-Type: application/json" \
  -d '{"reference_type":"INVOICE","reference_id":"INV-SO-1001","paid_on":"2026-12-01","amount_minor":11100000}'
```

```bash
curl -sS -X POST http://127.0.0.1:8000/v1/payments/1/approve \
  -H "Authorization: Bearer $TOKEN_CHECKER" \
  -H "Idempotency-Key: payment-approve:1"
```

Approval memposting jurnal `Dr Kas / Cr Piutang`, mengubah status invoice menjadi `PARTIALLY_PAID`/`PAID`, dan mengirim callback ke `$CRM_BASE_URL/api/v1/external/invoices/{invoice_no}/payment-callback` dengan header `Idempotency-Key: invoice:{sales_order_id}`. Maker yang sama → `422 SELF_APPROVAL`. Callback gagal disimpan di `callback_attempts` dan di-retry tiap `CALLBACK_RETRY_SECONDS` (default 5 detik) di proses API dengan key yang sama. Callback ke HRM memakai Bearer OAuth `kel2_keuangan`; callback ke CRM memakai `X-API-Key`, callback ke SCM memakai Bearer dari environment. Dengan `CALLBACK_ALLOW_UNAUTHENTICATED=0`, callback tanpa key tidak dikirim; status tetap `PENDING` dengan `last_error` sampai key diisi.

Tutup buku setelah tanggal 5 bulan berikutnya; periode tertutup menolak mutasi uang dengan `422 PERIOD_CLOSED`:

```bash
curl -sS -X POST http://127.0.0.1:8000/v1/periods/2026-10/close \
  -H "Authorization: Bearer $TOKEN"
```

Buka kembali butuh referensi persetujuan tertulis:

```bash
curl -sS -X POST http://127.0.0.1:8000/v1/periods/2026-10/reopen \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"approval_ref":"APR-2026-10"}'
```

Laporan dihitung dari jurnal, bukan tabel tersimpan:

```bash
curl -sS "http://127.0.0.1:8000/v1/reports/profit-loss?period=2026-11" -H "Authorization: Bearer $TOKEN"
curl -sS "http://127.0.0.1:8000/v1/reports/balance-sheet?as_of=2026-12-31" -H "Authorization: Bearer $TOKEN"
```

`profit-loss` mengembalikan `revenue_minor`, `retur_minor`, `hpp_minor`, `salary_expense_minor`, `repair_expense_minor`, `profit_minor`. `balance-sheet` mengembalikan `assets`, `liabilities`, `equity_minor`, `total_assets_minor`, `total_liabilities_equity_minor`, `balanced`.

Anggaran disimpan per `(cost_center, period)`. `POST /v1/budget-reservations` menahan komitmen gaji; `POST /v1/material-budget-reservations` menahan anggaran bahan. Keduanya idempoten dan menolak kekurangan dengan `422 BUDGET_INSUFFICIENT` tanpa reservasi sebagian. `GET /v1/budgets/{cost_center}/remaining?period=YYYY-MM` memakai anggaran periode itu; tanpa `period` menjumlahkan semua periode. Periode tanpa anggaran → `404 BUDGET_NOT_FOUND`. `GET /v1/reports/budget?period=YYYY-MM` memfilter laporan; tanpa `period` mengagregasi semua periode.

Alur SCM: `POST /v1/purchase-orders` membentuk `MaterialBudgetReservation`; `POST /v1/goods-receipts` mencatat penerimaan; `POST /v1/vendor-bills` melakukan *three-way match* eksak, membentuk utang, melepas reservasi bahan, dan mengirim status ke SCM. `POST /v1/material-consumptions` mengakui utang dan HPP konsinyasi; `POST /v1/production-costs` mencatat biaya per order. `POST /v1/vendor-debit-notes` membuat klaim balik dari CreditNote yang sudah ada dan mengirimkannya ke SCM.

Payroll: `POST /v1/payroll-accruals` menerima payload ringkas (`payroll_run_id`, `total_minor`, baris `cost_center`/`amount_minor`) maupun payload HRM (`run_id`/`batch_code`, `total_net_minor`, baris karyawan dengan `net_salary_minor`, `gross_salary_minor`, `tax_pph21_minor`, `bpjs_deduction_minor`). Baris diagregasi per cost center; jurnal `Dr Beban Gaji` sebesar gross, `Cr Utang Gaji` sebesar net, `Cr Utang PPh 21`, dan `Cr Utang BPJS`. `GET /v1/payroll-accruals/{run_id}` mengembalikan `payment_status`, `finance_ref`, dan sisa PPh/BPJS. Pembayaran net memakai `reference_type` `PAYROLL`; remitansi memakai `PAYROLL_PPH21` atau `PAYROLL_BPJS`, keduanya lewat maker-checker `POST /v1/payments` lalu approve. `reference_type` `VENDOR_BILL` mengirim status pelunasan ke SCM.

### Database dan migrasi

- `db` memakai `postgres:18-alpine`; data di volume `pgdata`. `compose.yaml` tidak mempublish port database. Hanya overlay `compose.host.yaml` (dipakai `npm run db:up`) yang membuka `127.0.0.1:${POSTGRES_PORT:-5433}` untuk backend host.
- `api` menjalankan `alembic upgrade head` sebelum uvicorn start.
- Database test `<POSTGRES_DB>_test` (default `keuangan_test`) dibuat sekali oleh `deploy/initdb/01-test-db.sh` saat volume pertama diinisialisasi; pytest selalu memakai database ini, bukan database utama.
- Skema dikelola Alembic di `migrations/versions/`. Jangan menulis DDL manual; revisi yang sudah dipakai tidak diedit, buat revisi baru.
- `0009_demo_seed` mengisi data demo 2026-11 (invoice, DP, credit note, pembayaran, vendor bill, payroll, reservasi anggaran, audit) agar dashboard tidak kosong. `0010_budget_periods` menambahkan periode anggaran; `0011_invoice_advances` menambahkan `advance_applied_minor`; `0012_payroll_deductions` menambahkan gross/PPh/BPJS dan tipe pembayaran remitansi; `0013_api_keys` menambahkan API key masuk. `alembic downgrade 0008` menghapus data seed tersebut.
- pytest dijalankan lewat Compose (`make test`) dan memakai database `<POSTGRES_DB>_test`; `tests/conftest.py` memaksa `DATABASE_URL` ke `TEST_DATABASE_URL` agar suite tidak menulis ke database utama.
- `tests/test_openapi_contract.py` mengunci daftar path, method, dan status di OpenAPI. Route baru atau kontrak yang berubah harus memperbarui test itu, `API-CONTRACT.md`, dan route FastAPI pada commit yang sama.

### Struktur proyek

```text
src/
├── app/
│   ├── __init__.py
│   └── main.py             # komposisi FastAPI, /healthz, /oauth/token, SPA
├── features/
│   ├── dashboard/          # api.py, postgres.py (read model)
│   ├── budget/             # api.py, repository.py (reservasi anggaran)
│   ├── ledger/             # api.py, repository.py (period close, laporan)
│   ├── order_to_cash/      # api.py, repository.py, callbacks.py, service.py
│   └── vendor_payroll/     # api.py, repository.py, scm_state.py, service.py
└── shared/
    ├── auth.py             # token opaque, scrypt, scope
    ├── db.py               # engine PostgreSQL
    ├── errors.py           # envelope error + X-Request-ID
    ├── idempotency.py      # response tersimpan + konflik payload
    ├── journal.py          # aturan jurnal dan laporan murni
    └── periods.py          # guard periode tertutup
migrations/versions/        # revisi Alembic (satu-satunya jalur skema)
tests/                      # seam HTTP, paritas OpenAPI, auth, dashboard
web/                        # Vue 3 + Vite + TypeScript + Playwright
examples/api_demo.py        # demo HTTP ke API berjalan
scripts/manage_api_key.py   # buat/daftar/cabut API key masuk
deploy/initdb/              # pembuatan database test
compose.yaml                # PostgreSQL 18 + API; profil dev: api-dev
compose.host.yaml           # overlay loopback database untuk backend host
package.json                # script npm: dev, dev:backend, dev:all, db:up
.env.example                # contoh konfigurasi (di-commit)
Dockerfile
Makefile
docs/adr/                   # keputusan arsitektur
docs/deploy-lan.md          # runbook demo LAN
```

Aturan penamaan, kontrak, dan alur kerja: `AGENTS.md`.

### Troubleshooting

| Gejala | Sebab dan solusi |
|---|---|
| `dependency failed to start: container ... db ... exited (1)` | Volume lama dari image PostgreSQL lain. `make reset` (atau `docker compose --profile dev down -v`) lalu nyalakan lagi. |
| `bind: address already in use` saat start | Port 8000 dipakai proses lain, `uvicorn` host, atau mode `api`/`api-dev` lain. `make up`/`make dev` menghentikan mode Docker lain otomatis; hentikan `npm run dev:backend` dengan `Ctrl+C`, atau `docker compose stop api`/`stop api-dev`. |
| Test gagal `connection refused` ke `db:5432` | pytest dijalankan di host; host tidak bisa me-resolve `db`. Jalankan lewat Compose (`make test`) atau arahkan `TEST_DATABASE_URL` ke `127.0.0.1` dengan `POSTGRES_PORT` yang benar. |
| Database gagal start setelah mengubah `POSTGRES_*` | Variabel init hanya dipakai saat volume pertama dibuat. Jalankan `make reset` (data hilang). Password juga harus URL-safe karena masuk ke URL koneksi. |
| `npm ci` gagal | Node di bawah 22. Cek `node --version`; build produksi tetap jalan di Docker tanpa Node host. |
| Playwright tidak menemukan browser | `make e2e-install`. Bila library sistem kurang, `npx playwright install-deps chromium` butuh admin. |
| `uv: command not found` saat `npm run dev:backend` | Pasang `uv`, lalu `uv sync`. Atau pakai `make dev` yang berjalan di Docker. |
| `. ./.env: No such file` | `npm run dev:backend` membaca `.env`. Jalankan `cp .env.example .env`. |
| `Port 5173 is already in use` | Vite memakai `strictPort`. Hentikan proses `npm run dev` sebelumnya atau `pkill -f vite`. |
| Backend host menjawab `503 DATABASE_UNAVAILABLE` | Database belum hidup atau `.env` salah. Jalankan `npm run db:up`; pastikan `DATABASE_URL` memakai `127.0.0.1:${POSTGRES_PORT}`. |
| Dashboard di `:8000` menampilkan build lama | `:8000` menyajikan `web/dist` dari image. Pakai `:5173` saat dev, atau `make up` untuk build ulang. |
| API tidak melihat perubahan `src/` | `make up` menyalin kode saat build. Untuk iterasi pakai `make dev`. |
