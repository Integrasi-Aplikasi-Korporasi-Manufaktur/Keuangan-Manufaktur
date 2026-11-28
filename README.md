# Keuangan Manufaktur

Modul Keuangan untuk tugas Integrasi Aplikasi Korporasi. Kontrak berasal dari `../proposal-divisi/API-CONTRACT.md` dan `../proposal-divisi/HASIL-DISKUSI-FINAL.md`. Aturan kerja agent dan struktur kode ada di `AGENTS.md`.

## Status

Repo ini masih prototipe stdlib + SQLite: hanya jurnal dan *audit log* yang persisten, state transaksi lain hidup di memori proses. Target implementasi — PostgreSQL 18, FastAPI, SQLAlchemy, Alembic, Vue 3 + Vite + TypeScript — diputuskan di [`docs/adr/0006`](docs/adr/0006-stack-postgres-fastapi-vue.md) dan [`docs/adr/0007`](docs/adr/0007-kepemilikan-data-dan-persistensi.md), belum diimplementasi. Perintah di README ini menjelaskan kondisi prototipe, bukan target.

## Struktur proyek

Kode mengikuti pola feature-based, diadaptasi dari [artikel ini](https://dev.to/hxnain619/why-i-switched-to-a-feature-based-folder-structure-and-why-you-should-too-3lpo) untuk Python:

```text
src/
├── app/
│   ├── __init__.py         # entry point script
│   └── server.py           # komposisi HTTP /oauth/token dan /v1
├── features/
│   ├── order_to_cash/      # service.py, __init__.py
│   ├── vendor_payroll/     # service.py, __init__.py
│   └── dashboard/          # repository.py, static/index.html, __init__.py
└── shared/
    ├── journal.py
    └── migrate.py
migrations/                 # skema dan seed SQLite
docs/adr/                   # keputusan arsitektur
```

Fitur payroll dan period close belum memiliki folder sendiri; aturannya saat ini ada di `shared/journal.py` dan `app/server.py`. Detail aturan ada di `AGENTS.md` bagian "Struktur proyek".

Target struktur setelah cutover: `app/main.py`, `features/<slice>/{api,service,repository,models,schemas}.py`, `shared/{db,auth,money,errors,journal}.py`, `migrations/` revisi Alembic, dan `web/` untuk Vue. Lihat ADR 0006.

## Migrasi database

Skema dan seed SQLite berasal dari file migrasi, bukan DDL manual:

```bash
uv run python -m shared.migrate up
uv run python -m shared.migrate status
uv run python -m shared.migrate down 0002_seed_demo
```

Pasangan `.up.sql` dan `.down.sql` ada di `migrations/`. Database lokal berada di `data/finance.sqlite3` dan diabaikan git. Runner ini hanya untuk prototipe; setelah cutover, perubahan skema lewat Alembic (ADR 0006).

## Mockup slice

Jalankan skrip berikut dengan angka skenario kanonik. Tiap skrip mencetak `TEST DONE` bila assertion lolos:

```bash
uv run python examples/order_to_cash_demo.py
uv run python examples/vendor_demo.py
uv run python examples/payroll_demo.py
uv run python examples/period_reports_demo.py
uv run python examples/migration_demo.py
```

Slice mencakup cek kredit, DP, invoice, *credit note*, pembayaran maker–checker, callback ke CRM/SCM/HRM, three-way match, anggaran, konsinyasi, payroll, period close, laba rugi, neraca, *aging*, dan sisa anggaran. `migration_demo.py` menguji `up` dan `down` pada database sementara.

## Dashboard dan server mock

Jalankan server di `127.0.0.1:8080`:

```bash
uv run python -m app.server
```

Buka `http://127.0.0.1:8080/` untuk dashboard simulasi. Login demo memakai `fin-demo` dan `demo`. Data jurnal dan *audit log* dibaca dari SQLite lewat `GET /v1/dashboard`; state transaksi lain tetap berada di memori proses dan hilang saat server dimatikan. Entry point `keuangan-manufaktur` masih stub. Ini bukan implementasi final.
