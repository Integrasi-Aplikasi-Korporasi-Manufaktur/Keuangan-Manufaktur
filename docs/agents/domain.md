# Domain Docs

Cara skills engineering membaca dokumentasi domain repo ini saat mengeksplorasi kode.

## Baca sebelum eksplorasi

- **`GLOSSARY.md`** di akar repo, atau
- **`GLOSSARY-MAP.md`** di akar repo bila ada: file itu menunjuk ke satu `GLOSSARY.md` per konteks. Baca masing-masing yang relevan dengan topik.
- **`docs/adr/`**: baca ADR yang menyentuh area yang akan disentuh. Di repo multi-konteks, cek juga `src/features/<feature>/docs/adr/` untuk keputusan khusus fitur bila ada.

Bila file-file itu belum ada, **lanjut tanpa memberi tahu**. Jangan menandai ketiadaannya; jangan menyarankan pembuatannya di awal. Skill `/domain-modeling` (lewat `/grill-with-docs` dan `/improve-codebase-architecture`) membuatnya secara bertahap saat istilah atau keputusan benar-benar terselesaikan.

## Struktur file

Repo satu konteks (kebanyakan repo):

```
/
├── GLOSSARY.md
├── docs/adr/
│   ├── 0001-event-sourced-orders.md
│   └── 0002-postgres-for-write-model.md
└── src/
```

Repo multi-konteks (ditandai `GLOSSARY-MAP.md` di akar):

```
/
├── GLOSSARY-MAP.md
├── docs/adr/                          ← keputusan seluruh sistem
└── src/
    ├── ordering/
    │   ├── GLOSSARY.md
    │   └── docs/adr/                  ← keputusan khusus konteks
    └── billing/
        ├── GLOSSARY.md
        └── docs/adr/
```

## Pola repo ini

`AGENTS.md` menetapkan pola feature-based: `src/features/<feature>/service.py` untuk aturan bisnis, `repository.py` untuk akses PostgreSQL lewat SQLAlchemy, dan `api.py` untuk handler HTTP. Test berada di `tests/`, dengan seam HTTP dan paritas OpenAPI. `src/shared/` hanya dipakai bila kode sudah digunakan minimal dua fitur. `migrations/versions/`, `docs/adr/`, dan `GLOSSARY.md` tetap global. Tidak ada runtime SQLite atau server stdlib. Saat mengeksplorasi fitur, baca folder fitur itu lebih dulu, lalu `shared/` bila ada dependency lintas fitur.

## Pakai vocabulary glossary

Bila keluaran menyebut konsep domain (judul issue, usulan refactor, hipotesis, nama test), pakai istilah sebagaimana didefinisikan di `GLOSSARY.md`. Jangan berganti ke sinonim yang secara eksplisit dihindari glossary.

Bila konsep yang dibutuhkan belum ada di glossary, itu sinyal: kita mengarang bahasa yang tidak dipakai proyek (pertimbangkan ulang), atau ada celah nyata (catat untuk `/domain-modeling`).

## Tandai konflik ADR

Bila keluaran bertentangan dengan ADR yang ada, nyatakan secara eksplisit daripada menimpanya diam-diam:

> _Bertentangan dengan ADR-0007 (event-sourced orders), tapi layak dibuka lagi karena…_
