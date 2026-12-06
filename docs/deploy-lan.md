# Demo LAN

Tujuan: API Keuangan dapat dipanggil divisi lain dari perangkat di LAN yang sama, sementara PostgreSQL tetap internal. Ini bukan deploy internet; tunnel ada di luar scope (`#21`).

## Port yang terbuka

| Service | Port host | Jangkauan |
|---|---|---|
| `api` | `8000` | Semua interface host, untuk LAN |
| `db` | tidak dipublish | Hanya jaringan Compose internal |

`compose.yaml` tidak mempublish port database. Backend host memakai overlay `compose.host.yaml` yang membuka `127.0.0.1:${POSTGRES_PORT}` saja; overlay itu jangan dipakai untuk demo LAN.

Verifikasi di mesin server:

```bash
docker compose port api 8000        # 0.0.0.0:8000
docker compose port db 5432         # tidak mencetak apa pun
ss -ltnp | grep -E ':(8000|5433)\b'
```

`5433` boleh muncul hanya jika `compose.host.yaml` sedang aktif untuk backend host; alamatnya harus `127.0.0.1`, bukan `0.0.0.0`.

## Alamat dan callback

Cari IPv4 LAN mesin server:

```powershell
ipconfig
```

Di Windows, pakai alamat adapter Wi-Fi/Ethernet yang satu subnet dengan perangkat divisi lain, misalnya `192.168.1.10`. Jangan pakai `127.0.0.1`, `localhost`, atau IP `172.x` WSL untuk URL yang dibagikan.

Isi callback ke perangkat divisi lain di `.env`, lalu restart API:

```dotenv
CRM_BASE_URL=http://192.168.1.21:8001
SCM_BASE_URL=http://192.168.1.22:9001
HRM_BASE_URL=http://192.168.1.23:5000
```

Alamat ini harus dapat dijangkau dari container `api`. Di Docker Desktop, `127.0.0.1` di dalam container menunjuk container itu sendiri, bukan Windows. Gunakan IP LAN mesin divisi lain, dan pastikan firewall perangkat tersebut mengizinkan port yang dipakai.

`CRM_API_KEY` dipakai untuk payment-callback dan `PATCH /sales-orders/{id}/status`. Nilainya harus sama dengan `CRM_KEY_FOR_FINANCE` di CRM supaya PATCH diterima sebagai modul `FINANCE`; key yang tidak dikenali CRM menghasilkan `401` dan antrean me-retry. `SCM_API_KEY` dikirim sebagai Bearer; HRM memakai OAuth client `kel2_keuangan` di atas.

Uji health check dari perangkat kedua:

```bash
curl -fsS http://192.168.1.10:8000/healthz
```

Jawaban yang diharapkan: `{"status":"ok","database":"ok"}`.

## Firewall Windows

Jalankan PowerShell sebagai Administrator:

```powershell
New-NetFirewallRule -DisplayName "Keuangan API 8000" `
  -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
```

Batasi `-Profile Private`; jangan buka di jaringan publik. Hapus aturan setelah demo:

```powershell
Remove-NetFirewallRule -DisplayName "Keuangan API 8000"
```

Bila port 8000 dipakai Vite untuk demo frontend, buka juga TCP 5173 dengan aturan terpisah.

## Docker Desktop dan WSL2

Docker Desktop dengan integrasi WSL2 biasanya sudah mem-forward port container ke Windows. Bila `curl` dari Windows berhasil tetapi perangkat LAN gagal, periksa firewall lebih dulu.

Bila memakai Docker Engine di dalam WSL2, port hanya ada di namespace WSL. Tambahkan port forward dari Windows:

```powershell
$wsl = (wsl hostname -I).Trim().Split()[0]
netsh interface portproxy add v4tov4 `
  listenaddress=0.0.0.0 listenport=8000 `
  connectaddress=$wsl connectport=8000
netsh interface portproxy show v4tov4
```

IP WSL berubah setelah `wsl --shutdown` atau reboot. Hapus lalu tambahkan ulang aturan dengan IP baru:

```powershell
netsh interface portproxy delete v4tov4 listenaddress=0.0.0.0 listenport=8000
```

Jangan membuka port database dengan cara yang sama. Port forward hanya untuk `8000`.

## Client isolation Wi-Fi kampus

Banyak access point kampus mengaktifkan *client isolation*: dua perangkat di SSID yang sama tidak dapat saling menghubungi. Gejalanya `ping` gagal dan `curl` ke `http://<ip-server>:8000/healthz` timeout, padahal dari mesin server sendiri berhasil.

Uji sebelum demo:

```bash
ping -c 3 <ip-server>
curl -v --max-time 5 http://<ip-server>:8000/healthz
```

Bila terisolasi, jangan mengubah aplikasi. Pilihan yang tersedia:

- gunakan hotspot ponsel atau router portabel yang tidak mengisolasi klien;
- sambungkan server dan perangkat divisi ke switch yang sama;
- minta admin jaringan membuka akses antar-perangkat.

Tunnel internet bukan solusi untuk #20; keputusan #21 terpisah.

## Keamanan

Demo ini memakai HTTP polos dan kredensial `demo`. Jangan pakai di jaringan publik, jangan bagikan token, dan anggap seluruh LAN tepercaya. Ini simulasi praktikum, bukan konfigurasi produksi.
