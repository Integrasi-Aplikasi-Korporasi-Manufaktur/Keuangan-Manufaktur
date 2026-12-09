# Bahasa visual dashboard Keuangan

Kontrak visual untuk `web/`. Sumber keputusan: [ADR 0008](../docs/adr/0008-bahasa-visual-dashboard.md). Ubah token di sini dan di `src/style.css` pada commit yang sama.

## Token

| Peran | Nilai | Aturan pakai |
|---|---|---|
| canvas | `#F3F6FA` | latar halaman |
| surface | `#FFFFFF` | rail, top bar, kartu, tabel |
| ink | `#0F1F2E` | teks utama, angka |
| muted | `#52657A` | label sekunder, keterangan |
| border | `#DCE5EE` | pemisah dekoratif, garis tabel |
| control | `#7D93AA` | batas input/select (3:1) |
| primary | `#2563EB` | aksi, tautan, fokus |
| primary-hover | `#1D4ED8` | hover aksi |
| accent | `#F97316` | fill penanda manufaktur; teks navy, jangan teks putih |
| accent-strong | `#EA580C` | mark gear; 3,56:1 di putih |
| navy | `#14263B` | header tabel, band, panel login |
| success / bg | `#157347` / `#E7F5EC` | neraca seimbang |
| warning / bg | `#B45309` / `#FEF3E2` | status menunggu |
| danger / bg | `#B42318` / `#FDECEC` | galat, neraca tidak seimbang |

Radius: `6px` kontrol kecil, `10px` kartu, `14px` panel besar. Tanpa shadow di elemen diam. Tanpa gradien kecuali scrim foto. Tanpa emoji.

## Tipografi

IBM Plex Sans 400/500/600 (self-host, `src/assets/fonts/`). Dipilih karena karakter teknik-korporat dan angka tabularnya, bukan karena menjadi sans default. Angka uang memakai `font-variant-numeric: tabular-nums`. Mono hanya untuk `request_id`. Tidak ada label uppercase ber-tracking; hierarki dari ukuran dan bobot.

## Komponen

- `.btn` primer: fill `primary`, teks putih, tinggi 40px (44px pada ≤960px), radius 6px. `.btn.ghost`: surface + border.
- `.card`: surface, border 1px, radius 10px, padding 20–24px, tanpa shadow.
- `.badge`: pil 12px dengan teks status; titik hanya menandai state nyata.
- `.table`: header navy `#14263B` teks putih untuk tabel utama; header terang untuk panel sekunder. Angka rata kanan, `tabular-nums`. Baris memakai border 1px.
- State wajib: hover, focus-visible, disabled, loading, kosong, galat. Empty state menyebut sebab dan langkah berikutnya.
- Halaman: `/ringkasan` (laba, persamaan neraca, metrik kas/piutang/utang/anggaran/payroll/periode), `/piutang` (aging + tabel pelanggan), `/utang` (tabel vendor bill), `/pembayaran` (maker-checker), `/anggaran`, `/payroll`, `/jurnal`, `/audit`, dan `/integrasi/{crm,hrm,scm}`.
- Tabel panjang memakai `.pager`: 20 baris per halaman, tombol Sebelumnya/Berikutnya, info rentang. Halaman integrasi menandai sumber tiap tabel dengan `.origin` (`API live` atau `cermin Keuangan`) dan menampilkan error per section, bukan data pengganti.
- Mobile ≤720px: kolom periode jurnal dan kolom PO utang disembunyikan; tabel lain memakai `.table-wrap` yang dapat digeser horizontal. Aging menjadi grid 2×2, metrik menjadi grid otomatis.

## Gambar dan lisensi

- `src/assets/img/factory-line.webp` — "002 Production line – car assembly line in General Motors Manufacturing Poland – Gliwice, Poland" oleh Marek Ślusarczyk (Tupungato), CC BY 3.0, Wikimedia Commons. WebP 1280×853.
- `src/assets/img/parts.webp` — "Car engine part shows details of throttle body…" oleh Shixart1985, CC BY 2.0, Wikimedia Commons. WebP 1280×853.
- Kredit dan tautan sumber wajib tampil di footer. Foto adalah ilustrasi, bukan aset PT Panata Jaya Mandiri.
- Font IBM Plex Sans: SIL Open Font License 1.1, https://github.com/IBM/plex.

## Prinsip shadcn yang dipakai tanpa dependency

Token semantik (bukan nilai mentah di komponen), satu skala radius, tinggi kontrol seragam, variant tombol/badge, komposisi kartu yang lengkap (judul, isi, aksi), dan state validasi. Tidak ada Tailwind, `reka-ui`, atau `class-variance-authority` di proyek ini.
