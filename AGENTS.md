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

Perusahaan yang dipakai: **PT Panata Jaya Mandiri** (komponen otomotif, anak usaha PT Selamat Sempurna Tbk), dikonfirmasi pemilik repo. Bukti cakupan modul finance–procurement–production–sales: [Annual Report SMSM 2023](https://www.smsm.co.id/uploads/attachment/Annual%20Report%20SMSM%202023%2020240625.pdf). Klaim proses bisnis spesifik wajib berasal dari dokumen mitra atau diskusi yang tercatat; jangan mengarang. Asumsi simulasi ditandai eksplisit sebagai asumsi.

## 2. Batas modul dan kontrak integrasi

- Satu modul = satu database. **Dilarang** query atau join lintas database modul lain. Semua pertukaran data lewat HTTP REST `/v1`.
- **Contract-first**: sebelum menulis handler, tulis kontraknya dulu — method, path, request/response JSON, status code, dan siapa pemanggilnya. Kontrak yang berubah wajib disinkronkan ke dokumen/laporan pada commit yang sama.
- Fokus implementasi repo ini adalah Keuangan. Kontrak `/v1` hasil diskusi final tercatat di `../proposal-divisi/HASIL-DISKUSI-FINAL.md` bagian 2 — pakai sebagai sumber kebenaran method, path, dan status code; jangan mengarang field di luar kontrak itu. ADR `0002`–`0005` tetap berlaku untuk keputusan yang tidak bertentangan. Nominal `MaterialBudgetReservation` dan format `period`/`payroll_run_id` masih perlu sinkron dengan SCM dan HRM. Kesetaraan `run_id` = `payroll_run_id` = `batch_code` sudah dikunci di kontrak; format nilainya masih terbuka.
- Permukaan endpoint Keuangan — 22 endpoint yang di-serve, 5 callback ke mitra, 16 idempotency key, dan pemetaan status — ada di `../proposal-divisi/API-ENDPOINT-MATRIX.md` bagian A–E (versi DOCX untuk pembaca manusia di `../proposal-divisi/API-ENDPOINT-MATRIX.docx`). Ringkasan ini hanya mencakup Keuangan dan batasnya dengan tiga mitra; sumber kebenaran tetap `../proposal-divisi/API-CONTRACT.md`.
- Setiap endpoint mutasi uang (posting invoice, payment, adjustment) wajib idempoten lewat header `Idempotency-Key`; key sama + payload sama → response lama, payload beda → `409`. Daftar 16 key kanonik ada di matriks bagian C; `VendorDebitNote` memakai `vendor-debit-note:{complaint_id}`.
- Uang selalu `integer` dalam satuan minor (rupiah tanpa desimal → `amount_minor`) plus field `currency` (`IDR`). Jangan pakai float untuk uang.
- Setiap endpoint mutasi uang (posting invoice, payment, adjustment) wajib idempoten lewat header `Idempotency-Key`; key sama + payload sama → response lama, payload beda → `409`.
- Waktu ISO-8601 UTC. Header `X-Request-ID` diteruskan ke modul lain dan dicatat di audit log.
- Error selalu satu bentuk: `{"error": {"code": "...", "message": "...", "request_id": "..."}}`. `400` payload salah, `401`/`403` auth, `404` entitas tidak ada, `409` konflik/idempotensi, `422` aturan bisnis gagal.
- Auth antar-modul: `Authorization: Bearer <token>`; kredensial demo, jangan bikin klaim siap produksi.
- Semua perubahan saldo/status uang masuk **audit log append-only** (who, what, before, after, request id). Audit log tidak boleh menyimpan token.
- Kepemilikan data dan urutan persistensi ada di ADR `0007`: milik Keuangan, cermin mitra, turunan. Laporan turunan tidak disimpan.

## 3. Stack dan perintah

Python 3.13 + `uv`. `pyproject.toml` sumber kebenaran dependency; `uv.lock` ikut di-commit, `.venv/` tidak.

```bash
uv sync
uv add <paket>
docker compose up -d --build               # PostgreSQL 18 + API FastAPI di :8000
curl http://127.0.0.1:8000/healthz
docker compose run --rm api uv run pytest  # seam HTTP terhadap PostgreSQL
docker compose run --rm api uv run alembic upgrade head
```

Port 5432 tidak dipublish; test berjalan di dalam Compose memakai database `keuangan_test`.

Dilarang `pip`, `python -m venv`, atau `python` sistem. Dependency baru hanya kalau stdlib tidak cukup.

Perintah Git yang dapat meminta passphrase, PIN, OTP, atau kredensial dilarang dieksekusi agen. Termasuk `git push`, `pull`, `fetch`, `clone`, `ls-remote`, `submodule`, signed commit/tag, dan credential helper. Jika prompt muncul atau diharapkan, hentikan tanpa memasukkan apa pun dan laporkan perintah yang harus dijalankan pengguna.

### Target stack (ADR 0006)

Deliverable bergeser dari prototipe menjadi aplikasi yang dipanggil *live* oleh tiga divisi lain. Keputusan lengkap beserta alternatif yang ditolak ada di [`docs/adr/0006-stack-postgres-fastapi-vue.md`](docs/adr/0006-stack-postgres-fastapi-vue.md).

Fondasi runtime sudah berjalan: `compose.yaml` menyalakan PostgreSQL 18 dan API FastAPI, `GET /healthz` menyentuh database, `src/shared/errors.py` memasang envelope error dan `X-Request-ID`, dan `migrations/versions/0001_baseline.py` adalah revisi Alembic pertama (jurnal + audit).

- PostgreSQL 18 via Docker Compose; SQLite hanya untuk prototipe lama sampai cutover.
- FastAPI + SQLAlchemy 2.0 + Alembic. `shared/migrate.py` dihapus saat cutover; tidak ada dua runner migrasi.
- Vue 3 + Vite + TypeScript di `web/`; `web/dist/` disajikan FastAPI, tanpa CORS.
- Token opaque per divisi, hash di `api_clients`, scope per kelompok endpoint. Klien demo: `crm-kel7`, `scm-kel8`, `hrm-kel12`, `fin-demo`; secret `demo`; semua punya `dashboard:read`, masing-masing ditambah `ar:write`/`ap:write`/`payroll:write`, dan `fin-demo` memegang semua scope plus `internal:write`.
- Kontrak tetap `../proposal-divisi/API-CONTRACT.md`; OpenAPI FastAPI dijaga test paritas.
- LAN utama, internet cadangan; callback base dari environment, bukan `127.0.0.1`.

### Kondisi sekarang

Repo memuat mockup empat slice berbasis stdlib setelah refaktor feature-based: `features/order_to_cash/service.py` dan `features/vendor_payroll/service.py` berisi aturan murni; `app/server.py` server HTTP berstate in-memory dengan jurnal, callback ke CRM/SCM/HRM, period close, dan laporan; `migrations/` berisi skema dan seed jurnal serta audit log; `features/dashboard/repository.py` read model SQLite dan `features/dashboard/static/index.html` halaman simulasi yang dibaca lewat `GET /v1/dashboard`. `shared/journal.py` berisi aturan jurnal bersama dan `shared/migrate.py` runner migrasi. `examples/{order_to_cash_demo,vendor_demo,payroll_demo,period_reports_demo,migration_demo}.py` sebagai jalankan-check dengan angka kanonik dan uji migrasi. Entry point `keuangan-manufaktur` masih stub; state transaksi mockup tidak persisten, jurnal dan audit log persisten di `data/finance.sqlite3`. Aplikasi baru hidup berdampingan sampai cutover: `src/app/main.py` (FastAPI, `/healthz`, envelope error), `src/shared/db.py`, dan Alembic baseline di `migrations/versions/`.
Migrasi database wajib lewat pasangan berkas `migrations/NNNN_nama.up.sql` dan `.down.sql`, dijalankan dengan `uv run python -m shared.migrate up`. Runner mencatat versi di tabel `schema_migrations`. `features/dashboard/repository.py` dan modul lain dilarang membuat atau mengubah tabel secara langsung. Skema dan data seed berada di migrasi terpisah; file migrasi yang sudah dipakai tidak diedit, perubahan lanjut dibuat sebagai migrasi baru. Rollback memakai file `.down.sql` atau migrasi maju baru. SQLite dipakai untuk simulasi. Perpindahan ke PostgreSQL dan Alembic sudah diputuskan di ADR 0006; runner `shared/migrate.py` dan migrasi SQL dihapus saat cutover, dan DDL manual di luar Alembic tetap dilarang. Untuk aplikasi baru, perubahan skema hanya lewat revisi Alembic di `migrations/versions/` (`uv run alembic revision -m "..."`), bukan lewat file `.up.sql` baru.

### Struktur proyek

Struktur baru mengikuti pola feature-based dari [artikel ini](https://dev.to/hxnain619/why-i-switched-to-a-feature-based-folder-structure-and-why-you-should-too-3lpo), disesuaikan dengan Python bukan React:

```text
src/
├── app/                    # komposisi server dan routing /oauth/token, /v1
├── features/
│   ├── order_to_cash/      # service.py dan __init__.py
│   ├── vendor_payroll/     # service.py dan __init__.py
│   └── dashboard/          # repository.py, static/index.html, __init__.py
└── shared/                 # uang, waktu, error, auth yang dipakai minimal dua fitur
migrations/                 # skema global, bukan per fitur
docs/adr/                   # keputusan lintas fitur
```

- Fitur baru meletakkan handler HTTP di `api.py`, aturan bisnis di `service.py`, akses database di `repository.py`, dan test di folder fitur itu. Ekspor publik lewat `__init__.py` feature.
- Struktur target (ADR 0006), sebagian sudah ada:

```text
src/
├── app/                    # main.py: komposisi FastAPI
├── features/<slice>/       # api.py, service.py, repository.py, models.py, schemas.py
└── shared/                 # db.py, auth.py, money.py, errors.py, journal.py
migrations/                 # revisi Alembic, global
tests/                      # seam HTTP
compose.yaml                # PostgreSQL 18 + API
web/                        # Vue 3 + Vite + TypeScript
```

- Handler HTTP saat ini masih terpusat di `app/server.py`. Pemecahan per endpoint ke `api.py` tiap fitur menyusul.
- `shared/` hanya untuk kode yang sudah dipakai minimal dua fitur. Jangan taruh helper untuk kebutuhan hypothetical di sana.
- `migrations/` tetap global karena aturan satu modul satu database. DDL dan DML tidak dipindah ke folder fitur.
- `GLOSSARY.md`, `docs/adr/`, dan `docs/agents/` tetap di akar karena berisi vocabulary dan keputusan lintas fitur.
- Pemindahan mockup lama selesai. Aturan jurnal bersama berada di `shared/journal.py`; tidak ada lagi modul `keuangan_manufaktur` sebagai root package.

## 4. Workflow wajib

1. **Baca skill dulu.** Muat `skill://` yang relevan sebelum menulis solusi: `karpathy-guidelines` untuk perubahan bedah, `antislop` untuk UI/teks, `j-space` untuk tugas multi-langkah. Untuk kerja kontrak API, baca bagian kode dan dokumen yang ada — jangan menebak perilaku dari nama endpoint.
2. **Tulis todo list low-level.** Pecah pekerjaan menjadi item konkret: nama file, fungsi/endpoint, bentuk payload, batasan. Pakai tool `todo`; rencana abstrak ("rapikan integrasi") bukan todo.
3. **Implementasi bedah.** Sentuh hanya baris yang perlu. Hapus kode mati saat cutover; tanpa alias kompatibilitas. Abstraksi baru hanya kalau ada dua pemakai nyata.
4. **Verifikasi jalur yang berubah.** Jalankan server lalu `curl` endpoint yang berubah, atau skrip uji yang menyentuh alur itu; untuk alur lintas modul, jalankan stub modul lawan dan buktikan request/response-nya. Perubahan kontrak juga menjalankan test paritas OpenAPI. Exit code 0 tanpa observasi bukan bukti.
5. **Commit atomik.** Satu commit = satu unit logis, Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`). Jangan campur fitur dengan perbaikan dokumen. Dilarang `git push`, termasuk `git push --force`; remote SSH hanya dipakai untuk mengidentifikasi repo, bukan untuk publish.
6. **Pull request menutup ticket.** Deskripsi PR wajib memuat baris penutup untuk setiap issue yang diselesaikan: `Closes #<n>` (`Fixes` dan `Resolves` juga diterima, tidak case-sensitive). Satu baris per issue. Tanpa kata kunci itu GitHub tidak menutup ticket otomatis saat PR di-merge. Jangan menutup issue secara manual selama PR-nya masih terbuka.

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

`../proposal-divisi/HASIL-DISKUSI-FINAL.md` mengunci kontrak dan proses bisnis empat divisi. Delta per proposal dan item yang masih terbuka ada di `../proposal-divisi/SINKRONISASI-4-DIVISI.md`; patch fokus Keuangan ada di `../proposal-divisi/PATCH-KEUANGAN.md`. Kosakata baru (`CustomerAdvance`, `CreditNote`, `VendorDebitNote`, `MaterialConsumption`, `ConsignmentStock`, `PeriodClose`, `PaymentStatus`, `OrderStatus`) ada di bagian 5 dokumen itu; `GLOSSARY.md` repo sudah mengikuti bagian 5 tersebut pada 2026-11-24 (13 istilah).

### MCP Google Drive

`.omp/mcp.json` mengaktifkan `google-drive` lewat `npx -y @piotr-agier/google-drive-mcp`. Token OAuth ada di `~/.config/google-drive-mcp/tokens.json` dan tidak boleh disalin ke repo. Gunakan server ini untuk membaca atau menyunting dokumen proposal di Google Docs; jalankan `authGetStatus` lebih dulu bila tool gagal.
