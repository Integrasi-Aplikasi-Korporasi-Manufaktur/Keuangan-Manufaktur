# E2E Live 4 Sistem: Satu Device dan Empat Device

Script: `scripts/e2e_live.py` (32 pemeriksaan: order CRM sampai COMPLETED,
komplain sampai vendor debit note, manpower SCM ke HRM, lembur SCM ke payroll HRM
sampai accrual POSTED di Keuangan, dan laporan budget).

Prinsip: script hanya butuh alamat HTTP dan kunci dari env. Yang berubah antar
mode hanya SYS_URL dan env server. Kunci demo di bawah adalah nilai yang dipakai
saat runbook ini diverifikasi; ganti dengan nilai .env masing-masing device.

## Urutan sebelum demo

Jalankan dari repo Keuangan, sebelum E2E atau demo, untuk membuang batch E2E lama
yang memakai nomor sales order bulan sebelumnya:

```bash
# 1. Lihat order dan jumlah baris yang akan dihapus (tidak menulis apa pun)
uv run python scripts/reset_demo_data.py --so-prefix SO-202612-0 --dry-run

# 2. Hapus; backup otomatis ke backups/reset-YYYYmmdd-HHMMSS.sql (atau .json)
uv run python scripts/reset_demo_data.py --so-prefix SO-202612-0 --confirm-db keuangan --yes
```

- `--so-prefix` boleh diulang untuk beberapa bulan: `--so-prefix SO-202611 --so-prefix SO-202612`.
- Prefix `SO-202612-0` hanya mengenai nomor lama berformat `SO-202612-0001`; order baru
  pasca-perbaikan memakai token instance (`SO-202612-ABCDEF-0001`) sehingga tidak ikut terhapus
  kecuali prefix diperlebar menjadi `SO-202612`.
- Eksekusi wajib `--confirm-db <nama database>`; tanpa itu skrip berhenti.
- Skrip menghapus satu batch lengkap: advance, invoice+item, payment+callback, credit note,
  vendor debit note, production cost, jurnal, idempotency key, dan audit terkait.
- Backup default ada di `backups/` (gitignored). Simpan sampai demo selesai.

## Peta kunci (harus sama berpasangan)

| Pasangan | Nilai demo |
|---|---|
| CRM ke SCM (Bearer masuk SCM) | `e2e-crm-key` |
| SCM ke CRM (CRM_KEY_FOR_SCM) | `e2e-scm-crm-key` |
| Keuangan ke CRM (CRM_API_KEY dan CRM_KEY_FOR_FINANCE) | `e2e-fin-crm-key` |
| SCM ke Keuangan (SCM_API_KEY Keuangan dan token FINANCE SCM) | `secret-scm-demo` |
| Keuangan ke SCM OAuth | client `scm-kel8` secret `demo` |
| CRM ke Keuangan OAuth | client `crm-kel7` secret `demo` |
| HRM ke Keuangan OAuth | client `hrm-kel12` secret `demo` |
| CRM ke HRM OAuth | client `kel7_crm` secret `secret-kel7-crm` |
| SCM ke HRM OAuth | client `kel8_scm` secret `secret-kel8-scm` |
| HRM ke SCM OAuth | client `hrm_kel12` secret `rahasia-hrm-ke-scm` |
| Keuangan ke HRM OAuth | client `kel2_keuangan` secret `secret-kel2-keuangan` |
| Checker pembayaran (maker-checker) | API key internal:write dari `scripts/manage_api_key.py create --name checker --scopes internal:write` (plaintext tampil sekali) |

## Mode 1 device (terverifikasi)

Semua proses di satu mesin; database di docker, aplikasi sebagai proses host.

| Sistem | Cara jalan | Port |
|---|---|---|
| Keuangan API | proses host `uvicorn app.main:app` (bukan container, lihat catatan di bawah) | 8000 |
| Postgres Keuangan | docker compose service `db` di repo ini | internal 5432 |
| SCM | `flask --app backend.app run` | 9001 |
| CRM | `uvicorn app.main:app` | 8001 |
| HRM | `uvicorn hrm_app.main:app` | 5000 |
| MariaDB SCM | docker `mariadb:11`, root tanpa password, port diterbitkan 3306 | 3306 |

Env kunci per proses:

- Keuangan API: `DATABASE_URL` ke Postgres docker (IP container dari
  `docker inspect` network repo ini, port 5432), `CRM_BASE_URL`, `SCM_BASE_URL`,
  `HRM_BASE_URL` semuanya `http://127.0.0.1` dengan port di atas,
  `CRM_API_KEY=e2e-fin-crm-key`, `SCM_API_KEY=secret-scm-demo`,
  `CALLBACK_ALLOW_UNAUTHENTICATED=0`. Jalankan `alembic upgrade head` dulu.
