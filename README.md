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
| `CRM_BASE_URL` | `http://127.0.0.1:8001` | Base URL callback `PaymentStatus` ke CRM, tanpa `/` di akhir |
| `SCM_BASE_URL` | `http://127.0.0.1:9001` | Base URL callback status vendor bill dan vendor debit note ke SCM |
| `HRM_BASE_URL` | `http://127.0.0.1:5000` | Base URL callback `PaymentStatus` payroll ke HRM |
| `HRM_CLIENT_ID` / `HRM_CLIENT_SECRET` | `kel2_keuangan` / `secret-kel2-keuangan` | Kredensial OAuth demo untuk callback ke HRM |
| `CRM_API_KEY` / `SCM_API_KEY` | `finance-dev-key` / `secret-scm-demo` | Kunci callback ke CRM/SCM; `CRM_API_KEY` harus sama dengan `CRM_KEY_FOR_FINANCE` di CRM |
| `CALLBACK_ALLOW_UNAUTHENTICATED` | `0` | Hanya `1` yang mengizinkan callback tanpa key; nilai demo eksplisit di `.env.example` |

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
| `fin-manager` | `demo` | `internal:write`; checker kedua pembayaran besar, tidak boleh sama dengan maker dan checker pertama |

Semua klien punya `dashboard:read`. Token disimpan di `sessionStorage` browser.

### Pembayaran besar (>Rp100.000.000): dua checker

Ini berbeda dari gerbang approval D18. Gerbang D18 terjadi sebelum request diproses: divisi peminta mengajukan request, lalu 1 approver Keuangan menyetujui atau menolak. Aturan dua checker ini terjadi sesudahnya, saat pencatatan pembayaran: pembayaran di atas Rp100.000.000 hanya menjadi `PAID` setelah disetujui dua checker yang berbeda, dan keduanya berbeda dari maker.

Contoh kasus nyata, invoice Rp850.000.000:

1. Customer mentransfer penuh Rp850.000.000 ke rekening perusahaan. Uang sudah masuk, tetapi invoice belum lunas di sistem.
2. Staf `fin-demo` mencatat pembayaran itu lewat menu **Pembayaran** sebagai maker. Status pembayaran menjadi `PENDING`. Menu tersebut mengambil referensi dan sisa nominal dari `GET /v1/payment-obligations`; riwayatnya dibaca dari `GET /v1/payments`. Satu referensi hanya boleh memiliki satu payment `PENDING` aktif.
3. `fin-checker` menyetujui pembayaran itu. Tampilan menunjukkan 1/2, dan `first_checker` terisi `fin-checker`.
4. Status tetap `PENDING`. Belum ada jurnal yang dibuat, dan CRM belum menerima callback apa pun.
5. `fin-manager` menyetujui pembayaran yang sama. Tampilan menunjukkan 2/2, status berubah menjadi `PAID`.
6. Sistem membuat jurnal Dr Kas / Cr Piutang sebesar Rp850.000.000, lalu mengirim callback `PAID` dan PATCH `COMPLETED` ke CRM.

Akun ketiga perlu ada karena maker tidak boleh menjadi checker, dan checker pertama tidak boleh menjadi checker kedua. Dua akun demo `fin-demo` dan `fin-checker` habis dipakai untuk maker dan checker pertama, jadi persetujuan kedua tidak punya akun yang sah.

`fin-checker` dan `fin-manager` sama-sama login dari dropdown pilihan akun dengan secret demo `demo`. Keduanya bisa login dari device lain melalui URL yang sama, misalnya alamat LAN atau ngrok. Untuk berganti akun, klik **Keluar** terlebih dahulu, lalu login lagi dengan akun yang dipilih dari dropdown.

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

#### Katalog endpoint dan payload

Tabel indeks berikut adalah satu-satunya daftar endpoint. Contoh request dan respons ada di bawahnya, dikelompokkan per pemanggil. Nilai contoh konsisten: periode `2026-11`, cost center `PRD-01`, customer `CUST-01`, supplier `SUP-001`. Respons panjang dipangkas dengan `…`.

