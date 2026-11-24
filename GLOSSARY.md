# Keuangan Manufaktur

Modul keuangan dalam simulasi integrasi empat sistem di PT Panata Jaya Mandiri. Istilah di sini dipakai bersama oleh kontrak API dan laporan.

## Anggaran dan tenaga kerja

**BudgetReservation**:
Komitmen anggaran yang disetujui Keuangan sebelum rekrutmen dimulai.
_Avoid_: persetujuan anggaran, approval anggaran

**PayrollAccrual**:
Beban gaji yang dicatat pada periode payroll sebelum pembayaran dilakukan.
_Avoid_: rekap payroll, gaji dibayar

**PaymentStatus**:
Keadaan pembayaran yang dikembalikan Keuangan kepada sistem pemanggil.
_Avoid_: status gaji, status transfer
