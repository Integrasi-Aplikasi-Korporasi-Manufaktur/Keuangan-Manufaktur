# Usulan mockup dashboard Keuangan

Status: usulan, belum diimplementasi. Tanggal: 2026-11-26.

## 1. Permintaan

Satu halaman mockup dashboard yang menampilkan bukti kerja Keuangan yang sudah bisa diverifikasi sekarang: jurnal dan *audit log*. Endpoint invoice sungguhan masih menunggu perbaikan di divisi lain, tetapi ini tidak memblokir mockup. `src/keuangan_manufaktur/mock_api.py` sudah menyajikan `POST /v1/invoices`, `POST /v1/credit-checks`, `POST /v1/credit-notes`, `POST /v1/payments`, dan empat `GET /v1/reports/*` dengan state in-memory. Yang belum ada di `../proposal-divisi/API-CONTRACT.md` maupun di server mock adalah endpoint baca untuk jurnal dan *audit log*.

## 2. Sumber data yang sudah ada

| Sumber | Isi | Pemakaian di dashboard |
|---|---|---|
| `mock_api.py`, `STATE["journal"]` | Saldo awal 2026-01: Kas `200000000`, Persediaan `100000000`, Ekuitas `300000000` (satuan minor); entri berikutnya dari *payment*, *credit note*, vendor, payroll, dan produksi | Daftar jurnal periode berjalan, total debit dan kredit |
| `mock_api.py`, `STATE["audit"]` | `who`, `what`, `before`, `after`, `request_id`; append-only, tanpa token | Daftar perubahan saldo/status terbaru |
| `GET /v1/reports/profit-loss`, `balance-sheet`, `aging`, `budget` | Sudah tercantum di `API-CONTRACT.md` bagian endpoint GET | Ringkasan laba rugi, neraca, *aging*, sisa anggaran |
| `mock_api.py`, `STATE["budgets"]` | `WH-01` `300000000`, `PRD-01` `200000000` | Sisa anggaran per cost center |
| `journal.py` | `net_balances`, `profit_loss`, `balance_sheet`, `aging`, `close_date` | Perhitungan turunan, fungsi murni tanpa I/O |
| `HASIL-DISKUSI-FINAL.md` §3.5 | Tutup buku tanggal 5 bulan berikutnya | Penanda periode terkunci, misalnya November 2026 terkunci mulai 2026-12-05 |

Angka di atas berasal dari fixture simulasi repositori, bukan data PT Panata Jaya Mandiri yang sesungguhnya.

## 3. Keputusan yang diusulkan

1. **Satu halaman statis, tanpa endpoint baru.** Halaman dibangun dari data yang dihasilkan empat skrip di `examples/` dan modul `journal.py`, lalu diberi label `simulasi` pada setiap angka. Menambah `GET /v1/journal` dan `GET /v1/audit-log` berarti mengubah kontrak, jadi tidak dimasukkan ke usulan ini. Jika nanti diperlukan, perubahan kontrak dan matriks endpoint wajib masuk commit yang sama.
2. **Dua panel utama.** Panel jurnal menampilkan tanggal, memo, akun, debit, kredit, dan status periode. Panel *audit log* menampilkan `who`, `what`, `before`, `after`, dan `request_id`, diurutkan dari entri terbaru. Ringkasan laporan menjadi satu baris di bawah panel, bukan halaman terpisah.
3. **Tidak ada tombol mutasi uang.** Panel invoice bersifat baca saja dan menampilkan status dari state mock. Form penerbitan invoice, cek limit, dan pembayaran tidak ditaruh di dashboard sampai kontrak mitra final. Tempat yang belum ada datanya diberi label `menunggu payload CRM`, bukan angka rekaan.
4. **Tiga kondisi tampilan.** Kosong saat belum ada entri, memuat saat data diambil, dan galat saat permintaan gagal. Galat menampilkan kode dan `request_id` sesuai bentuk error di `AGENTS.md` bagian 2.
5. **Verifikasi sebelum selesai.** Jalankan halaman di browser, buka tiap panel, periksa empty dan error, uji navigasi keyboard, dan periksa lebar phone. Tidak ada klaim siap produksi.
6. **Arahan visual.** Repo ini belum punya `DESIGN.md`. Implementasi UI akan berstatus *draft without direction* dengan dial ENERGY 1, RHYTHM 1, MOTION 1, dan mode antislop ditanyakan sebelum pengerjaan dimulai.

## 4. Usulan request ke divisi lain

Kebutuhan ini sudah dipenuhi oleh mock lokal untuk keperluan demo, tetapi belum oleh integrasi sungguhan:

| Mitra | Data yang diminta | Dipakai untuk |
|---|---|---|
| CRM | `sales_order_id`, `customer_id` dengan status `SHIPPED`, `credit_limit_minor`, termin, `complaint_id` | Cek exposure, penerbitan invoice, *credit note* |
| SCM | `po_code`, *goods receipt*, lot, `MaterialConsumption`, biaya produksi per order | Three-way match, utang vendor, pelepasan anggaran |
| HRM | `BudgetReservation`, `PayrollAccrual`, `run_id`, headcount per cost center | Jurnal beban dan utang gaji, alokasi cost center |

Format yang disepakati: `amount_minor` integer, `currency` `IDR`, UTC ISO-8601, header `Idempotency-Key` untuk mutasi uang, dan `X-Request-ID` yang diteruskan ke *audit log*. Field di luar daftar ini tidak ditambahkan di mockup.

## 5. Yang tidak masuk usulan

- Tidak menambah dependency, database, autentikasi sungguhan, atau endpoint baru.
- Tidak mengubah perilaku empat skrip `examples/` dan endpoint yang sudah ada.
- Tidak menyentuh perubahan tracked pada `AGENTS.md` dan `README.md` yang masih menjadi pekerjaan terpisah.

## 6. Rencana pengerjaan setelah disetujui

1. Tentukan mode antislop dan setujui sumber data di atas. Verifikasi: daftar panel dan angka tidak ada yang tanpa sumber.
2. Bangun satu berkas HTML statis yang memakai hasil `examples/period_reports_demo.py` sebagai fixture. Verifikasi: empat skrip demo tetap lolos assertion.
3. Uji halaman di browser pada lebar desktop dan phone, termasuk empty, memuat, galat, dan keyboard. Verifikasi: setiap elemen interaktif punya perilaku nyata.
4. Sinkronkan README dan `AGENTS.md` dengan berkas baru pada commit yang sama bila status repo berubah.