| Method | Path | Pemanggil | Scope | Idempotency-Key | Fungsi |
|---|---|---|---|---|---|
| POST | `/v1/credit-checks` | CRM | `ar:write` | — (stateless) | Cek exposure terhadap limit kredit |
| POST | `/v1/discounts/calculate` | CRM | `ar:write` | — (stateless) | Hitung diskon quotation per item |
| POST | `/v1/customer-advances` | CRM | `ar:write` | `customer-advance:{sales_order_id}` | Catat DP customer |
| POST | `/v1/customer-advance-refunds` | CRM | `ar:write` | `customer-advance-refund:{sales_order_id}` | Refund DP saat SO batal (DP `OPEN` saja) |
| POST | `/v1/invoices` | CRM | `ar:write` | `invoice:{sales_order_id}` | Terbitkan invoice saat SO `SHIPPED` |
| POST | `/v1/credit-notes` | CRM | `ar:write` | `credit-note:{complaint_id}` | Potong piutang dari komplain kualitas |
| GET | `/v1/reports/aging?as_of=YYYY-MM-DD` | CRM | `ar:write` | — | Aging piutang per customer |
| POST | `/v1/budget-reservations` | HRM | `payroll:write` | `budget-reservation:{manpower_request_id}` | Reservasi komitmen gaji |
| POST | `/v1/payroll-accruals` | HRM | `payroll:write` | `payroll-accrual:{payroll_run_id}:{period}` | Posting beban gaji |
| GET | `/v1/payroll-accruals/{run_id}` | HRM | `payroll:write` | — | Status accrual dan `payment_status` |
| POST | `/v1/material-budget-reservations` | SCM | `ap:write` | `material-budget:{po_code}` | Reservasi anggaran bahan |
| POST | `/v1/purchase-orders` | SCM | `ap:write` | `purchase-order:{po_code}` | PO sebagai dasar three-way match |
| POST | `/v1/goods-receipts` | SCM | `ap:write` | `goods-receipt:{gr_code}` | Penerimaan barang |
| POST | `/v1/vendor-bills` | SCM | `ap:write` | `vendor-bill:{supplier_invoice_no}` | Tagihan supplier |
| POST | `/v1/material-consumptions` | SCM | `ap:write` | `material-consumption:{consumption_id}` | Utang dan HPP konsinyasi |
| POST | `/v1/production-costs` | SCM | `ap:write` | `production-cost:{order_code}` | Biaya produksi per order |
| POST | `/v1/vendor-debit-notes` | SCM | `ap:write` | `vendor-debit-note:{complaint_id}` | Klaim balik ke supplier |
| GET | `/v1/budgets/{cost_center}/remaining?period=YYYY-MM` | HRM, SCM | `payroll:write` atau `ap:write` | — | Sisa anggaran per cost center |
| GET | `/v1/reports/budget?period=YYYY-MM` | SCM | `ap:write` | — | Laporan anggaran |
| GET | `/healthz` | terbuka | — | — | Health check |
| POST | `/oauth/token` | terbuka | — | — | Tukar client ID/secret demo jadi token |
| GET | `/v1/dashboard?period=&as_of=&limit=` | Keuangan | `dashboard:read` | — | Read model dashboard |
| GET | `/v1/payment-obligations` | Keuangan | `internal:write` | — | Kewajiban yang masih bersisa untuk dicatat pembayarannya |
| GET | `/v1/payments` | Keuangan | `internal:write` | — | Riwayat pencatatan pembayaran |
| POST | `/v1/payments` | Keuangan | `internal:write` | `payment:{reference_type}:{reference_id}:{seq}` | Buat pembayaran (maker) |
| POST | `/v1/payments/{payment_id}/approve` | Keuangan | `internal:write` | `payment-approve:{payment_id}` | Setujui pembayaran (checker) |
| POST | `/v1/periods/{period}/close` | Keuangan | `internal:write` | — | Tutup buku |
| POST | `/v1/periods/{period}/reopen` | Keuangan | `internal:write` | — | Buka buku dengan `approval_ref` |
| GET | `/v1/reports/profit-loss?period=YYYY-MM` | Keuangan | `internal:write` | — | Laba rugi |
| GET | `/v1/reports/balance-sheet?as_of=YYYY-MM-DD` | Keuangan | `internal:write` | — | Neraca |
| GET | `/v1/journal-entries?period=&account=&limit=&offset=` | Keuangan | `internal:write` | — | Daftar jurnal |
| GET | `/v1/journal-entries/{entry_id}` | Keuangan | `internal:write` | — | Detail jurnal |
| GET | `/v1/approvals?status=&limit=` | Keuangan | `dashboard:read` | — | Antrean persetujuan manual |
| GET | `/v1/approvals/{approval_id}` | CRM, HRM, SCM, Keuangan | `dashboard:read` | — | Status satu permintaan yang dijawab `202` |
| POST | `/v1/approvals/{approval_id}/approve` | Keuangan | `internal:write` | — | Setujui: dokumen diposting, callback ke pemohon |
| POST | `/v1/approvals/{approval_id}/reject` | Keuangan | `internal:write` | — | Tolak dengan `reason`, callback ke pemohon |

##### Persetujuan manual

Jenis permintaan di `MANUAL_APPROVAL_KINDS` (`.env`; `ALL` atau daftar dipisah koma) tidak langsung diposting. Endpoint asalnya menjawab `202` dengan antrean, lalu staf Keuangan memutuskan di menu **Persetujuan**. Kosongkan variabel itu untuk kembali ke posting langsung.

| Jenis | Endpoint asal | Pemohon |
|---|---|---|
| `INVOICE` | `POST /v1/invoices` | CRM |
| `CREDIT_NOTE` | `POST /v1/credit-notes` | CRM |
| `CUSTOMER_ADVANCE_REFUND` | `POST /v1/customer-advance-refunds` | CRM |
| `VENDOR_BILL` | `POST /v1/vendor-bills` | SCM |
| `VENDOR_DEBIT_NOTE` | `POST /v1/vendor-debit-notes` | SCM |
| `PAYROLL_ACCRUAL` | `POST /v1/payroll-accruals` | HRM |
| `BUDGET_RESERVATION` | `POST /v1/budget-reservations` | HRM |

