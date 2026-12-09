# Struktur menu dashboard dan persetujuan manual permintaan mitra

Status: diterima 2026-12-09. Mengganti bagian **Kerangka**, **Gambar**, dan **Hierarki** di [ADR 0008](0008-bahasa-visual-dashboard.md); token warna, tipografi, kontras, dan gerak di ADR 0008 tetap berlaku.

## Masalah

Setelah halaman dipecah per route, dashboard punya sebelas menu. Lima di antaranya hanya berisi satu tabel pendek (Utang, Pembayaran, Anggaran, Payroll, Audit log), tiga halaman Integrasi memakai tata letak yang sama, dan setiap halaman diawali band foto setinggi 150px yang tidak membawa informasi. Ringkasan menampilkan laba periode berjalan sebagai angka terbesar, sehingga di awal bulan layar utama menunjukkan "Rp 0" tanpa penjelasan. Mitra offline tampil sebagai blok merah "ConnectError" yang terbaca seperti aplikasi rusak.

Selain itu, semua permintaan mitra yang membentuk kewajiban uang (invoice, credit note, refund DP, tagihan vendor, debit note, payroll, reservasi anggaran gaji) langsung diposting begitu diterima. Tidak ada titik di mana staf Keuangan memeriksa permintaan sebelum jurnal terbentuk.

## Keputusan

- **Menu**: tujuh menu dalam tiga grup. Ringkasan dan Persetujuan di atas; grup Transaksi berisi Piutang, Utang & pembayaran, Anggaran & payroll; grup Pembukuan berisi Jurnal & audit (dua tab); grup Mitra berisi Integrasi (satu halaman, tiga mitra).
- **Kepala halaman**: judul dan satu kalimat yang menjelaskan isi halaman, tanpa band foto. Foto throttle body tetap di panel login; foto lini perakitan dan kreditnya dihapus dari bundel.
- **Ringkasan**: empat kartu posisi (kas, piutang, utang vendor, anggaran) yang menautkan ke halaman detail, kartu laba rugi dengan petunjuk bila pendapatan periode nol, kartu neraca sebagai persamaan aset = liabilitas + ekuitas, dan daftar **Perlu tindakan** yang diturunkan dari data dashboard dan antrean persetujuan.
- **Grafik**: satu batang komposisi umur piutang dan meter sisa anggaran per cost center. Keduanya distribusi, bukan deret waktu; legenda menulis nominal sehingga warna bukan satu-satunya pembeda.
- **Status**: kode status (`PAID`, `MATCHED`, `UNPAID`, …) tampil sebagai badge berlabel Indonesia dengan nada success/warning/danger; kode asli tetap di atribut `title`.
- **Tabel**: satu gaya header terang untuk semua tabel. Pager hanya muncul bila data lebih dari satu halaman.
- **Integrasi**: kartu status per mitra (Terhubung, Tidak terhubung, Galat, waktu cek), ringkasan arah data dua sisi, lalu tabel mitra terpilih. Mitra offline menampilkan satu kotak peringatan dengan nama variabel `*_BASE_URL`; tabel cermin Keuangan tetap tampil.
- **Persetujuan manual**: tabel `approval_requests` (revisi `0018`) dan fitur `features/approval`. Jenis di `MANUAL_APPROVAL_KINDS` dijawab `202` dengan `approval_id`; argumen posting asli (payload, hash, `Idempotency-Key`, pemohon, request id) disimpan apa adanya. Setujui menjalankan fungsi posting yang sama sehingga hasilnya identik dengan posting langsung, lalu mengantrekan callback `POST /api/v1/external/approvals/{id}` ke mitra pemohon. Tolak wajib alasan dan mengirim callback yang sama. Mitra juga dapat membaca `GET /v1/approvals/{id}`.
- **Pemisahan tugas**: penyetuju permintaan mitra adalah klien dengan `internal:write` (akun Keuangan), pemohonnya klien mitra, sehingga satu akun Keuangan cukup untuk demo. Aturan maker-checker pembayaran (`422 SELF_APPROVAL`) tidak diubah.

## Alternatif yang ditolak

| Alternatif | Alasan ditolak |
|---|---|
| Mempertahankan 11 menu dan hanya merapikan gaya | Masalah utama adalah halaman satu-tabel dan duplikasi tata letak Integrasi, bukan warna. |
| Persetujuan hanya di frontend (menahan tombol) | Mitra memanggil API langsung; gerbang harus di server agar jurnal tidak terbentuk sebelum keputusan. |
| Endpoint baru khusus "permintaan" per jenis | Mitra harus mengganti path; menjawab `202` di path yang sama membuat perubahan mitra terbatas pada penanganan `202` dan satu endpoint callback. |
| Menyalakan persetujuan tanpa saklar | CRM, HRM, dan SCM belum menangani `202`. `MANUAL_APPROVAL_KINDS` memungkinkan demo lintas kelompok tetap berjalan per jenis sampai mitra siap. |
| Menghapus aturan maker-checker agar satu akun bisa menyetujui pembayaran sendiri | Melemahkan kontrol yang sudah dikunci kontrak; permintaan mitra tidak terkena aturan itu karena pemohonnya berbeda. |

## Konsekuensi

- Kontrak berubah untuk tujuh endpoint (kode `202` baru) dan empat endpoint baru `/v1/approvals*`. `tests/test_openapi_contract.py` sudah diperbarui; `../proposal-divisi/API-CONTRACT.md` perlu disinkronkan oleh pemilik repo kontrak.
- CRM, HRM, dan SCM perlu menangani `202` dan menyediakan `POST /api/v1/external/approvals/{approval_id}`. Sampai itu ada, callback keputusan tetap `PENDING` di `callback_attempts` dan dicoba ulang.
- Suite pytest lama berjalan dengan `MANUAL_APPROVAL_KINDS` kosong; `tests/test_approvals.py` menyalakan gerbang per test.
- Label e2e berubah mengikuti menu baru; `web/e2e/dashboard.spec.ts` sudah diperbarui.
