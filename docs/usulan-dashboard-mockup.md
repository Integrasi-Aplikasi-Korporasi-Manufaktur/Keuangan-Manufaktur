# Mockup dashboard Keuangan

Status: mockup historis. Stack yang menggantikannya diputuskan di [ADR 0006](adr/0006-stack-postgres-fastapi-vue.md) dan [ADR 0007](adr/0007-kepemilikan-data-dan-persistensi.md); dokumen ini menjelaskan kondisi sebelum cutover. Tanggal: 2026-11-26.

## 1. Keputusan database

SQLite dipakai karena `pyproject.toml` tidak punya dependency, `AGENTS.md` menetapkan satu modul satu database dengan satu penulis, dan file lokal cukup untuk simulasi. PostgreSQL memerlukan server dan dependency baru, jadi tidak dipakai. SQLAlchemy dan Alembic juga tidak ditambahkan sekarang karena runner stdlib sudah cukup untuk file migrasi; bila berpindah ke PostgreSQL, Alembic dapat menggantikan runner dengan revisi baru. Catatan 2026-11-29: keputusan ini berlaku untuk mockup; ADR 0006 memilih PostgreSQL 18 + Alembic untuk implementasi.

Berkas `data/finance.sqlite3` dibuat oleh runner migrasi saat `app/server.py` diimpor dan diabaikan git. Seed berisi 10 entri jurnal dan 3 event *audit log* dari angka kanonik `examples/period_reports_demo.py`, antara lain saldo awal Kas `200000000`, Pendapatan `100000000`, HPP `62000000`, dan beban gaji `80218841` dalam satuan minor. Angka ini berasal dari fixture simulasi, bukan data PT Panata Jaya Mandiri yang sesungguhnya.

`_journal()` dan `_audit()` di `app/server.py` kini menulis ke state proses **dan** ke SQLite lewat `features/dashboard/repository.py`. Mutasi uang yang masuk lewat `POST /v1/invoices`, `/v1/payments`, `/v1/credit-notes`, dan endpoint lain dengan sendirinya muncul di dashboard. Dengan demikian jalur yang sama bisa menerima data asli saat kontrak mitra final.

### Skema awal

| Tabel | Isi | Batasan dan indeks |
|---|---|---|
| `journal_entries` | `id`, `period`, `posted_on`, `memo`, `created_at` | `period` dan `posted_on` CHECK format ISO, index `period` |
| `journal_lines` | `id`, `entry_id`, `account`, `debit_minor`, `credit_minor` | FK ke `journal_entries` ON DELETE CASCADE, CHECK nonzero dan tidak debit serta kredit sekaligus, index `entry_id` |
| `audit_events` | `id`, `who`, `what`, `before_json`, `after_json`, `request_id`, `created_at` | Index `request_id` dan `created_at` |
| `schema_migrations` | `version`, `applied_at` | Dikelola runner, bukan domain Keuangan |

Uang memakai `INTEGER` satuan minor. Waktu memakai teks ISO-8601 UTC karena SQLite tidak punya tipe timestamp; bila berpindah ke PostgreSQL, kolom ini diganti `TIMESTAMPTZ` lewat migrasi baru. Baris jurnal ternormalisasi, bukan disimpan sebagai JSON.

### Menjalankan migrasi

`migrations/0001_init.up.sql` dan `.down.sql` berisi DDL. `migrations/0002_seed_demo.up.sql` dan `.down.sql` berisi DML. Jalankan `uv run python -m shared.migrate up`, `status`, atau `down 0002_seed_demo`. File yang sudah dipakai tidak diedit; perubahan berikut dibuat sebagai versi baru. Database lokal dari sesi sebelum migrasi bersifat disposable dan dihapus sekali, setelah itu skema tidak diubah langsung.

## 2. Permukaan yang ditambahkan

| Permukaan | Fungsi |
|---|---|
| `GET /` | Menyajikan `dashboard/index.html`, tanpa auth |
| `POST /oauth/token` dengan `fin-demo` / `demo` | Token demo untuk dashboard |
| `GET /v1/dashboard?period=2026-11&as_of=2026-12-31&limit=20` | `source`, `journal`, `audit`, `profit_loss`, `balance_sheet` dari SQLite, butuh Bearer token |