Jawaban `202`:

```json
{"approval_id":1,"kind":"INVOICE","kind_label":"Invoice penjualan","target":"CRM","status":"PENDING","requester":"crm-kel7","reference":"SO-1001","amount_minor":11100000,"currency":"IDR","submitted_at":"…","decided_by":null,"decided_at":null,"reason":null,"result":null,"status_url":"/v1/approvals/1"}
```

Kirim ulang dengan `Idempotency-Key` yang sama: selama `PENDING` jawabannya `202` yang sama; setelah `APPROVED` jawabannya dokumen final (`201`, sama dengan posting langsung); setelah `REJECTED` jawabannya `422 APPROVAL_REJECTED` berisi alasan. Payload berbeda dengan key sama tetap `409 IDEMPOTENCY_CONFLICT`. Bila posting gagal aturan bisnis saat disetujui (mis. `409 INVOICE_EXISTS`), galat itu dikembalikan ke penyetuju dan permintaan tetap `PENDING` sampai ditolak.

Keputusan dikirim ke mitra pemohon lewat antrean callback yang sama dengan callback lain: `POST {CRM|HRM|SCM}_BASE_URL/api/v1/external/approvals/{approval_id}`, `Idempotency-Key: approval:{approval_id}:{APPROVED|REJECTED}`, body `approval_id`, `kind`, `reference`, `status`, `reason`, `decided_by`, `decided_at`, `result`. Endpoint ini perlu dibuat di aplikasi CRM, HRM, dan SCM; sampai itu ada, mitra membaca status lewat `GET /v1/approvals/{approval_id}`.

##### Dipanggil CRM

###### `POST /v1/credit-checks`

Stateless, tanpa `Idempotency-Key`.

```json
{"sales_order_id":"SO-1002","customer_id":"CUST-01","credit_limit_minor":50000000,"order_amount_minor":20000000}
```

```json
{"sales_order_id":"SO-1002","customer_id":"CUST-01","credit_limit_minor":50000000,"order_amount_minor":20000000,"unpaid_invoices_minor":0,"advance_available_minor":0,"decision":"APPROVED","reason":"Exposure 20000000 dalam limit 50000000","exposure_minor":20000000,"remaining_limit_minor":30000000}
```

`exposure = max(0, piutang belum lunas + nilai SO − advance tersedia)`. Gagal: `400 PAYLOAD_INVALID`.

###### `POST /v1/discounts/calculate`

Stateless. Kuantitas `>=500` = 10%, `>=100` = 5%, selain itu 0%; CRM yang menerapkan ke `line_total`.

```json
{"customer_id":"CUST-01","customer_type":"RETAIL","items":[{"product_id":"PRD-01","quantity":500,"unit_price_minor":100000}]}
```

```json
{"items":[{"product_id":"PRD-01","discount_percent":10}]}
```

Gagal: `400 DUPLICATE_PRODUCT` bila `product_id` berulang.

###### `POST /v1/customer-advances`

```json
{"sales_order_id":"SO-DP-1","customer_id":"CUST-01","received_on":"2026-11-29","amount_minor":5000000}
```

```json
{"advance_id":1,"sales_order_id":"SO-DP-1","customer_id":"CUST-01","status":"OPEN","received_on":"2026-11-29","currency":"IDR","amount_minor":5000000,"remaining_minor":5000000,"journal_entry_id":1}
```

Bila invoice untuk sales order itu sudah ada dan belum lunas, respons juga memuat `advance_applied_minor`, `applied_invoice_no`, dan `application_journal_entry_id`. Jurnal penerimaan `Dr Kas / Cr CustomerAdvance`; pemakaian `Dr CustomerAdvance / Cr Piutang`. Gagal: `409 ADVANCE_EXISTS`, `422 ADVANCE_CUSTOMER_MISMATCH`.

###### `POST /v1/customer-advance-refunds`

```json
{"sales_order_id":"SO-DP-1","refunded_on":"2026-12-05"}
```

```json
{"advance_id":1,"sales_order_id":"SO-DP-1","status":"REFUNDED","refunded_on":"2026-12-05","currency":"IDR","amount_minor":5000000,"journal_entry_id":7}
```

Nominal diambil dari `remaining_minor` DP, bukan dari body. Jurnal `Dr CustomerAdvance / Cr Kas`. Gagal: `404 ADVANCE_NOT_FOUND`, `409 ADVANCE_ALREADY_REFUNDED`, `422 ADVANCE_ALREADY_APPLIED` (DP sudah dipakai invoice).

###### `POST /v1/invoices`

```json
{"sales_order_id":"SO-1001","customer_id":"CUST-01","invoice_date":"2026-11-29","term_days":30,"items":[{"description":"Bracket","quantity":2,"unit_price_minor":5000000}]}
```

```json
{"invoice_id":1,"invoice_no":"INV-SO-1001","sales_order_id":"SO-1001","customer_id":"CUST-01","status":"ISSUED","invoice_date":"2026-11-29","due_date":"2026-12-29","currency":"IDR","subtotal_minor":10000000,"tax_minor":1100000,"total_minor":11100000,"advance_applied_minor":0,"receivable_minor":11100000,"journal_entry_id":1,"items":[{"description":"Bracket","quantity":2,"unit_price_minor":5000000,"amount_minor":10000000}]}
```

