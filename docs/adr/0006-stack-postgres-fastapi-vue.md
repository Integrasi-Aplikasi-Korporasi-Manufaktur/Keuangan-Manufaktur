# Stack final: PostgreSQL, FastAPI, Vue, dan jangkauan jaringan demo

Status: diterima 2026-11-29, diimplementasikan dan cutover selesai 2026-11-29. Menggantikan bagian "Keputusan database" di [`docs/usulan-dashboard-mockup.md`](../usulan-dashboard-mockup.md) dan menutup butir deployment yang terbuka di [ADR 0002](./0002-keuangan.md). Tunnel internet (#21) ditunda; gelombang ini fokus LAN.

Saat keputusan diambil, repo masih prototipe stdlib + SQLite yang hanya mempersistenkan jurnal dan *audit log*. Deliverable bergeser menjadi aplikasi nyata yang dipanggil *live* oleh tiga divisi lain, jadi tiga keputusan yang saling mengunci diambil sekarang: engine database, framework backend/frontend, dan jalur jaringan demo. Mengganti engine setelah 16 koleksi state menjadi tabel jauh lebih mahal daripada memilih sekarang, dan demo *live* tidak bisa bergantung pada loopback.

## Keputusan

- **Database**: PostgreSQL 18 (`postgres:18-alpine`) lewat Docker Compose. Port database tidak dipublish pada Compose produksi; hanya overlay `compose.host.yaml` yang membuka loopback untuk backend host. SQLite dan runner migrasi lama sudah dihapus.
- **Backend**: FastAPI + SQLAlchemy 2.0 + Alembic. `shared/migrate.py` dan pasangan migrasi `.up.sql`/`.down.sql` sudah dihapus; revisi Alembic menjadi satu-satunya jalur perubahan skema.
- **Frontend**: Vue 3 + Vite + TypeScript di `web/`. Hasil build (`web/dist/`) disajikan FastAPI sebagai static; saat pengembangan, Vite mem-proxy `/v1` dan `/oauth` ke API. Tidak ada dua origin di produksi, jadi tidak ada CORS.
- **Auth**: token opaque per divisi, disimpan sebagai hash di tabel `api_clients`, dengan scope per kelompok endpoint. `POST /oauth/token` menukar kredensial demo menjadi token; tidak ada JWT, refresh token, atau klaim kesiapan produksi.
- **Kontrak**: `../proposal-divisi/API-CONTRACT.md` tetap kanonik. `/openapi.json` milik FastAPI adalah artefak mesin, dan satu test paritas memastikan setiap path, method, dan status code di kontrak benar-benar ada.
- **Struktur**: feature-based sesuai `AGENTS.md` — `app/main.py` sebagai komposisi, `features/<slice>/{api,service,repository,models,schemas}.py`, `shared/{db,auth,money,errors,journal}.py`, `migrations/` revisi Alembic, `web/` aplikasi Vue.
- **Jaringan demo**: LAN sebagai jalur utama. Postgres dan API di Docker Compose; Compose hanya mempublish API `8000`, firewall Windows hanya membuka TCP 8000, dan `CRM_BASE_URL`/`SCM_BASE_URL`/`HRM_BASE_URL` diisi IP:port divisi masing-masing. Runbook di `docs/deploy-lan.md`. Tunnel internet (#21) ditunda, bukan bagian gelombang ini.
- **pgrust**: ditunda, bukan ditolak permanen. Karena *wire- and dialect-compatible* dengan PostgreSQL 18, setelah demo lolos cukup tukar image container dan jalankan ulang test yang sama tanpa mengubah kode aplikasi.

## Alternatif yang ditolak

| Alternatif | Alasan ditolak |
|---|---|
| SQLite sebagai target | Satu penulis, tanpa konkurensi jaringan untuk tiga divisi, `TEXT` untuk waktu, dan `AUTOINCREMENT` yang harus ditulis ulang saat pindah. Nilainya hanya nol-instalasi, yang bukan syarat demo. |
| pgrust sebagai database utama sekarang | v0.4-beta, target *production readiness* Q1 2027, AGPL-3.0. Demo live yang dinilai tidak boleh bergantung pada beta. Menjalankan pgrust juga tidak mengajarkan Rust — aplikasi tetap Python dan pgrust hanya binary pengganti `postgres`. |
| pgrust sebagai alasan belajar Rust | Kebutuhan belajar Rust tidak terpenuhi oleh pergantian database. Jalur yang benar: service Rust kecil terpisah (misalnya worker *outbox*/*callback*) atau CLI, bukan engine database proyek yang dinilai. |
| Django | ORM, migrasi, admin, dan auth bawaan memang cocok untuk aplikasi *database-heavy*, tetapi menambah Django REST Framework dan menulis ulang seluruh aturan jurnal. Yang dinilai adalah perilaku endpoint, dan FastAPI sudah dikuasai. |
| Vanilla JS | Nol build, tetapi tidak memberi komponen, tipe response API, atau jalur portofolio yang diminta. Halaman 275 baris sekarang sudah mendekati batas nyaman untuk vanilla. |
| React | Ekosistem lebih besar, tetapi untuk satu dashboard dengan beberapa panel, Vue SFC lebih ringkas dan kurva belajarnya lebih pendek untuk tim kecil. |
| Fly.io sebagai host demo | Kredit tersisa menipis; biaya berulang tidak justified untuk demo satu semester. |
| LAN saja | Wi-Fi kampus sering mengaktifkan *client isolation*; kegagalannya tidak terlihat dari kode. Perlu cadangan. |
| Tunnel saja | URL *quick tunnel* berubah tiap restart dan mati saat laptop sleep. Tidak cocok sebagai satu-satunya jalur demo yang dinilai. |
| VPS berbayar | Menambah biaya dan operasi (TLS, firewall, deployment) tanpa kebutuhan yang tidak sudah dipenuhi LAN + tunnel. |

## Konsekuensi

- `app/server.py` (1250 baris) dipecah menjadi `app/main.py` + router per fitur; server stdlib tetap hidup di `main` sampai branch rewrite mencapai parity, lalu cutover tanpa dua runtime.
- 16 koleksi `STATE` menjadi tabel secara bertahap mengikuti [ADR 0007](./0007-kepemilikan-data-dan-persistensi.md).
- Tiga `AUTOINCREMENT`, kolom waktu `TEXT`, dan runner SQLite diganti satu revisi Alembic awal; data seed lama tidak dimigrasikan.
- Docker menjadi prasyarat di mesin host demo. Ini disengaja: container menghapus masalah NAT WSL2 dan membuat port 8000 terlihat dari LAN.
- Callback ke mitra tidak lagi hardcode `127.0.0.1:808x`; nilainya dari environment.
- Response dashboard tidak boleh lagi membocorkan identitas database — `"source": "sqlite-migrations"` dihapus. API tetap *database-agnostic* justru karena engine tidak terlihat dari kontrak.
- Perubahan kontrak menjadi perubahan dua berkas (markdown + test paritas), bukan satu.
