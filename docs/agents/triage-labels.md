# Triage Labels

Skills memakai lima peran triage kanonik. File ini memetakan peran itu ke string label yang benar-benar dipakai di issue tracker repo ini.

| Label di mattpocock/skills | Label di tracker kita | Arti |
| -------------------------- | --------------------- | ---- |
| `needs-triage`             | `needs-triage`        | Maintainer perlu mengevaluasi issue |
| `needs-info`               | `needs-info`          | Menunggu informasi tambahan dari pelapor |
| `ready-for-agent`          | `ready-for-agent`     | Spesifikasi lengkap, siap dikerjakan agen AFK |
| `ready-for-human`          | `ready-for-human`     | Perlu implementasi manusia |
| `wontfix`                  | `wontfix`             | Tidak akan ditindaklanjuti |

Bila sebuah skill menyebut peran (misalnya "pasang label triage AFK-ready"), pakai string label yang sesuai dari tabel ini.

Label tidak berubah saat kode dipindah ke pola `src/features/<feature>/`. Untuk issue feature-based, sertakan path fitur di body agar label `ready-for-agent` tidak ambigu.

Ubah kolom "Label di tracker kita" bila vocabularinya berbeda.
