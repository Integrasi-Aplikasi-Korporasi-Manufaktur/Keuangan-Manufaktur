# AGENTS.md — Keuangan Manufaktur

Konteks kerja agent untuk repo ini. Baca sebelum menyentuh kode.

## 1. Konteks

Tugas mata kuliah **Integrasi Aplikasi Korporasi**, level integrasi **API-level integration** (bukan ETL/data-level). Satu grup manufaktur fiktif dipecah menjadi empat sub-sistem yang berdiri sendiri:

```mermaid
flowchart LR
    SCM[SCM<br/>PO, goods receipt, stok, biaya bahan]
    CRM[CRM<br/>customer, sales order, keluhan]
    HRM[HRM<br/>karyawan, shift, payroll]
    FIN[Keuangan — repo ini<br/>invoice, AP/AR, payment, budget, jurnal]
    SCM -->|REST /v1| FIN
    CRM -->|REST /v1| FIN
    HRM -->|REST /v1| FIN
    FIN -->|REST /v1| SCM
    FIN -->|REST /v1| CRM
    FIN -->|REST /v1| HRM
```

Repo ini memegang uang: **invoice, accounts payable/receivable, pembayaran, anggaran, dan jurnal**. Kita sumber kebenaran nilai uang; modul lain sumber kebenaran domainnya sendiri (PO, sales order, payroll). Setelah diskusi lanjutan, scope Keuangan juga mencakup `CustomerAdvance` (DP), `CreditNote` dan `VendorDebitNote`, `MaterialBudgetReservation`, period close, maker–checker, serta laporan laba rugi dan neraca.

Arah data yang diharapkan:

| Arah | Data | Dipakai untuk |
|---|---|---|
| SCM → keuangan | purchase order, goods receipt, harga bahan, lot, biaya produksi per order, `MaterialConsumption` | three-way match, utang vendor, HPP, pelepasan anggaran bahan |
| CRM → keuangan | sales order, customer, termin, `credit_limit_minor`, komplain kualitas | cek exposure, DP, invoice penjualan, *aging*, credit note |
| HRM → keuangan | `BudgetReservation`, `PayrollAccrual`, headcount per cost center | biaya tenaga kerja, alokasi cost center |
| keuangan → modul lain | status invoice, `PaymentStatus`, sisa anggaran, AR *aging* | blokir pengiriman, prioritas produksi, keputusan kredit |

Rantai proses bisnisnya: SCM meminta operator ke HRM dan mengirim PO/`goods receipt`/lot/invoice serta biaya produksi per order; HRM mengajukan `BudgetReservation` dan mengirim `PayrollAccrual`; CRM mengirim sales order, termin, dan limit kredit; Keuangan menerbitkan invoice saat sales order `SHIPPED`, mencatat utang dan piutang, memproses DP dan credit note, membayar, mengembalikan status ke tiga mitra, serta menyediakan sisa anggaran dan *aging* untuk blokir pengiriman, prioritas produksi, dan keputusan kredit. Keputusan final diskusi 19 November 2026 ada di `../proposal-divisi/HASIL-DISKUSI-FINAL.md`. Dokumen itu menggantikan ADR `0002` dan `0005` pada pemicu invoice: saat `SHIPPED`, bukan saat sales order diterima. Rincian keputusan lain: `docs/adr/0002`–`0005`. Repo ini fokus mengimplementasikan Keuangan.