PPN 11% dibulatkan ke bawah (`amount_minor * 11 // 100`). DP otomatis dipotong dari total bruto; status menjadi `PARTIALLY_PAID` atau `PAID`. Jurnal `Dr Piutang (neto) / Dr CustomerAdvance (jika ada) / Cr Pendapatan / Cr PPN Keluar`. Gagal: `400 IDEMPOTENCY_KEY_REQUIRED`, `409 IDEMPOTENCY_CONFLICT`, `409 INVOICE_EXISTS`, `422 ADVANCE_CUSTOMER_MISMATCH`, `422 PERIOD_CLOSED`.

###### `POST /v1/credit-notes`

```json
{"complaint_id":"CMP-1","invoice_no":"INV-SO-1001","issued_on":"2026-11-25","amount_minor":2250000}
```

```json
{"credit_note_id":1,"complaint_id":"CMP-1","invoice_no":"INV-SO-1001","issued_on":"2026-11-25","currency":"IDR","amount_minor":2250000,"tax_minor":247500,"total_minor":2497500,"receivable_minor":8602500,"journal_entry_id":1}
```

Jurnal `Dr Retur Penjualan / Dr PPN Keluar / Cr Piutang`. Gagal: `404 INVOICE_NOT_FOUND`, `409 CREDIT_NOTE_EXISTS`, `422 CREDIT_NOTE_EXCEEDS_RECEIVABLE`.

###### `GET /v1/reports/aging`

Parameter `as_of` (default hari ini). Dipecah dari `due_date`, bukan tanggal invoice.

```json
{"as_of":"2027-04-01","buckets_minor":{"0-30":0,"31-60":0,"61-90":0,">90":0},"customers":[{"customer_id":"CUST-01","buckets_minor":{"0-30":0,"31-60":0,"61-90":0,">90":0},"overdue_minor":0,"outstanding_minor":0}]}
```

##### Dipanggil HRM

###### `POST /v1/budget-reservations`

```json
{"manpower_request_id":"MR-1","cost_center":"WH-01","period":"2026-11","headcount":10,"estimated_salary_minor":1000000,"currency":"IDR"}
```

```json
{"reservation_id":1,"kind":"SALARY","status":"APPROVED","amount_minor":10000000,"remaining_minor":290000000}
```

Field HRM opsional yang diterima: `request_code`, `department_code`, `amount_minor`, `requester_system`, `position_title`, `reason`. `amount_minor` wajib sama dengan `headcount * estimated_salary_minor`. Gagal: `404 COST_CENTER_NOT_FOUND`, `409 RESERVATION_EXISTS`, `422 BUDGET_INSUFFICIENT`.

###### `POST /v1/payroll-accruals`

Payload ringkas dan payload HRM sama-sama diterima. `payroll_run_id`, `run_id`, dan `batch_code` adalah nilai yang sama; isi minimal satu, dan bila lebih dari satu nilainya harus sama. Hal yang sama berlaku untuk `total_minor`/`total_net_minor`.

```json
{"run_id":"PAY-2026-11","period":"2026-11","total_net_minor":9000000,"lines":[{"cost_center":"PRD-01","net_salary_minor":9000000,"tax_pph21_minor":500000,"bpjs_deduction_minor":250000}]}
```

```json
{"run_id":"PAY-2026-11","status":"POSTED","period":"2026-11","total_minor":9000000,"gross_minor":9750000,"pph21_minor":500000,"bpjs_minor":250000,"paid_minor":0,"payment_status":"UNPAID","finance_ref":"FIN-PAY-2026-11","journal_entry_id":1}
```

Baris diagregasi per cost center. Jurnal `Dr Beban Gaji (gross) / Cr Utang Gaji (net) / Cr Utang PPh 21 / Cr Utang BPJS`. Gagal: `400 PAYROLL_RUN_INVALID`, `400 PAYROLL_TOTAL_INVALID`, `400 PAYROLL_LINE_INVALID`, `400 PAYROLL_COMPONENT_MISMATCH`, `409 PAYROLL_EXISTS`, `422 PAYROLL_TOTAL_MISMATCH`.

`crm_commission_minor` diterima sebagai informasi baris, bukan dihitung ulang. Komisi/fee sales dihitung CRM; nilai yang dipakai jurnal adalah `net_salary_minor` (harus sudah termasuk komisi) dan `gross_salary_minor = net + PPh 21 + BPJS`.

###### `GET /v1/payroll-accruals/{run_id}`

```json
{"run_id":"PAY-2026-11","status":"POSTED","period":"2026-11","total_minor":9000000,"gross_minor":9750000,"pph21_minor":500000,"bpjs_minor":250000,"paid_minor":0,"paid_pph21_minor":0,"paid_bpjs_minor":0,"pph21_remaining_minor":500000,"bpjs_remaining_minor":250000,"payment_status":"UNPAID","finance_ref":"FIN-PAY-2026-11","journal_entry_id":1}
```

