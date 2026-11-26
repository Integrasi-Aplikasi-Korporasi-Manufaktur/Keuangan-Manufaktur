# Keuangan Manufaktur

Modul Keuangan untuk tugas Integrasi Aplikasi Korporasi. Kontrak berasal dari `../proposal-divisi/API-CONTRACT.md` dan `../proposal-divisi/HASIL-DISKUSI-FINAL.md`. Aturan kerja agent dan struktur kode ada di `AGENTS.md`.

## Struktur proyek

Kode baru mengikuti pola feature-based, diadaptasi dari [artikel ini](https://dev.to/hxnain619/why-i-switched-to-a-feature-based-folder-structure-and-why-you-should-too-3lpo) untuk Python:

```text
src/
├── app/                    # komposisi server dan routing
├── features/
│   ├── order_to_cash/
│   ├── vendor_payroll/
│   ├── payroll/
│   ├── period_close/
│   └── dashboard/
└── shared/                 # kode lintas fitur
migrations/                 # skema dan seed SQLite
docs/adr/                   # keputusan arsitektur
```

Mockup yang ada saat ini masih berada di `src/keuangan_manufaktur/`. Pemindahan ke `src/features/` dilakukan per fitur, bukan sekali rename. Detail aturan ada di `AGENTS.md` bagian "Struktur proyek".

## Migrasi database

Skema dan seed SQLite berasal dari file migrasi, bukan DDL manual:

```bash
uv run python -m keuangan_manufaktur.migrate up
uv run python -m keuangan_manufaktur.migrate status
uv run python -m keuangan_manufaktur.migrate down 0002_seed_demo
```

Pasangan `.up.sql` dan `.down.sql` ada di `migrations/`. Database lokal berada di `data/finance.sqlite3` dan diabaikan git.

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
uv run python -m keuangan_manufaktur.mock_api
```

Buka `http://127.0.0.1:8080/` untuk dashboard simulasi. Login demo memakai `fin-demo` dan `demo`. Data jurnal dan *audit log* dibaca dari SQLite lewat `GET /v1/dashboard`; state transaksi lain tetap berada di memori proses dan hilang saat server dimatikan. Ini bukan implementasi final.
