# Issue tracker: GitHub

Issue dan spesifikasi repo ini disimpan sebagai GitHub Issues. Semua operasi memakai CLI `gh`.

## Konvensi

- **Buat issue**: `gh issue create --title "..." --body "..."`. Pakai heredoc untuk body multi-baris.
- **Baca issue**: `gh issue view <number> --json number,title,body,labels,comments`.
- **Daftar issue**: `gh issue list --state open --json number,title,body,labels,comments --jq '[.[] | {number, title, body, labels: [.labels[].name], comments: [.comments[].body]}]'` dengan filter `--label` dan `--state` yang sesuai.
- **Jadikan issue sebagai sub-issue**: `gh issue create --parent <parent> ...`, atau `gh issue edit <parent> --add-sub-issue <child>` (`gh` 2.94+). Untuk `gh` lama: `gh api --method POST repos/<owner>/<repo>/issues/<parent>/sub_issues -F sub_issue_id=<child-db-id>`. Tanpa sub-issue, taruh `Part of #<parent>` di awal body child.
- **Blocking**: dependency native GitHub adalah representasi kanonik yang terlihat di UI. Tambah edge dengan `gh issue create --blocked-by <n>,<n> ...` atau `gh issue edit <child> --add-blocked-by <blocker>` (`gh` 2.94+). Untuk `gh` lama: `gh api --method POST repos/<owner>/<repo>/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-db-id>`, di mana `<blocker-db-id>` adalah *database id* numerik blocker (`gh api repos/<owner>/<repo>/issues/<n> --jq .id`, bukan `#number` atau `node_id`). Bila dependency tidak tersedia, pakai baris `Blocked by: #<n>, #<n>` di awal body child. Issue dianggap tidak terblokir bila semua blocker sudah ditutup.
- **Hitung blocker terbuka**: `gh api repos/<owner>/<repo>/issues/<n> --jq .issue_dependencies_summary.blocked_by` (hanya blocker terbuka; 0 berarti bisa dimulai). `gh issue view <n> --json blockedBy` juga mencantumkan blocker tertutup, jadi filter: `--jq '[.blockedBy.nodes[] | select(.state == "OPEN")] | length'`.
- **Komentar**: `gh issue comment <number> --body "..."`
- **Pasang / lepas label**: `gh issue edit <number> --add-label "..."` / `--remove-label "..."`
- **Tutup**: posting alasannya lewat `gh issue comment <number> --body "..."`, lalu `gh issue close <number>`. Pada issue yang sudah tertutup, `gh issue close --comment` membuang komentar dan tetap keluar 0.
- **Nama fitur**: issue implementasi menyebut target `src/features/<feature>/` bila sudah ditentukan. Bila belum, pakai nama domain dari `GLOSSARY.md`.

Repo ditentukan dari `git remote -v`; `gh` otomatis mendeteksinya bila dijalankan di dalam clone.

Buat issue hanya di repo milik pengguna. Jangan pernah mengirim issue ke `mattpocock/skills` (repo asal skills ini) kecuali pengguna memilikinya. Pada fork, `gh` bisa memilih upstream; sebelum `gh issue create` pertama dalam sesi, cek target dengan `gh repo view --json nameWithOwner` dan konfirmasi ke pengguna bila bukan repo mereka.

## PR sebagai permukaan triage

**PRs as a request surface: no.** _(Ubah ke `yes` bila repo ini memperlakukan PR eksternal sebagai permintaan fitur; `/triage` membaca flag ini.)_

Bila bernilai `yes`, PR mengikuti label dan state yang sama seperti issue dengan padanan `gh pr`:

- **Baca PR**: `gh pr view <number>`, lalu `gh pr view <number> --comments` (di luar TTY, `--comments` hanya mencetak komentar, bukan body), dan `gh pr diff <number>` untuk diff.
- **Daftar PR eksternal untuk triage**: `gh api --paginate 'repos/{owner}/{repo}/pulls?state=open' --jq '.[] | select(.author_association | IN("OWNER","MEMBER","COLLABORATOR") | not) | {number, title, author: .user.login, author_association, labels: [.labels[].name]}'`.
- **Komentar / label / tutup**: `gh pr comment`, `gh pr edit --add-label`/`--remove-label`, `gh pr close`.

GitHub memakai satu ruang nomor untuk issue dan PR, jadi `#42` bisa berupa keduanya: selesaikan dengan `gh pr view 42`, lalu jatuh ke `gh issue view 42`.

## Saat skill mengatakan "publish to the issue tracker"

Buat GitHub issue.

## Saat skill mengatakan "fetch the relevant ticket"

Baca dengan prosedur **Baca issue** di atas.

## Operasi wayfinding

Dipakai `/wayfinder`. **Map** adalah satu issue dengan **child** issue sebagai ticket.

- **Map**: satu issue berlabel `wayfinder:map`, berisi body Notes / Decisions-so-far / Fog. `gh issue create --label wayfinder:map`.
- **Child ticket**: issue yang ditautkan ke map sebagai sub-issue GitHub (lihat **Jadikan issue sebagai sub-issue** di atas). Bila sub-issue tidak aktif, masukkan child ke task list di body map dan taruh `Part of #<map>` di awal body child. Label: `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`). Setelah diklaim, ticket ditugaskan ke driving dev.
- **Blocking**: lihat **Blocking** pada Konvensi.
- **Query frontier**: daftar child map yang terbuka (`gh issue list --state open`, dibatasi pada sub-issue / task list map), buang yang punya blocker terbuka (lihat **Hitung blocker terbuka**, atau baris `Blocked by` yang masih terbuka) atau sudah punya assignee; yang pertama dalam urutan map menang.
- **Claim**: `gh issue edit <n> --add-assignee @me`, operasi tulis pertama sesi.
- **Resolve**: `gh issue comment <n> --body "<jawaban>"`, lalu `gh issue close <n>`, lalu tambahkan pointer konteks (gist + tautan) ke Decisions-so-far di map.