Gagal: `404 PAYROLL_NOT_FOUND`.

##### Dipanggil SCM

###### `POST /v1/material-budget-reservations`

```json
{"po_code":"PO-1001","cost_center":"PRD-01","period":"2026-11","amount_minor":100000000,"currency":"IDR"}
```

```json
{"reservation_id":1,"kind":"MATERIAL","status":"APPROVED","amount_minor":100000000,"remaining_minor":100000000}
```

Reservasi bahan satu per `po_code`. `POST /v1/purchase-orders` untuk `po_code` yang sama memakai reservasi ini bila nominalnya sama; nominal berbeda → `409 RESERVATION_AMOUNT_MISMATCH`. Gagal: `404 COST_CENTER_NOT_FOUND`, `409 RESERVATION_EXISTS` (reservasi sudah dilepas), `422 BUDGET_INSUFFICIENT`.

###### `POST /v1/purchase-orders`

```json
{"po_code":"PO-1001","supplier_code":"SUP-001","cost_center":"PRD-01","period":"2026-11","items":[{"item_code":"BRG-A","qty":1000,"unit_price_minor":100000}],"currency":"IDR"}
```

```json
{"po_code":"PO-1001","total_minor":100000000,"status":"RECEIVED","budget_reservation_id":1,"remaining_minor":100000000}
```

PO otomatis membentuk reservasi bahan. Bila reservasi eksplisit sudah ada dengan nominal sama, reservasi itu dipakai. Gagal: `404 COST_CENTER_NOT_FOUND`, `409 PO_EXISTS`, `422 BUDGET_INSUFFICIENT`, `409 RESERVATION_AMOUNT_MISMATCH`.

###### `POST /v1/goods-receipts`

```json
{"gr_code":"GR-1001","po_code":"PO-1001","items":[{"item_code":"BRG-A","qty":1000,"unit_price_minor":100000}],"ownership":"BUYER","currency":"IDR"}
```

```json
{"gr_code":"GR-1001","po_code":"PO-1001","status":"RECEIVED","ownership":"BUYER"}
```

`ownership=SUPPLIER` menandai konsinyasi; utang baru terbentuk saat konsumsi. Gagal: `404 PO_NOT_FOUND`, `409 GR_EXISTS`, `422 GOODS_RECEIPT_MISMATCH`.

###### `POST /v1/vendor-bills`

```json
{"supplier_invoice_no":"SI-1001","po_code":"PO-1001","gr_code":"GR-1001","bill_date":"2026-11-30","items":[{"item_code":"BRG-A","qty":1000,"unit_price_minor":100000}],"currency":"IDR"}
```

```json
{"bill_no":"SI-1001","po_code":"PO-1001","status":"MATCHED","subtotal_minor":100000000,"ppn_minor":11000000,"payable_minor":111000000,"budget_released_minor":100000000,"journal_entry_id":1}
```

*Three-way match* eksak kuantitas dan harga. Jurnal `Dr Persediaan / Dr PPN Masukan / Cr Utang Usaha`; reservasi bahan dilepas sekali. Gagal: `404 PO_OR_GR_NOT_FOUND`, `409 VENDOR_BILL_EXISTS`, `422 THREE_WAY_MATCH_FAILED`, `422 CONSIGNMENT_REQUIRES_CONSUMPTION`.

###### `POST /v1/material-consumptions`

```json
{"consumption_id":"MC-1001","po_code":"PO-1001","gr_code":"GR-1001","item_code":"BRG-A","qty":100,"unit_price_minor":100000,"consumption_date":"2026-12-01","currency":"IDR"}
```

```json
{"consumption_id":"MC-1001","status":"RECOGNIZED","amount_minor":10000000,"ppn_minor":1100000,"payable_minor":11100000,"hpp_minor":10000000,"journal_entry_id":1}
```

Hanya untuk GR `ownership=SUPPLIER`. Jurnal `Dr HPP / Dr PPN Masukan / Cr Utang Usaha`. Gagal: `404 PO_OR_GR_NOT_FOUND`, `409 CONSUMPTION_EXISTS`, `422 NOT_CONSIGNMENT`, `422 THREE_WAY_MATCH_FAILED`.

###### `POST /v1/production-costs`

```json
{"order_code":"PRD-1001","amount_minor":25000000,"recorded_on":"2026-12-01","currency":"IDR"}
```

```json
{"order_code":"PRD-1001","amount_minor":25000000,"status":"RECORDED"}
```

Gagal: `409 PRODUCTION_COST_EXISTS`, `422 PERIOD_CLOSED`.

###### `POST /v1/vendor-debit-notes`

```json
{"complaint_id":"CMP-1","supplier_code":"SUP-001","lot_no":"LOT-1001","issued_on":"2026-11-30"}
```

```json
{"debit_note_no":"DN-CMP-1","complaint_id":"CMP-1","status":"ISSUED","amount_minor":2497500,"currency":"IDR"}
```

Nominal diambil dari CreditNote untuk `complaint_id`. Gagal: `422 COMPLAINT_NOT_APPROVED`.