- SCM: `API_TOKENS=CRM:e2e-crm-key,FINANCE:secret-scm-demo,HRM:e2e-hrm-key`,
  `OAUTH_CLIENTS=HRM:hrm_kel12:rahasia-hrm-ke-scm`,
  `FINANCE_API_URL=http://127.0.0.1:8000` (client `scm-kel8`/`demo`),
  `HRM_API_URL=http://127.0.0.1:5000` (client `kel8_scm`),
  `CRM_API_URL=http://127.0.0.1:8001`, `CRM_API_TOKEN=e2e-scm-crm-key`,
  `DB_NAME=scm_panata` dari `database/schema.sql` dan `seed.sql` (atau
  `python database/migrate.py` untuk database lama).
- CRM: `USE_MOCK_SERVICES=false`, `SCM_BASE_URL=http://127.0.0.1:9001/v1/scm`
  (`SCM_AUTH_MODE=bearer`), `FINANCE_BASE_URL=http://127.0.0.1:8000/v1`
  (`FINANCE_AUTH_MODE=oauth`), `HRM_BASE_URL=http://127.0.0.1:5000/api/v1/external`
  (`HRM_AUTH_MODE=oauth`), tiga kunci masuk sesuai tabel peta kunci.
- HRM: tema manufaktur lewat switch-theme, lalu partner diarahkan:
  keuangan ke 8000 dengan client `hrm-kel12` secret `demo`, crm ke 8001,
  scm ke 9001 (PUT `/api/v1/integration/partners/{key}`).

Catatan jaringan: pada Docker Desktop, container Keuangan bisa memakai
`host.docker.internal`. Pada docker polos di WSL2, nama itu tidak ter-resolve
dan koneksi container ke host timeout; callback tetap aman karena antrean
retry di tabel `callback_attempts`, tetapi pengiriman baru jalan setelah
alamat bisa dijangkau. Karena itu mode 1 device di atas menjalankan API
Keuangan sebagai proses host.

Jalankan script:

```bash
export DATABASE_URL=...   # sama dengan env API Keuangan, untuk membuat checker
KEY=$(uv run python scripts/manage_api_key.py create --name checker --scopes internal:write | tail -1)
CHECKER_API_KEY="$KEY" uv run --with requests python scripts/e2e_live.py
```

Script membuat pelanggan, SO, komplain, manpower, dan lembur baru pada setiap
run. Periode payroll tidak boleh diulang: run berikutnya memakai periode lain,
misalnya `E2E_PERIOD=2027-01 uv run ... e2e_live.py`, atau reset database HRM.

## Mode 4 device

Setiap device menjalankan sistemnya sendiri dengan cara biasa repo itu
(Keuangan docker compose, SCM Flask + MySQL/MariaDB lokal, CRM uvicorn,
HRM uvicorn). Bedanya hanya alamat dan kunci:

1. Tiap device bisa dijangkau dari device lain lewat IP LAN atau URL ngrok.
   Port: Keuangan 8000, CRM 8001, SCM 9001, HRM 5000 (HRM dan CRM bebas
   selama env semua pihak menunjuk port yang sama).
2. Isi env silang sesuai peta kunci: `CRM_BASE_URL` di Keuangan menunjuk
   device CRM, `SCM_BASE_URL` menunjuk device SCM, `HRM_BASE_URL` menunjuk
   device HRM; `FINANCE_API_URL` di SCM, `SCM_BASE_URL` dan `FINANCE_BASE_URL`
   di CRM, serta partner base_url di HRM (keuangan/crm/scm) menunjuk device
   masing-masing. Client OAuth dan secret mengikuti tabel peta kunci;
   khusus partner Keuangan di HRM memakai client `hrm-kel12` secret `demo`.
3. Buat API key checker di device Keuangan (`manage_api_key.py create`),
   export nilainya sebagai `CHECKER_API_KEY` di device yang menjalankan script.
4. Cek health empat alamat, lalu dari satu device mana pun:

```bash
CRM_URL=http://IP-CRM:8001 SCM_URL=http://IP-SCM:9001 HRM_URL=http://IP-HRM:5000 FINANCE_URL=http://IP-KEUANGAN:8000 CHECKER_API_KEY=... uv run --with requests python scripts/e2e_live.py
```

Mode ini belum dijalankan saat runbook ditulis; yang terverifikasi adalah
mode 1 device. Perbedaan utamanya hanya alamat dan env device.