Perusahaan yang dipakai: **PT. Panata Jaya Mandiri** (komponen otomotif, anak usaha PT Selamat Sempurna Tbk), dikonfirmasi pemilik repo. Bukti cakupan modul finance–procurement–production–sales: [Annual Report SMSM 2023](https://www.smsm.co.id/uploads/attachment/Annual%20Report%20SMSM%202023%2020240625.pdf). Klaim proses bisnis spesifik wajib berasal dari dokumen mitra atau diskusi yang tercatat; jangan mengarang. Asumsi simulasi ditandai eksplisit sebagai asumsi.

## 2. Batas modul dan kontrak integrasi

- Satu modul = satu database. **Dilarang** query atau join lintas database modul lain. Semua pertukaran data lewat HTTP REST `/v1`.
- **Contract-first**: sebelum menulis handler, tulis kontraknya dulu — method, path, request/response JSON, status code, dan siapa pemanggilnya. Kontrak yang berubah wajib disinkronkan ke dokumen/laporan pada commit yang sama.
- Fokus implementasi repo ini adalah Keuangan. Kontrak `/v1` hasil diskusi final tercatat di `../proposal-divisi/HASIL-DISKUSI-FINAL.md` bagian 2 — pakai sebagai sumber kebenaran method, path, dan status code; jangan mengarang field di luar kontrak itu. ADR `0002`–`0005` tetap berlaku untuk keputusan yang tidak bertentangan. Nominal `MaterialBudgetReservation` dan format `period`/`payroll_run_id` masih perlu sinkron dengan SCM dan HRM. Kesetaraan `run_id` = `payroll_run_id` = `batch_code` sudah dikunci di kontrak; format nilainya masih terbuka.
- Permukaan endpoint Keuangan — daftar endpoint yang di-serve, callback ke mitra, idempotency key, dan pemetaan status — ada di `../proposal-divisi/API-ENDPOINT-MATRIX.md` bagian A–E (versi DOCX untuk pembaca manusia di `../proposal-divisi/API-ENDPOINT-MATRIX.docx`). Ringkasan ini hanya mencakup Keuangan dan batasnya dengan tiga mitra; sumber kebenaran tetap `../proposal-divisi/API-CONTRACT.md`.
- Setiap endpoint mutasi uang (posting invoice, payment, adjustment) wajib idempoten lewat header `Idempotency-Key`; key sama + payload sama → response lama, payload beda → `409`. Daftar key kanonik ada di matriks bagian C; `VendorDebitNote` memakai `vendor-debit-note:{complaint_id}`.
- Uang selalu `integer` dalam satuan minor (rupiah tanpa desimal → `amount_minor`) plus field `currency` (`IDR`). Jangan pakai float untuk uang.
- Waktu ISO-8601 UTC. Header `X-Request-ID` diteruskan ke modul lain dan dicatat di audit log.
- Error selalu satu bentuk: `{"error": {"code": "...", "message": "...", "request_id": "..."}}`. `400` payload salah, `401`/`403` auth, `404` entitas tidak ada, `409` konflik/idempotensi, `422` aturan bisnis gagal.
- Auth antar-modul: hanya `Authorization: Bearer <token>` dari `POST /oauth/token` (`grant_type=client_credentials`); kredensial demo, jangan bikin klaim siap produksi.
- Semua perubahan saldo/status uang masuk **audit log append-only** (who, what, before, after, request id). Audit log tidak boleh menyimpan token.
- Kepemilikan data dan urutan persistensi ada di ADR `0007`: milik Keuangan, cermin mitra, turunan. Laporan turunan tidak disimpan.

## 3. Stack dan perintah

Python 3.13 + `uv`. `pyproject.toml` sumber kebenaran dependency; `uv.lock` ikut di-commit, `.venv/` tidak.

```bash
uv sync
uv add <paket>
docker compose up -d --build                                  # mode produksi :8000
docker compose --profile dev up -d --build api-dev            # backend reload
docker compose --profile dev run --rm -T api-dev uv run pytest
docker compose --profile dev run --rm -T api-dev uv run alembic upgrade head
```

Port 5432 tidak dipublish; test berjalan di dalam Compose memakai database `keuangan_test`.

Dilarang `pip`, `python -m venv`, atau `python` sistem. Dependency baru hanya kalau stdlib tidak cukup.

### Kontrol Git dan kredensial (milik user)

Remote `origin` memakai HTTPS + credential helper `gh`, jadi `fetch`, `pull`, dan `push` branch fitur berjalan tanpa prompt. Sebelum operasi remote, pastikan `gh auth status` sukses; kalau gagal, berhenti dan laporkan. Dilarang mengetik, menyimpan, atau meneruskan secret, dan dilarang mengulangi operasi dalam bentuk lain untuk menghindari prompt. Jika prompt passphrase/PIN/2FA muncul, hentikan tanpa memasukkan apa pun.

### Runtime (ADR 0006)

Aplikasi berjalan sebagai satu runtime: PostgreSQL 18 + FastAPI (SQLAlchemy 2.0, Alembic) + Vue 3 lewat Docker Compose. Tidak ada server stdlib, SQLite, atau runner migrasi kedua.

- PostgreSQL 18 via Docker Compose; data di volume `pgdata`. Port database tidak dipublish pada `compose.yaml`; overlay `compose.host.yaml` hanya membuka loopback untuk backend host.
- FastAPI + SQLAlchemy 2.0 + Alembic. Skema hanya lewat `migrations/versions/`; tidak ada `shared/migrate.py` atau migrasi `.up.sql`/`.down.sql`.
- Vue 3 + Vite + TypeScript di `web/`; `web/dist/` disajikan FastAPI, tanpa CORS.
- Token opaque per divisi, hash di `api_clients`, scope per kelompok endpoint. Klien demo: `crm-kel7`, `scm-kel8`, `hrm-kel12`, `fin-demo`, `fin-checker`; secret `demo`; semua punya `dashboard:read`, masing-masing ditambah `ar:write`/`ap:write`/`payroll:write`, dan `fin-demo`/`fin-checker` memegang `internal:write`. 
- Kontrak tetap `../proposal-divisi/API-CONTRACT.md`; OpenAPI FastAPI dijaga `tests/test_openapi_contract.py`.
- Demo LAN dan callback base dari environment; runbook di `docs/deploy-lan.md`. Tunnel internet di luar scope.

### Kondisi sekarang

Repo memuat aplikasi FastAPI dengan router per fitur: `features/order_to_cash` (invoice, kredit, DP otomatis, credit note, payment, diskon, remitansi PPh/BPJS), `features/budget` (anggaran per cost center dan periode), `features/ledger` (period close, laporan, jurnal read-only), `features/vendor_payroll` (PO/GR, vendor bill, konsumsi, produksi, debit note, payroll gross/PPh/BPJS), `features/dashboard` (read model PostgreSQL), `features/integration` (proxy baca API CRM/HRM/SCM untuk halaman Integrasi), dan `features/approval` (antrean persetujuan manual: permintaan mitra di `MANUAL_APPROVAL_KINDS` dijawab `202`, diposting saat staf Keuangan menyetujui, keputusan dikirim balik lewat antrean callback). `app/main.py` merakit router, `/healthz`, `/oauth/token`, dan SPA; `shared/` berisi auth, database, error, idempotency, jurnal, dan guard periode. Dashboard Vue dibangun ke `web/dist/` dan disajikan API pada origin yang sama. Dashboard Vue memakai `vue-router` dengan delapan menu: `/ringkasan` (posisi, laba rugi, neraca, DP pelanggan, nota kredit/debit, HPP produksi, Perlu tindakan), `/persetujuan`, `/piutang`, `/pembayaran`, `/utang` (utang vendor dengan umur tagihan dan pembayaran), `/anggaran` (pagu per cost center dan periode, reservasi aktif, payroll berkomponen gross/PPh 21/BPJS), `/jurnal` (jurnal dan audit log sebagai tab), dan `/integrasi/{crm,hrm,scm}` (satu halaman dengan status koneksi ketiga mitra). Tabel dipotong 20 baris dengan tombol prev/next yang hanya muncul bila lebih dari satu halaman. `GET /v1/dashboard` mengirim `budget_periods` (pagu, terikat, rilis, sisa per `(cost_center, period)`), `budget_reservations` (referensi, sumber `SALARY`/`MATERIAL`, status rilis), komponen payroll (`gross_minor`, `pph21_minor`, `bpjs_minor`, `paid_*`), `age_days` tagihan vendor, DP pelanggan, nota kredit/debit vendor, dan biaya produksi; `budgets` dan `summary.budget_remaining_minor` tetap dikirim sebagai agregat semua periode. Halaman Integrasi memanggil `GET /v1/integration/{divisi}`; proxy server membaca `CRM_BASE_URL`/`HRM_BASE_URL`/`SCM_BASE_URL` beserta kredensial `.env`, sehingga kunci mitra tidak pernah dikirim ke browser. `examples/api_demo.py` adalah demo HTTP terhadap API berjalan. Bahasa visual dashboard dikunci di `web/DESIGN.md`, [ADR 0008](docs/adr/0008-bahasa-visual-dashboard.md), dan [ADR 0009](docs/adr/0009-struktur-menu-dan-persetujuan.md): rail putih dengan grup menu, wordmark PJM (`web/src/assets/img/pjm.webp`, 112px di rail dan 176px di login) menggantikan mark gear SVG, nama legal `PT. Panata Jaya Mandiri`, palet vivid korporat, IBM Plex Sans self-host, tema terang saja, tanpa band foto di dalam dashboard, tanpa Tailwind/shadcn-vue.
Migrasi database hanya lewat revisi Alembic di `migrations/versions/`, dijalankan dengan `uv run alembic upgrade head` atau `make migrate`. File revisi yang sudah dipakai tidak diedit; perubahan lanjut dibuat sebagai revisi baru (`uv run alembic revision -m "..."`). DDL manual di luar Alembic dilarang, dan modul fitur tidak boleh membuat atau mengubah tabel saat runtime. Skema dan data seed berada di revisi terpisah; `0009_demo_seed` mengisi transaksi demo 2026-11 agar dashboard tidak kosong, `0010_budget_periods` menambahkan periode anggaran, `0011_invoice_advances` menambahkan `advance_applied_minor`, `0012_payroll_deductions` memisahkan gross/PPh/BPJS dan remitansi, `0013_api_keys` menambahkan API key masuk, `0014_callback_method` menambahkan kolom `method` pada antrean callback untuk PATCH status sales order, `0018_approval_requests` menambahkan antrean persetujuan manual, `0019_payment_first_checker` mengatur pembayaran maker-checker, `0020_fin_manager` menambah peran checker, `0021_drop_api_keys` menghapus API key masuk, `0022_budget_2026_12` mengisi pagu 2026-12 untuk `WH-01` dan `CC-200`, dan `0023_budget_2027` menyalin pagu 2026-12 ke seluruh periode 2027. Rollback memakai revisi `.down` Alembic atau migrasi maju baru; tidak ada runner SQLite atau tabel `schema_migrations` manual.

### Repositori mitra dan kontrak aktual

Organisasi GitHub: `Integrasi-Aplikasi-Korporasi-Manufaktur` (publik). Per 2026-11-30 repo yang ada:

|Repo|Branch|Isi|Catatan|
|---|---|---|---|
|`Keuangan-Manufaktur`|`main`|repo ini|FastAPI + PostgreSQL + Vue|
|`CRM-Manufaktur`|`main`|CRM|FastAPI + SQLite; README v1.3, kode acuan Keuangan `8e4e682`|
|`HRM-Manufaktur`|`main`|HRM|FastAPI + SQLite; live Railway; `docs/KONTRAK_API_HRM.md`|
|`proposal-divisi`|`main`|kontrak empat divisi|`API-CONTRACT.md` dan matriks endpoint|
|SCM|belum ada|SCM|hanya proposal; jangan menganggap kode SCM sudah ada|

Kontrak mitra yang sudah dibaca dari kode, bukan hanya proposal:

- CRM `app/services/finance_client.py` memanggil `POST /v1/discounts/calculate` bila `FINANCE_DISCOUNT_PATH` diisi. Body: `customer_id`, `customer_type`, `items[{product_id, quantity, unit_price_minor}]`. Balasan: `items[{product_id, discount_percent}]`, persen bulat 0-100. Endpoint ini sudah ada di Keuangan.
- CRM menghitung DP 30% dari total sebelum PPN untuk pelanggan baru atau pesanan di atas Rp50.000.000, lalu memanggil `POST /v1/customer-advances`. Keuangan memotong DP otomatis saat invoice, atau langsung saat DP datang setelah invoice masih terbuka.
- Callback CRM `POST /api/v1/external/invoices/{invoice_no}/payment-callback` membawa `sales_order_id`, `status`, `paid_minor`, `outstanding_minor`. Keuangan mengirim Bearer token OAuth client `keuangan` (secret dari `CRM_CLIENT_SECRET`); client_id/secret demo di `.env.example` hanya placeholder, nilai asli diisi di `.env`. Saat invoice mencapai `PAID`, Keuangan juga mengantrekan `PATCH /sales-orders/{sales_order_id}/status` dengan body `{"status":"COMPLETED"}` dan key `sales-order-status:{sales_order_id}`; Client OAuth `keuangan` di CRM membuat CRM mengenalinya sebagai modul `FINANCE`.
- HRM `POST /v1/budget-reservations` mengirim field tambahan (`request_code`, `department_code`, `amount_minor`, `requester_system`, `position_title`, `reason`). Model Keuangan menerima field itu dan memvalidasi `request_code` serta `amount_minor`.
- HRM `POST /v1/payroll-accruals` mengirim `run_id`, `batch_code`, `total_gross_minor`, `total_deductions_minor`, `total_net_minor`, dan baris per karyawan. Keuangan menerima payload lama dan payload HRM; baris HRM diagregasi per cost center, jurnal memakai gross, dan PPh 21/BPJS menjadi utang sampai diremitansi lewat payment maker-checker.
- HRM memanggil `GET /v1/budgets/{cost_center}/remaining?period=YYYY-MM`; Keuangan memakai anggaran per `(cost_center, period)`. HRM membaca `payment_status` dari `GET /v1/payroll-accruals/{run_id}`; field itu sudah ada.
- Callback Keuangan ke HRM memakai Bearer OAuth client `kel2_keuangan`; payload memuat `payment_status`, `finance_ref`, `amount_minor`, `currency`, dan `note`.
- SCM belum punya repo. Path dan payload SCM di `API-CONTRACT.md` masih proposal, bukan kode yang bisa diverifikasi. Callback SCM memakai Bearer token OAuth client `keuangan` (`SCM_CLIENT_SECRET`).

### Struktur proyek

Struktur mengikuti pola feature-based dari [artikel ini](https://dev.to/hxnain619/why-i-switched-to-a-feature-based-folder-structure-and-why-you-should-too-3lpo), disesuaikan dengan Python:

```text
src/
├── app/main.py             # komposisi FastAPI, /healthz, /oauth/token, SPA
├── features/<slice>/       # api.py, service.py, repository.py, callbacks.py
└── shared/                 # auth, db, errors, idempotency, journal, periods
migrations/versions/        # revisi Alembic, global
tests/                      # seam HTTP dan paritas OpenAPI
examples/api_demo.py        # demo HTTP ke API berjalan
web/                        # Vue 3 + Vite + TypeScript + Playwright; src/features/<halaman>/ + vue-router
compose.yaml                # PostgreSQL 18 + API; profil dev: api-dev
compose.host.yaml           # overlay loopback database untuk backend host
docs/deploy-lan.md          # runbook demo LAN
```

- Fitur baru meletakkan handler HTTP di `api.py`, aturan bisnis di `service.py`, akses database di `repository.py`, dan test di `tests/`.
- Halaman web tinggal di `web/src/features/<halaman>/`; komponen yang dipakai dua halaman atau lebih naik ke `web/src/components/`.
- `shared/` hanya untuk kode yang sudah dipakai minimal dua fitur. Jangan taruh helper untuk kebutuhan hypothetical di sana.
- `migrations/` tetap global karena aturan satu modul satu database. DDL dan DML tidak dipindah ke folder fitur.
- `GLOSSARY.md`, `docs/adr/`, dan `docs/agents/` tetap di akar karena berisi vocabulary dan keputusan lintas fitur.
- Tidak ada root package `keuangan_manufaktur`, server stdlib, SQLite, atau entry point CLI terpisah; aplikasi dijalankan lewat Uvicorn/Docker Compose.

## 4. Workflow wajib

1. **Baca skill dulu.** Muat `skill://` yang relevan sebelum menulis solusi: `karpathy-guidelines` untuk perubahan bedah, `antislop` untuk UI/teks, `j-space` untuk tugas multi-langkah. Untuk kerja kontrak API, baca bagian kode dan dokumen yang ada — jangan menebak perilaku dari nama endpoint.
2. **Tulis todo list low-level.** Pecah pekerjaan menjadi item konkret: nama file, fungsi/endpoint, bentuk payload, batasan. Pakai tool `todo`; rencana abstrak ("rapikan integrasi") bukan todo.
3. **Implementasi bedah.** Sentuh hanya baris yang perlu. Hapus kode mati saat cutover; tanpa alias kompatibilitas. Abstraksi baru hanya kalau ada dua pemakai nyata.
4. **Verifikasi jalur yang berubah.** Jalankan server lalu `curl` endpoint yang berubah, atau skrip uji yang menyentuh alur itu; untuk alur lintas modul, jalankan stub modul lawan dan buktikan request/response-nya. Perubahan kontrak juga menjalankan test paritas OpenAPI. Daftar path, method, dan status di `tests/test_openapi_contract.py` harus berubah pada commit yang sama dengan `API-CONTRACT.md` dan route FastAPI; route baru tanpa entri test membuat suite gagal. Exit code 0 tanpa observasi bukan bukti.
5. **Commit atomik.** Satu commit = satu unit logis, Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`). Jangan campur fitur dengan perbaikan dokumen. Dilarang `git push` ke `main` dan `git push --force`; push hanya ke branch fitur, lalu `gh pr create`.
6. **Pilih branch sebelum menyunting.** Di `main`, buat branch `feat/…`, `fix/…`, atau `docs/…` lebih dulu. Di branch fitur, cek PR terbuka untuk branch itu: kalau PR relevan dengan task, kerjakan langsung di branch tersebut dan tambahkan commit ke PR-nya; kalau tidak relevan, buat branch baru dari `main` terbaru. Jangan menumpuk task yang tidak berkaitan di satu PR.
7. **Pull request menutup ticket.** Deskripsi PR wajib memuat baris penutup untuk setiap issue yang diselesaikan: `Closes #<n>` (`Fixes` dan `Resolves` juga diterima, tidak case-sensitive). Satu baris per issue. Tanpa kata kunci itu GitHub tidak menutup ticket otomatis saat PR di-merge. Jangan menutup issue secara manual selama PR-nya masih terbuka.

Selesai berarti: perilaku yang diminta bekerja end-to-end, kontrak tersinkron, verifikasi dijalankan, tidak ada file scratch, dan `AGENTS.md` tetap menggambarkan kondisi repo yang sebenarnya.

## 5. Gaya penulisan

- Identifier, kode, commit message, dan nama endpoint: Inggris. Prosa dokumen dan komentar: Indonesia.
- Istilah teknis yang lazim dipakai dalam Inggris tetap Inggris, italic di prosa: *idempotency key*, *goods receipt*, *audit log*, *aging*.
- Tanpa dwibahasa dalam satu frasa (`piutang (accounts receivable)` dilarang).
- Bukti berupa angka, status code, atau kutipan respons — bukan kata sifat. Dilarang memakai "regresi" untuk menyebut penurunan nilai; tulis penurunan.
- Jangan menambah klaim kesiapan produksi. Ini simulasi praktikum: kredensial demo, satu penulis, skema yang masih berevolusi. PostgreSQL 18 di ADR 0006 bukan klaim kesiapan produksi.

## 6. Referensi

DOI sudah diverifikasi lewat OpenAlex. Library Mendeley belum memuat paper ERP, jadi jangan mengarang sitasi dari sana; tambahkan paper baru ke Mendeley sebelum dipakai di laporan.

| Referensi | Dipakai untuk |
|---|---|
| He & Xu, *Integration of Distributed Enterprise Applications: A Survey*, IEEE TII 2012, [10.1109/TII.2012.2189221](https://doi.org/10.1109/TII.2012.2189221) | taksonomi arsitektur integrasi (point-to-point, hub, bus) |
| Gorkhali & Xu, *Enterprise Application Integration in Industrial Integration: A Literature Review*, JIIM 2016, [10.1142/S2424862216500147](https://doi.org/10.1142/S2424862216500147) | state of the art EAI dan kesenjangan riset |
| Puschmann & Alt, *Enterprise application integration systems and architecture — the case of the Robert Bosch Group*, JEIM 2004, [10.1108/17410390410518754](https://doi.org/10.1108/17410390410518754) | studi kasus ERP–SCM–CRM terintegrasi di manufaktur |
| Lam, *Investigating success factors in enterprise application integration*, EJIS 2005, [10.1057/palgrave.ejis.3000530](https://doi.org/10.1057/palgrave.ejis.3000530) | critical success factors proyek integrasi |
| Irani, Themistocleous & Love, *The impact of EAI on information system lifecycles*, Information & Management 2003, [10.1016/S0378-7206(03)00046-6](https://doi.org/10.1016/S0378-7206(03)00046-6) | dampak integrasi pada siklus hidup sistem |
| Dechow & Mouritsen, *ERP systems, management control and the quest for integration*, AOS 2005, [10.1016/j.aos.2004.11.004](https://doi.org/10.1016/j.aos.2004.11.004) | peran ERP dalam kontrol manajemen dan integrasi keuangan |
| Jacobs & Weston, *Enterprise resource planning (ERP) — a brief history*, JOM 2006, [10.1016/j.jom.2006.11.005](https://doi.org/10.1016/j.jom.2006.11.005) | asal dan batas klaim kemampuan ERP |
| Ngai, Law & Wat, *Examining the critical success factors in the adoption of ERP*, Computers in Industry 2008, [10.1016/j.compind.2007.12.001](https://doi.org/10.1016/j.compind.2007.12.001) | CSF adopsi ERP |
| Papazoglou & van den Heuvel, *Service oriented architectures: approaches, technologies and research issues*, VLDB J 2007, [10.1007/s00778-007-0044-3](https://doi.org/10.1007/s00778-007-0044-3) | dasar desain service dan ESB |

## Agent skills

### Issue tracker

Issue dan spesifikasi disimpan sebagai GitHub Issues repo ini lewat CLI `gh`. Lihat `docs/agents/issue-tracker.md`.

### Triage labels

Lima peran triage memakai label bernama sama: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. Lihat `docs/agents/triage-labels.md`.

### Domain docs

Satu konteks: `GLOSSARY.md` dan `docs/adr/` di akar repo. Lihat `docs/agents/domain.md`.

### Hasil diskusi lintas divisi

`../proposal-divisi/HASIL-DISKUSI-FINAL.md` mengunci kontrak dan proses bisnis empat divisi. Delta per proposal dan item yang masih terbuka ada di `../proposal-divisi/SINKRONISASI-4-DIVISI.md`; patch fokus Keuangan ada di `../proposal-divisi/PATCH-KEUANGAN.md`. Kosakata baru (`CustomerAdvance`, `CreditNote`, `VendorDebitNote`, `MaterialConsumption`, `ConsignmentStock`, `PeriodClose`, `PaymentStatus`, `OrderStatus`) ada di bagian 5 dokumen itu; `GLOSSARY.md` repo sudah mengikuti bagian 5 tersebut pada 2026-11-24 dan bertambah `BudgetPeriod` pada 2026-12-14 (14 istilah).

### MCP Google Drive

`.omp/mcp.json` mengaktifkan `google-drive` lewat `npx -y @piotr-agier/google-drive-mcp`. Token OAuth ada di `~/.config/google-drive-mcp/tokens.json` dan tidak boleh disalin ke repo. Gunakan server ini untuk membaca atau menyunting dokumen proposal di Google Docs; jalankan `authGetStatus` lebih dulu bila tool gagal.