##### Dipanggil HRM dan SCM

###### `GET /v1/budgets/{cost_center}/remaining`

Parameter `period` opsional; tanpa `period` menjumlahkan semua periode.

```json
{"cost_center":"PRD-01","remaining_minor":100000000,"period":"2026-11"}
```

Gagal: `404 BUDGET_NOT_FOUND`, `404 COST_CENTER_NOT_FOUND`, `400 PERIOD_INVALID`.

###### `GET /v1/reports/budget`

Parameter `period` opsional.

```json
{"budgets":{"PRD-01":100000000,"WH-01":300000000}}
```

##### Internal Keuangan dan terbuka

###### `GET /healthz`

```json
{"status":"ok","database":"ok"}
```

Gagal: `503 DATABASE_UNAVAILABLE`.

###### `POST /oauth/token`

```json
{"client_id":"fin-demo","client_secret":"demo"}
```

```json
{"access_token":"…","token_type":"Bearer","expires_in":3600,"scope":"dashboard:read,internal:write,ar:write,ap:write,payroll:write"}
```

Gagal: `401 UNAUTHORIZED`.

###### `GET /v1/dashboard`

Parameter `period`, `as_of`, `limit` (1–200, default 50). Respons berikut dipangkas pada isi daftar.

```json
{"period":"2026-11","as_of":"2026-12-01","summary":{"cash_minor":0,"receivables_minor":0,"payables_minor":0,"pending_payments_count":0,"pending_payments_minor":0,"budget_remaining_minor":400000000,"period_status":"OPEN"},"receivables":{"as_of":"2026-12-01","buckets_minor":{"0-30":0,"31-60":0,"61-90":0,">90":0},"customers":[]},"payables":{"outstanding_minor":0,"bills":[]},"payments":{"pending":[],"pending_count":0,"pending_minor":0},"budgets":{"PRD-01":200000000,"WH-01":300000000},"payroll":{"accruals":[],"outstanding_minor":0},"journal":[],"audit":[],"profit_loss":{"period":"2026-11","revenue_minor":0,"retur_minor":0,"hpp_minor":0,"salary_expense_minor":0,"repair_expense_minor":0,"profit_minor":0},"balance_sheet":{"as_of":"2026-12-01","assets":{},"liabilities":{},"equity_minor":0,"total_assets_minor":0,"total_liabilities_equity_minor":0,"balanced":true}}
```

###### `GET /v1/payment-obligations` dan `GET /v1/payments`

Keduanya memerlukan scope `internal:write` dan mendukung `reference_type`, `status`, `q`, `sort`, `page`, dan `per_page` (1–100, default 20). `GET /v1/payments` juga mendukung filter persis `reference_id`. Kewajiban yang payment-nya masih `PENDING` tetap ditampilkan dengan ringkasan pending, tetapi tidak tersedia untuk pencatatan kedua.

###### `POST /v1/payments`

Satu referensi hanya boleh memiliki satu payment `PENDING` aktif; percobaan kedua dengan key berbeda menjawab `409 PAYMENT_PENDING_EXISTS`.

`reference_type`: `INVOICE`, `VENDOR_BILL`, `PAYROLL`, `PAYROLL_PPH21`, `PAYROLL_BPJS`.

```json
{"reference_type":"INVOICE","reference_id":"INV-SO-1001","paid_on":"2026-12-01","amount_minor":11100000}
```

```json
{"payment_id":1,"reference_type":"INVOICE","reference_id":"INV-SO-1001","status":"PENDING","paid_on":"2026-12-01","currency":"IDR","amount_minor":11100000,"maker":"fin-demo"}
```

Gagal: `404 INVOICE_NOT_FOUND`/`VENDOR_BILL_NOT_FOUND`/`PAYROLL_NOT_FOUND`, `409 PAYMENT_EXISTS`, `409 PAYMENT_PENDING_EXISTS`, `422 PAYMENT_EXCEEDS_RECEIVABLE`, `422 PAYMENT_PARTIAL_UNSUPPORTED` (`VENDOR_BILL` wajib lunas penuh per invoice), `422 REFERENCE_TYPE_UNSUPPORTED`.

###### `POST /v1/payments/{payment_id}/approve`

Tanpa body.

```json
{"payment_id":1,"reference_type":"INVOICE","reference_id":"INV-SO-1001","status":"PAID","paid_on":"2026-12-01","currency":"IDR","amount_minor":11100000,"maker":"fin-demo","checker":"fin-checker","approved_at":"2026-12-01T10:00:00+00:00","reference_status":"PAID","journal_entry_id":2,"invoice_status":"PAID"}
```

Jurnal menyesuaikan tipe: invoice `Dr Kas / Cr Piutang`; vendor bill `Dr Utang Usaha / Cr Kas`; payroll net `Dr Utang Gaji / Cr Kas`; remitansi `Dr Utang PPh 21` atau `Dr Utang BPJS / Cr Kas`. Gagal: `404 PAYMENT_NOT_FOUND`, `409 PAYMENT_NOT_PENDING`, `422 SELF_APPROVAL`, `422 PAYMENT_EXCEEDS_RECEIVABLE`, `422 PAYMENT_PARTIAL_UNSUPPORTED` (sisa bill berubah sehingga nominal tidak lagi sama dengan sisa).

