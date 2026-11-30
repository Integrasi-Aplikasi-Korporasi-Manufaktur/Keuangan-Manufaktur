# Bahasa visual dashboard: rail putih, palet vivid korporat, foto manufaktur

Status: diterima 2026-11-30.

Dashboard lama memakai kanvas krem `#F7F2E8`, serif Charter, aksen teal tua, dan `@media (prefers-color-scheme: dark)` yang membalik seluruh halaman menjadi `#16130F`. Kontras teksnya lolos AA (ink 15,53:1, muted 5,36:1), jadi masalahnya bukan keterbacaan: palet itu membaca sebagai laporan cetak, dan mode gelap otomatis membuat dashboard "mostly gelap" di mesin yang memakai dark mode. Dua referensi yang ditelusuri (AdminLTE 4 Vue/Nuxt dan Apex Dashboard) sama-sama memakai kanvas terang dengan sidebar gelap, empat kartu KPI berwarna penuh, dan aksen jenuh; polanya adalah template admin generik, bukan identitas PT Panata Jaya Mandiri.

Keputusan diambil setelah membandingkan palet referensi Lector (magenta `#F04686`, ungu `#8A5FBF`, cyan `#60A0E0`, oranye `#FFB030`) dengan adaptasi yang mempertahankan energinya. Palet referensi ditolak sebagai default karena teks putih di magenta hanya 3,54:1, di cyan 2,76:1, dan di oranye 1,83:1 — ketiganya gagal WCAG AA untuk teks normal.

## Keputusan

- **Kerangka**: rail putih 240px di kiri berisi mark gear, wordmark "Panata Jaya · Divisi Keuangan", enam tautan jangkar (Ringkasan, Piutang, Utang, Pembayaran, Jurnal, Audit log), dan tombol Keluar. Top bar 56px berisi nama perusahaan dan sesi. Di bawah 960px rail menjadi strip horizontal; tidak ada drawer atau JavaScript navigasi.
- **Tema**: terang saja. `color-scheme: light`; blok `prefers-color-scheme: dark` dihapus. Tidak ada toggle.
- **Palet**: kanvas `#F3F6FA`, permukaan `#FFFFFF`, ink `#0F1F2E`, muted `#52657A`, border dekoratif `#DCE5EE`, border kontrol `#7D93AA`, primary `#2563EB`, accent fill `#F97316`, accent mark `#EA580C`, chrome/tabel `#14263B`, success `#157347`, warning `#B45309`, danger `#B42318`. Biru hanya untuk aksi dan tautan; oranye hanya sebagai fill dengan teks navy; navy untuk chrome dan header tabel; hijau/merah hanya status. Tiga keluarga warna, bukan lima.
- **Tipografi**: IBM Plex Sans 400/500/600, self-host WOFF2 latin, `font-variant-numeric: tabular-nums` untuk uang. Mono sistem hanya untuk `request_id`.
- **Gambar**: foto lini perakitan otomotif sebagai band identitas, foto throttle body pada panel login, dan mark gear digambar SVG. Dua foto dikirim sebagai WebP; tidak ada JPEG/PNG di bundel foto. Keduanya foto pihak ketiga berlisensi CC; kredit dan tautan sumber ada di footer. Foto tidak boleh diklaim sebagai aset PT Panata Jaya Mandiri.
- **Hierarki**: pertanyaan layar adalah "apakah buku periode ini seimbang, berapa labanya, dan apa yang belum tertagih atau terbayar". Laba bersih menjadi angka terbesar, status neraca menjadi badge teks (bukan warna saja), tiga angka persamaan dalam satu baris fakta, satu baris metrik posisi, lalu panel piutang, utang vendor, pembayaran menunggu, jurnal, dan audit. Tidak ada grafik: agregat tidak membentuk seri yang menjawab pertanyaan.
- **Komponen**: prinsip shadcn dipakai tanpa memasang Tailwind atau shadcn-vue — token semantik, satu skala radius (6/10/14px), tinggi kontrol 40px (44px pada ≤960px), kelas `.btn`, `.card`, `.badge`, `.table`. Tidak ada dependency frontend baru.
- **Kontras**: teks minimal 4,5:1; batas kontrol minimal 3:1; fokus 2px `#2563EB` dengan offset 2px. Status tidak boleh dibedakan hanya lewat warna.
- **Gerak**: transisi 120–160ms pada hover/focus dan kemunculan panel; tanpa loop, pulse, atau animasi yang berjalan sendiri. `prefers-reduced-motion` mematikan transisi.

## Alternatif yang ditolak

| Alternatif | Alasan ditolak |
|---|---|
| Palet Lector apa adanya | Lima hue berebut peran, gradien magenta→ungu, teks putih di oranye/cyan/magenta gagal AA (1,83–3,54:1). Pola template SaaS, bukan korporat manufaktur. |
| Rail navy 240px seperti AdminLTE/Apex | Mengembalikan massa gelap yang dikeluhkan; rail putih mempertahankan struktur referensi tanpa 17% layar gelap. |
| Auto dark mode atau toggle | Menambah dua set token dan satu state persisten untuk kebutuhan yang tidak diminta; dark mode otomatis adalah penyebab keluhan awal. |
| Empat kartu KPI berwarna penuh | Menyamakan bobot laba, pendapatan, aset, dan status neraca; angka pendukung dipindah ke satu baris fakta. |
| Grafik area/donut | Tidak ada deret waktu di response; donut aset vs liabilitas+ekuitas tautologis. |
| Tailwind + shadcn-vue + reka-ui | Satu layar, `web/package.json` hanya berisi Vue; migrasi build dan dependency baru tidak sepadan. Prinsipnya dicatat di `web/DESIGN.md`. |
| Foto sebagai background seluruh halaman | Mengganggu keterbacaan tabel uang; foto dibatasi ke band dan panel login. |

## Konsekuensi

- Pengguna dengan preferensi OS gelap tetap mendapat UI terang. Ini disengaja.
- `web/DESIGN.md` menjadi sumber token dan aturan visual; `AGENTS.md` merujuk ke sana. Perubahan token harus lewat dokumen itu dan ADR ini.
- Dua aset biner baru: font OFL (IBM Plex) dan dua foto CC BY. Kredit wajib dipertahankan di footer; menghapusnya melanggar lisensi.
- Label e2e yang sudah ada (`Secret`, `Masuk`, `Laba bersih`, `Periode`, `Limit audit`, `Terapkan`, `Belum ada data`, `Keluar`) dipertahankan agar test tidak berubah.
- ADR ini hanya mengatur bahasa visual; endpoint, kontrak mitra, dan seed database diatur oleh kontrak API dan revisi Alembic terpisah.
