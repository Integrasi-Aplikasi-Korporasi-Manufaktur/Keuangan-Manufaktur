# Pemisahan jurnal accrual gaji dan pembayaran

Rekap payroll dari HRM diposting sebagai `PayrollAccrual` saat diterima: beban tenaga kerja per cost center dengan lawan utang gaji. Pembayaran kemudian memposting pelunasan utang gaji ke kas. Periode gaji dan tanggal bayar berbeda, jadi jurnal tunggal saat bayar menghilangkan jejak utang dan alokasi cost center pada saat beban terjadi. Alternatif yang ditolak: satu jurnal langsung saat pembayaran.

Catatan struktur 2026-11-26: ADR ini tetap di `docs/adr/` karena bersifat lintas fitur. Implementasi lanjutan mengikuti struktur feature-based di `AGENTS.md` bagian "Struktur proyek".