###### `POST /v1/periods/{period}/close`

Tanpa body; mulai tanggal 6 bulan berikutnya (tanggal 5 masih ditolak `422 PERIOD_CLOSE_TOO_EARLY`).

```json
{"period":"2026-10","status":"CLOSED","closed_at":"2026-12-01T10:00:00+00:00","closed_by":"fin-checker"}
```

Gagal: `400 PERIOD_INVALID`, `422 PERIOD_CLOSE_TOO_EARLY`.

###### `POST /v1/periods/{period}/reopen`

```json
{"approval_ref":"APR-2026-10"}
```

```json
{"period":"2026-10","status":"OPEN","approval_ref":"APR-2026-10","reopened_by":"fin-checker"}
```

Gagal: `400 PERIOD_INVALID`, `409 PERIOD_NOT_CLOSED`.

###### `GET /v1/reports/profit-loss`

Laporan dihitung dari jurnal.

```json
{"period":"2026-11","revenue_minor":10000000,"retur_minor":0,"hpp_minor":0,"salary_expense_minor":0,"repair_expense_minor":0,"profit_minor":10000000}
```

Gagal: `400 PERIOD_INVALID`.

###### `GET /v1/reports/balance-sheet`

```json
{"as_of":"2026-12-31","assets":{"Kas":11100000,"Piutang":0,"Persediaan":0,"PPN Masukan":0},"liabilities":{"Utang Usaha":0,"Utang Gaji":0,"Utang PPh 21":0,"Utang BPJS":0,"CustomerAdvance":0,"PPN Keluar":1100000},"equity_minor":10000000,"total_assets_minor":11100000,"total_liabilities_equity_minor":11100000,"balanced":true}
```

Gagal: `400 PERIOD_INVALID` (format `as_of` salah).

###### `GET /v1/journal-entries`

Parameter `period`, `account`, `limit` (1–200), `offset`.

```json
{"entries":[{"entry_id":1,"period":"2026-11","posted_on":"2026-11-29","memo":"Invoice INV-SO-1001 untuk CUST-01","lines":[{"account":"Piutang","debit_minor":11100000,"credit_minor":0}],"debit_minor":11100000,"credit_minor":11100000}],"total":1,"limit":50,"offset":0}
```

###### `GET /v1/journal-entries/{entry_id}`

```json
{"entry_id":1,"period":"2026-11","posted_on":"2026-11-29","memo":"Invoice INV-SO-1001 untuk CUST-01","lines":[{"account":"Piutang","debit_minor":11100000,"credit_minor":0},{"account":"Pendapatan","debit_minor":0,"credit_minor":10000000},{"account":"PPN Keluar","debit_minor":0,"credit_minor":1100000}],"debit_minor":11100000,"credit_minor":11100000}
```

Gagal: `404 JOURNAL_ENTRY_NOT_FOUND`.

#### Callback dari Keuangan ke mitra

Callback dikirim setelah approval pembayaran atau posting dokumen, dengan key asli peristiwa dan `X-Request-ID`. Gagal kirim → masuk `callback_attempts` dan di-retry tiap `CALLBACK_RETRY_SECONDS` (default 5 detik); transaksi tidak dibatalkan. Semua respons non-2xx di-retry, termasuk `401`/`403`/`409`.

| Tujuan | Method dan path | Auth | Idempotency-Key | Payload |
|---|---|---|---|---|
| CRM | POST `/api/v1/external/invoices/{invoice_no}/payment-callback` | `X-API-Key: $CRM_API_KEY` | `invoice:{sales_order_id}:created` saat invoice terbit, `invoice:{sales_order_id}:payment:{payment_id}` saat pelunasan | `invoice_no`, `sales_order_id`, `status` (`UNPAID`/`PARTIAL`/`PAID`), `paid_minor`, `outstanding_minor`, `currency` |
| CRM | PATCH `/sales-orders/{sales_order_id}/status` | `X-API-Key: $CRM_API_KEY` | `sales-order-status:{sales_order_id}` | `status` (`COMPLETED`) |
| HRM | POST `/api/v1/external/payroll/{run_id}/payment-callback` | Bearer OAuth client `kel2_keuangan` | `payroll-payment:{payment_id}` | `payment_status` (`UNPAID`/`PAID`), `finance_ref`, `amount_minor`, `currency`, `note` |
| SCM | POST `/api/v1/external/vendor-bills/{bill_no}/status` | `Authorization: Bearer $SCM_API_KEY` | `vendor-bill:{bill_no}:created` saat bill dibuat, `vendor-bill:{bill_no}:payment:{payment_id}` saat pelunasan | `bill_no`, `status` (`UNPAID`/`PAID`), `payable_minor`, `currency` |
| SCM | POST `/api/v1/external/vendor-debit-notes/{debit_note_no}` | `Authorization: Bearer $SCM_API_KEY` | `vendor-debit-note:{complaint_id}` | `lot_no`, `supplier_code`, `amount_minor`, `currency` |
| CRM, HRM, SCM | POST `/api/v1/external/approvals/{approval_id}` | sama dengan baris mitra di atas | `approval:{approval_id}:{status}` | `approval_id`, `kind`, `reference`, `status` (`APPROVED`/`REJECTED`), `reason`, `decided_by`, `decided_at`, `result` |

