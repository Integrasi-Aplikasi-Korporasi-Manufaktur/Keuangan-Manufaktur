# Keuangan Manufaktur

Modul keuangan dalam simulasi integrasi empat sistem di PT. Panata Jaya Mandiri. Istilah di sini dipakai bersama oleh kontrak API dan laporan.

## Istilah

**BudgetReservation**:
Komitmen anggaran gaji yang disetujui Keuangan sebelum rekrutmen dimulai dan dilepas saat `PayrollAccrual` diposting.
_Avoid_: persetujuan anggaran, approval anggaran

**BudgetPeriod**:
Pagu anggaran satu cost center pada satu `period` (`YYYY-MM`); sisa = pagu − reservasi yang belum dirilis (`released_at IS NULL`), dan reservasi yang sudah rilis tidak mengurangi sisa.
_Avoid_: anggaran tahunan, budget global

**MaterialBudgetReservation**:
Komitmen anggaran bahan baku yang dibentuk saat PO dibuat dan dilepas saat utang vendor diakui.
_Avoid_: anggaran pembelian, budget PO

**PayrollAccrual**:
Beban gaji yang dicatat pada periode payroll sebelum pembayaran dilakukan.
_Avoid_: rekap payroll, gaji dibayar

**CustomerAdvance**:
Uang muka customer yang diterima sebelum barang dikirim dan diperlakukan sebagai liabilitas sampai dipotong dari invoice.
_Avoid_: DP sebagai pendapatan, uang muka dibayar

**CreditNote**:
Dokumen yang mengurangi piutang customer karena komplain kualitas yang disetujui.
_Avoid_: refund, pengembalian dana

**VendorDebitNote**:
Klaim Keuangan kepada supplier atas bahan cacat yang terdeteksi melalui lot produksi.
_Avoid_: komplain supplier, tagihan balik

**MaterialConsumption**:
Peristiwa penarikan bahan oleh produksi yang menjadi titik pengakuan utang dan HPP untuk stok konsinyasi.
_Avoid_: pemakaian gudang, GR konsinyasi

**ConsignmentStock**:
Stok yang berada di gudang SCM tetapi kepemilikan dan utangnya baru berpindah saat dikonsumsi.
_Avoid_: stok titipan dibayar, stok gratis

**Lot**:
Penanda batch bahan dan barang jadi yang menghubungkan `goods receipt`, produksi, invoice, dan klaim garansi.
_Avoid_: batch number, nomor seri

**PaymentStatus**:
Status pembayaran kanonik yang dibawa callback Keuangan ke HRM, CRM, dan SCM.
_Avoid_: status gaji, status transfer

**OrderStatus**:
Status boundary sales order yang dipakai kontrak integrasi, berbeda dengan status internal CRM.
_Avoid_: status internal sales order

**PeriodClose**:
Penutupan buku bulanan yang mengunci mutasi uang pada periode tersebut setelah tanggal 5 bulan berikutnya.
_Avoid_: tutup bulan, finalize bulan

**ThreeWayMatch**:
Pencocokan eksak kuantitas dan harga antara purchase order, *goods receipt*, dan tagihan supplier.
_Avoid_: rekonsiliasi supplier, pencocokan invoice

## Struktur dan istilah

`GLOSSARY.md` tetap di akar repo walaupun kode bergerak ke pola feature-based di `src/features/` (lihat `AGENTS.md` bagian "Struktur proyek"). Istilah di sini lintas fitur; nama fitur boleh memakai istilah ini, bukan mengganti definisinya.
