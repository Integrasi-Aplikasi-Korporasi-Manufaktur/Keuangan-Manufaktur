# Kepemilikan data dan gelombang persistensi

Status: diterima 2026-11-29, belum diimplementasi.

Server prototipe menyimpan 16 koleksi transaksi di `STATE` dan hanya mempersistenkan jurnal serta *audit log* ke SQLite. Target aplikasi nyata membuat semua state itu hilang saat restart kecuali dipetakan ke tabel. Urutan pemetaan tidak boleh sembarang: data yang menjadi sumber kebenaran Keuangan dan data yang merupakan cermin mitra punya konsekuensi berbeda saat hilang.

## Keputusan

Tiga kelas data:

- **Milik Keuangan** — sumber kebenaran, wajib persisten: invoice, payment, `CustomerAdvance`, `CreditNote`, vendor bill (AP), `BudgetReservation`, jurnal, *audit log*, *idempotency key*, period close, dan `api_clients`.
- **Cermin mitra** — salinan data yang dimiliki divisi lain, disimpan untuk three-way match dan rekonsiliasi, tetapi dapat dibangun ulang dari pengirimnya: purchase order, *goods receipt*, `MaterialConsumption`, production cost, `PayrollAccrual`, `VendorDebitNote`.
- **Turunan** — tidak pernah disimpan: laba rugi, neraca, *aging*, sisa anggaran. Semuanya dihitung dari jurnal atau tabel sumber saat dibaca.

Gelombang 1 (sebelum demo uang end-to-end): `journal_entries`, `journal_lines`, `audit_events`, `idempotency_keys`, `invoices`, `invoice_lines`, `payments`, `customer_advances`, `credit_notes`, `vendor_bills`, `budget_reservations` (menampung `BudgetReservation` dan `MaterialBudgetReservation`, dibedakan kolom `kind`), `period_closes`, `api_clients`.

Gelombang 2 (sebelum demo integrasi penuh): `purchase_orders`, `goods_receipts`, `material_consumptions`, `production_costs`, `payroll_accruals`, `vendor_debit_notes`.

Aturan yang berlaku sejak gelombang 1:

- `idempotency_keys` memakai unique index pada `(client_id, key)` dan menyimpan response asli. Tanpa ini, restart di tengah demo membuat `POST /v1/payments` yang sama dieksekusi dua kali.
- Tabel cermin mitra memakai *business key* unik dari mitra (`po_code`, `goods_receipt_no`, dst.) agar pengiriman ulang bersifat idempoten, bukan duplikat.
- *Audit log* tetap append-only dan tidak menyimpan token.

## Alternatif yang ditolak

| Alternatif | Alasan ditolak |
|---|---|
| Semua tabel sekaligus | Skema mitra masih terbuka — nominal `MaterialBudgetReservation`, format `period`/`payroll_run_id` belum final — sehingga tabel cermin akan berubah tepat saat gelombang 1 seharusnya stabil. Ini juga menunda demo uang end-to-end di belakang pekerjaan yang tidak dinilai. |
| Hanya milik Keuangan, selamanya | Restart menghapus PO, *goods receipt*, konsumsi bahan, biaya produksi, dan payroll accrual. Three-way match dan status payroll tidak dapat dilanjutkan tanpa mitra mengirim ulang, dan itu tidak dijamin saat demo. |
| Menyimpan laporan turunan | Dua sumber kebenaran untuk angka yang sama; laporan bisa menyimpang dari jurnal. Perhitungan dari jurnal cukup cepat untuk volume simulasi. |
| Menyimpan idempotency di memori | Kegagalan paling mahal dan paling mudah terlewat: mutasi uang berulang setelah restart. |

## Konsekuensi

- Setelah gelombang 1, alur uang aman terhadap restart; cermin mitra masih hilang sampai gelombang 2, jadi demo integrasi penuh harus dijadwalkan setelah gelombang 2.
- Setiap endpoint yang menulis tabel gelombang 1 wajib berjalan dalam satu transaksi database bersama baris idempotency-nya.
- Seed demo dipisah dari DDL, mengikuti aturan migrasi yang sudah ada: revisi Alembic untuk skema, revisi terpisah untuk data contoh.
- Menambah kolom ke tabel cermin saat kontrak mitra berubah adalah migrasi baru, bukan edit revisi lama.