`{run_id}`, `payroll_run_id`, dan `batch_code` adalah nilai batch payroll yang sama. PATCH `COMPLETED` diantrekan setiap invoice mencapai `PAID` (approval pembayaran atau DP yang menutup seluruh tagihan), setelah payment-callback. CRM hanya menerima `SHIPPED → COMPLETED` dan menolak `409` bila invoice belum tercatat di CRM; antrean me-retry sampai berhasil. `CRM_API_KEY` harus sama dengan `CRM_KEY_FOR_FINANCE` di CRM supaya PATCH dikenali sebagai modul `FINANCE`. Dengan `CALLBACK_ALLOW_UNAUTHENTICATED=0`, callback tanpa kredensial tidak dikirim dan tetap `PENDING` dengan `last_error`.

#### Status boundary

| Objek | Status internal Keuangan | Nilai yang dikirim ke mitra |
|---|---|---|
| Invoice | `ISSUED` → `PARTIALLY_PAID` → `PAID` | `UNPAID` → `PARTIAL` → `PAID` |
| Vendor bill | `MATCHED` → `UNPAID` → `PAID` | `UNPAID` → `PAID` |
| Payroll | `POSTED` → `PAID` | `UNPAID` → `PAID` |

`PARTIALLY_PAID` bukan nilai callback; gunakan `PARTIAL`. `OVERDUE` dihitung saat dibaca dari `due_date`, tidak disimpan.

#### Aturan bersama

- Error selalu `{"error": {"code", "message", "request_id"}}`: `400` payload, `401`/`403` auth, `404` tidak ada, `409` konflik/idempotensi, `422` aturan bisnis.
- `Idempotency-Key` wajib pada semua mutasi di katalog kecuali `periods/close`, `periods/reopen`, serta kalkulasi stateless `credit-checks` dan `discounts/calculate`; key sama + payload sama → response lama, payload beda → `409`; header hilang → `400 IDEMPOTENCY_KEY_REQUIRED`. Callback memakai key asli peristiwa sehingga retry payload yang sama tidak menggandakan efek.
- `X-Request-ID` dibuat bila tidak dikirim dan diteruskan ke response serta callback.
- Uang selalu integer satuan minor (`amount_minor`) dengan `currency` `IDR`; PPN 11% dibulatkan ke bawah.
- Periode tertutup menolak mutasi uang dan biaya dengan `422 PERIOD_CLOSED`; tutup buku baru boleh mulai tanggal 6 bulan berikutnya (tanggal 5 ditolak), buka kembali butuh `approval_ref`.
- Anggaran disimpan per `(cost_center, period)`; reservasi bahan satu per `po_code` dan dipakai bersama oleh `purchase-orders` dan `material-budget-reservations`. Reservasi yang sudah dilepas tidak bisa dipakai ulang.
- Diskon quotation dihitung stateless: kuantitas `>=500` = 10%, `>=100` = 5%, selain itu 0%. CRM yang menerapkan ke `line_total`.
- Batas hitung: diskon quotation, harga bersih, dan komisi/fee sales dihitung CRM. Keuangan menghitung PPN 11%, total invoice, jurnal, dan laporan; `POST /v1/invoices` menerima harga bersih per item, bukan nilai sebelum diskon.

Contoh alur HTTP yang bisa dijalankan ada di `examples/api_demo.py`; demo ini memakai database demo yang sudah di-seed.

### Database dan migrasi

- `db` memakai `postgres:18-alpine`; data di volume `pgdata`. `compose.yaml` tidak mempublish port database. Hanya overlay `compose.host.yaml` (dipakai `npm run db:up`) yang membuka `127.0.0.1:${POSTGRES_PORT:-5433}` untuk backend host.
- `api` menjalankan `alembic upgrade head` sebelum uvicorn start.
- Database test `<POSTGRES_DB>_test` (default `keuangan_test`) dibuat sekali oleh `deploy/initdb/01-test-db.sh` saat volume pertama diinisialisasi; pytest selalu memakai database ini, bukan database utama.
- Skema dikelola Alembic di `migrations/versions/`. Jangan menulis DDL manual; revisi yang sudah dipakai tidak diedit, buat revisi baru.
- `0009_demo_seed` mengisi data demo 2026-11 (invoice, DP, credit note, pembayaran, vendor bill, payroll, reservasi anggaran, audit) agar dashboard tidak kosong. `0010_budget_periods` menambahkan periode anggaran; `0011_invoice_advances` menambahkan `advance_applied_minor`; `0012_payroll_deductions` menambahkan gross/PPh/BPJS dan tipe pembayaran remitansi; `0013_api_keys` menambahkan API key masuk; `0014_callback_method` menambahkan kolom `method` pada `callback_attempts` untuk PATCH status sales order. `alembic downgrade 0008` menghapus data seed tersebut.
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