`GET /v1/dashboard` adalah endpoint tambahan mockup dan belum tercantum di `../proposal-divisi/API-CONTRACT.md` maupun matriks endpoint. Dokumen ini menjadi sinkronisasi perubahan. Jika endpoint dipakai sebagai kontrak final, kontrak dan matriks wajib diperbarui pada commit yang sama. Endpoint `GET /v1/reports/*` yang lama tidak diubah dan masih membaca state proses.

## 3. Isi dan keputusan tampilan

Satu halaman dengan login demo, filter periode, tanggal sampai, dan batas *audit log*. Ringkasan laba rugi, total aset, dan status neraca berada di atas panel jurnal dan *audit log*. Tidak ada tombol mutasi uang, form invoice, atau data rekaan untuk field yang belum tersedia dari mitra.

- Kosong, memuat, dan galat adalah tiga kondisi yang diuji. Galat menampilkan kode dan `request_id` dari bentuk error standar.
- Mode antislop: DURING. Karena belum ada `DESIGN.md`, hasil diberi label *draft without direction* dengan dial ENERGY 1, RHYTHM 1, MOTION 1.
- Garis tipis antarbaris dan angka `tabular-nums` memakai bentuk buku besar, karena isi panel memang jurnal. Warna netral ditambah satu aksen hijau untuk tombol dan pelaku perubahan. Tanpa ikon, gradien, bayangan tebal, atau animasi.
- Kontras teks terukur: ink atas kertas `14.77:1`, muted atas putih `6.40:1`, putih atas aksen `6.41:1`, error atas kertas `6.82:1`.

## 4. Usulan request ke divisi lain

Kebutuhan ini sudah dipenuhi oleh mock lokal untuk keperluan demo, tetapi belum oleh integrasi sungguhan:

| Mitra | Data yang diminta | Dipakai untuk |
|---|---|---|
| CRM | `sales_order_id`, `customer_id` dengan status `SHIPPED`, `credit_limit_minor`, termin, `complaint_id` | Cek exposure, penerbitan invoice, *credit note* |
| SCM | `po_code`, *goods receipt*, lot, `MaterialConsumption`, biaya produksi per order | Three-way match, utang vendor, pelepasan anggaran |
| HRM | `BudgetReservation`, `PayrollAccrual`, `run_id`, headcount per cost center | Jurnal beban dan utang gaji, alokasi cost center |

Format yang disepakati: `amount_minor` integer, `currency` `IDR`, UTC ISO-8601, header `Idempotency-Key` untuk mutasi uang, dan `X-Request-ID` yang diteruskan ke *audit log*. Field di luar daftar ini tidak ditambahkan di mockup.

## 5. Verifikasi yang dijalankan

- `uv run python examples/period_reports_demo.py`: `TEST DONE`.
- `uv run python examples/migration_demo.py`: `TEST DONE`, membuktikan `up` dua versi, jumlah baris, dan `down` dua versi pada database sementara.
- `GET /`: `200 text/html; charset=utf-8`, berisi `<h1>Dashboard Keuangan`.
- `GET /v1/dashboard` dengan token: `200`, `source=sqlite-migrations`, 20 entri jurnal, 5 event audit terbaru, `profit_minor=-83937682`, `balanced=True`. Tanpa token: `401`.
- Browser WebKit: login memuat 20 entri jurnal dan 20 event audit; filter periode tanpa data menampilkan "Tidak ada jurnal pada periode ini."; submit sebelum login menampilkan "Masuk lebih dulu untuk mendapat token demo."; client salah menampilkan `UNAUTHORIZED` beserta `request_id`; Tab berhenti di input dengan outline 3 px; lebar 390 px tidak menimbulkan overflow; 0 error konsol.
- Angka laba rugi di atas muncul setelah demo dijalankan, karena entri demo ikut tersimpan di SQLite. Database yang dihapus dibuat ulang oleh `migrate up` beserta seed.

## 6. Di luar scope

PostgreSQL, autentikasi sungguhan, panel *aging* dan sisa anggaran, endpoint invoice baru, serta perubahan perilaku empat skrip `examples/` tidak masuk mockup ini.

## 7. Struktur kode

Dashboard berada di `src/features/dashboard/`: `repository.py` untuk akses SQLite, `static/index.html` untuk UI, dan `__init__.py` untuk ekspor publik beserta lokasi halaman. Server yang menyajikan keduanya ada di `src/app/server.py`; runner migrasi dan aturan jurnal bersama ada di `src/shared/`. `migrations/` tetap global. Perubahan lanjut menambah `api.py` bila handler dashboard dipecah dari server pusat.
