# Bahasa visual dashboard Keuangan

Kontrak visual untuk `web/`. Sumber keputusan: [ADR 0008](../docs/adr/0008-bahasa-visual-dashboard.md) (token, tipografi) dan [ADR 0009](../docs/adr/0009-struktur-menu-dan-persetujuan.md) (menu, kepala halaman, persetujuan). Ubah token di sini dan di `src/style.css` pada commit yang sama.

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
| accent | `#F97316` | badge jumlah menu Persetujuan, batang umur 31–60; teks navy, jangan teks putih |
| accent-strong | `#EA580C` | teks aksen lama; 3,56:1 di putih |
| navy | `#14263B` | label mitra, panel login |
| success / bg | `#157347` / `#E7F5EC` | neraca seimbang |
| warning / bg | `#B45309` / `#FEF3E2` | status menunggu |
| danger / bg | `#B42318` / `#FDECEC` | galat, neraca tidak seimbang |

Logo: `src/assets/img/pjm-mark.webp` (mark PJM tanpa teks, dipotong dari `pjm.webp`) dipakai di rail 84px dan halaman login 120px, dengan teks **Panata Jaya Mandiri** dan *Divisi Keuangan* di bawahnya agar terbaca; rail tidak lagi menampilkan mark gear SVG.

Radius: `6px` kontrol kecil, `10px` kartu, `14px` panel besar. Tanpa shadow di elemen diam. Tanpa gradien kecuali scrim foto. Tanpa emoji.

## Tipografi

IBM Plex Sans 400/500/600 (self-host, `src/assets/fonts/`). Dipilih karena karakter teknik-korporat dan angka tabularnya, bukan karena menjadi sans default. Angka uang memakai `font-variant-numeric: tabular-nums`. Mono hanya untuk `request_id`. Tidak ada label uppercase ber-tracking; hierarki dari ukuran dan bobot.

## Komponen

- `.btn` primer: fill `primary`, teks putih, tinggi 40px (44px pada ≤960px), radius 6px. `.btn.ghost`: surface + border. `.btn.danger` hanya untuk mengirim penolakan. `.btn.small` 34px di dalam panel.
- `.card`, `.panel`, `.kpi`, `.stats`: surface, border 1px, radius 10px, tanpa shadow.
- `.badge`: pil 12px berlabel Indonesia dengan nada `success`/`warning`/`danger`/netral (`StatusBadge.vue`, peta di `src/status.ts`). Kode asli di `title`.
- Tabel: satu gaya header terang (`canvas`, teks `muted`). Angka rata kanan, `tabular-nums`. Nol di tabel piutang ditulis `–`.
- `.tabs` (`TabBar.vue`) untuk Jurnal/Audit dan Menunggu/Riwayat; tab aktif bergaris bawah `primary`.
- `.toolbar` (`QueryFilters.vue`): filter sebaris tanpa kartu, tombol Reset muncul bila filter aktif.
- State wajib: hover, focus-visible, disabled, loading, kosong, galat. Empty state menyebut sebab dan langkah berikutnya.
- Kepala halaman: `h1` 24px dan satu kalimat isi halaman dari `meta.description` di `router.ts`. Tidak ada band foto.
- Halaman: `/ringkasan` (kartu posisi, laba rugi, neraca, DP pelanggan, nota kredit/debit, HPP produksi, Perlu tindakan), `/persetujuan` (permintaan mitra dan pembayaran maker-checker), `/piutang` (batang umur + tabel pelanggan), `/utang` (tagihan vendor + umur tagihan + pembayaran menunggu), `/anggaran` (track pagu per cost center dan periode, daftar reservasi aktif, payroll berkomponen gross/PPh 21/BPJS), `/jurnal` (tab Jurnal dan Audit log), `/integrasi/{crm,hrm,scm}` (kartu status mitra, arah data, tabel).
- Anggaran selalu per `(cost_center, period)`: `budget_periods` mengirim pagu, terikat, rilis, dan sisa; `budget_reservations` mengirim referensi, sumber (`SALARY` dari HRM, `MATERIAL` dari SCM) dan status rilis. Sisa = pagu − reservasi aktif; reservasi rilis tidak mengurangi sisa. Angka payroll memakai `gross_minor`, `pph21_minor`, `bpjs_minor`, dan `paid_*`; utang PPh 21/BPJS dihitung dari selisihnya.
- Track pagu (`.track`) menggantikan meter proporsi relatif; angka track selalu terhadap pagu barisnya sendiri dan disembunyikan di ≤720px.
- Tabel panjang memakai `.pager`: 20 baris per halaman, hanya muncul bila lebih dari satu halaman. Tabel integrasi menandai sumber dengan `.origin` (`Live dari CRM/HRM/SCM` atau `Tersimpan di Keuangan`); mitra offline tampil sebagai `.offline` (warning), bukan blok merah.
- Mobile ≤720px: kolom PO dan kolom proporsi anggaran disembunyikan; tabel lain memakai `.table-wrap` yang dapat digeser horizontal. Kartu dan legenda menjadi dua kolom atau satu kolom.

## Gambar dan lisensi

- `src/assets/img/parts.webp` — "Car engine part shows details of throttle body…" oleh Shixart1985, CC BY 2.0, Wikimedia Commons. WebP 1280×853.
- Kredit dan tautan sumber wajib tampil di footer halaman login. Foto adalah ilustrasi, bukan aset PT. Panata Jaya Mandiri.
- Font IBM Plex Sans: SIL Open Font License 1.1, https://github.com/IBM/plex.

## Prinsip shadcn yang dipakai tanpa dependency

Token semantik (bukan nilai mentah di komponen), satu skala radius, tinggi kontrol seragam, variant tombol/badge, komposisi kartu yang lengkap (judul, isi, aksi), dan state validasi. Tidak ada Tailwind, `reka-ui`, atau `class-variance-authority` di proyek ini.
