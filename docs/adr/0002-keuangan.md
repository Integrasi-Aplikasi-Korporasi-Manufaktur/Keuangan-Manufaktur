# Proposal Divisi Keuangan

Keuangan memegang uang untuk simulasi PT Panata Jaya Mandiri: anggaran, utang vendor, piutang, pembayaran, dan jurnal. SCM, CRM, dan HRM tetap menjadi sumber kebenaran domainnya masing-masing. Alasan jurnal payroll ada di [0001](./0001-payroll-accrual-and-payment-journals.md).

## Keputusan

- **Anggaran**: `BudgetReservation` dari HRM menahan komitmen gaji per cost center dan periode. Sisa kurang → `422 BUDGET_INSUFFICIENT`, tanpa reservasi sebagian. Reservasi dilepaskan saat `PayrollAccrual` diposting, bukan dipotong dua kali. Nominal masih provisional sampai sinkron dengan HRM.
- **Payroll**: rekap per karyawan, cost center, dan komponen (pokok, tunjangan, lembur, komisi, potongan) plus total. Selisih total → `422 PAYROLL_TOTAL_MISMATCH`. Jurnal dua tahap: beban tenaga kerja per cost center lawan utang gaji saat rekap diterima, lalu pelunasan utang gaji ke kas saat bayar. Status hanya `POSTED` → `PAID`; gagal bayar tetap `POSTED` dengan `PaymentStatus` `FAILED`.
- **Pembayaran**: satu mekanisme untuk keluar (vendor, payroll) dan masuk (customer). `Idempotency-Key` deterministik dari referensi bisnis; key sama + payload beda → `409`. Callback gagal masuk antrean retry dengan key sama.
- **AP (SCM)**: utang vendor diakui saat invoice lolos *three-way match* kuantitas dan harga secara persis; selisih → `422`. Invoice dibayar penuh per invoice. HPP dicatat saat biaya produksi per order dipakai, bukan saat pencocokan invoice.
- **AR (CRM)**: invoice dibuat saat sales order berstatus `SHIPPED`. Jatuh tempo = tanggal invoice + termin dari sales order. Pembayaran sebagian mengurangi invoice terutama berdasarkan jatuh tempo. Bucket `0–30`, `31–60`, `61–90`, `>90` dihitung dari jatuh tempo. Status internal `ISSUED`, `PARTIALLY_PAID`, `PAID`; boundary callback `UNPAID`, `PARTIAL`, `PAID`; `OVERDUE` dihitung saat dibaca. CRM menerima ringkasan per customer per bucket.
- **Aturan lintas**: uang `amount_minor` + `IDR`; `X-Request-ID`; error envelope tunggal; *audit log* append-only tanpa token.

## Belum diputus

Format `payroll_run_id` dan `period`, deployment, data contoh, dan konfirmasi nominal reservasi dengan HRM masih terbuka.

## Catatan koreksi 2026-11-24

Pemicu invoice AR dikoreksi menjadi status `SHIPPED`. `PARTIALLY_PAID` adalah status internal; boundary callback memakai `PARTIAL`. Klaim bahwa kontrak dan endpoint `/v1` belum diputus dihapus; format `payroll_run_id` dan `period` masih terbuka. Alur tetap asumsi simulasi praktikum.

Catatan struktur 2026-11-26: ADR ini tetap di `docs/adr/` karena bersifat lintas fitur. Implementasi lanjutan mengikuti struktur feature-based di `AGENTS.md` bagian "Struktur proyek".

Catatan 2026-11-29: butir deployment yang terbuka ditutup oleh [ADR 0006](./0006-stack-postgres-fastapi-vue.md); stack dan jangkauan jaringan demo diputuskan di sana.
