# Tiket Build — Website Formasi S-1 Sistem Informasi (CASN 2026)

**Implementer:** Seaglass Alpha Free (`opencode/seaglass-alpha-free`)
**Reviewer:** DeepSeek V4.1 Flash Free (sesi utama)
**Working dir:** `C:\projects\scrapper`
**Status:** T1–T9 `PASS` (2026-11-28)

## Aturan umum untuk implementer

1. Kerjakan **satu tiket per sesi**. Jangan sentuh file di luar daftar "File".
2. Python: stdlib dulu (`urllib`, `json`, `csv`, `pathlib`, `re`, `html`). Dependency eksternal hanya `openpyxl` (T6).
3. Selalu buka file dengan `encoding="utf-8"`. Pakai `pathlib`, jangan hardcode path absolut.
4. Frontend: vanilla HTML/CSS/JS. Tanpa framework, tanpa build step, tanpa CDN selain Google Fonts (wajib ada fallback).
5. Setelah selesai, jalankan perintah di bagian **Verifikasi** dan tempel output aslinya di laporan.
6. Kalau ada yang ambigu, tulis asumsi di laporan — jangan diam-diam menebak.

## Protokol review (dilakukan reviewer tiap tiket)

- [ ] File yang berubah hanya yang tercantum di tiket
- [ ] Semua acceptance criteria dibuktikan dengan output perintah
- [ ] `python verify.py` tetap hijau (setelah T7 ada)
- [ ] Tidak ada path absolut, encoding salah, atau dependency tak terdaftar
- [ ] Kode konsisten dengan tiket sebelumnya (nama field, struktur JSON)
- [ ] Tidak ada regresi tiket lama

**Verdict:** `PASS` / `PASS WITH NOTES` / `REWORK` (disertai daftar perbaikan spesifik)

---

## T1 — Scaffold proyek + scraper API

**Depends on:** —
**File:** `scrape.py`, `data/raw/.gitkeep`

**Langkah**
1. Buat struktur folder: `data/raw/`, `data/`, `site/`, `report/`.
2. `scrape.py`:
   - GET `https://api-rekrutmen.bkn.go.id/portal/api/spf` via `urllib.request`
   - Header `User-Agent` wajar, timeout 60 detik, tangani `Content-Encoding: gzip`
   - Retry maksimal 3x dengan backoff 1s/2s/4s untuk error jaringan atau status >= 500
   - Validasi respons: `error == false` dan `data` adalah list tidak kosong
   - Simpan byte mentah ke `data/raw/spf_<YYYYMMDD-HHMMSS>.json`
   - Simpan sidecar `data/raw/spf_<...>.meta.json`: `fetched_at` (ISO 8601 +07:00), `url`, `http_status`, `bytes`, `sha256`, `row_count`
   - Argumen CLI: `--out-dir` (default `data/raw`), `--timeout` (default 60)
   - Exit code 0 sukses, 1 gagal; pesan error jelas ke stderr

**Acceptance criteria**
- `python scrape.py` menghasilkan 2 file (snapshot + meta) dan exit 0
- `row_count` di meta = **3104**
- Menjalankan dua kali menghasilkan 2 snapshot berbeda (timestamp unik)
- Tidak ada dependency eksternal

**Verifikasi**
```powershell
python scrape.py
Get-ChildItem data/raw | Select-Object Name,Length
python -c "import json,glob; m=json.load(open(sorted(glob.glob('data/raw/*.meta.json'))[-1])); print(m['row_count'], m['http_status'])"
```

---

## T2 — Pipeline normalisasi + `formasi.json`

**Depends on:** T1
**File:** `build.py`, output `data/formasi.json`, `data/formasi.csv`, `data/changes.json`

**Langkah**
1. Baca snapshot terbaru dari `data/raw/` (atau `--input`).
2. Filter: `nama_event == "Seleksi CASN Nasional 2026"`.
3. Filter pendidikan: pecah `nama_pendidikan` pada `|` dan `/` **di luar tanda kurung**, trim, normalisasi (uppercase, collapse spasi), cocokkan **exact** `S-1 SISTEM INFORMASI`.
4. Bersihkan teks: hapus tag HTML dan decode entity pada `jobdesc` dan `persyaratan[].nama`.
5. Bentuk objek per baris sesuai kontrak:
   ```json
   {"id","instansi","jabatan","kode_jabatan","jenis_formasi","lokasi","jumlah",
    "usia_min","usia_max","gaji_min","gaji_max","jobdesc","persyaratan":["..."],
    "pendidikan_diterima":["..."]}
   ```
6. Tulis `data/formasi.json`:
   ```json
   {"meta":{"generated_at","source","source_page","event","filter_pendidikan",
            "final":false,"total_rows","total_lowongan","snapshot"},
    "rows":[...]}
   ```
   `generated_at` = ISO 8601 zona +07:00. Urutkan default: `jumlah` desc, lalu `instansi` asc.
7. Tulis `data/formasi.csv` (UTF-8, header, kolom sama; `persyaratan` digabung `" | "`).
8. `data/changes.json`: bandingkan dengan `formasi.json` sebelumnya (kalau ada) → `{"generated_at","added":[id],"removed":[id],"changed":[{"id","fields":[...]}]}`; kalau belum ada, isi array kosong.

**Acceptance criteria**
- `total_rows` = **98**, `total_lowongan` = **1386**
- Instansi unik = **6**, lokasi unik = **82**, jenis_formasi unik = **4**
- Tidak ada tag `<...>` tersisa di `jobdesc`/`persyaratan`
- Baris tanpa jobdesc = **10** (semua Kementerian Hukum) dan tetap ikut output
- CSV 98 baris data + 1 header
- `changes.json` valid; run kedua menghasilkan array (boleh kosong) bukan error

**Verifikasi**
```powershell
python build.py
python -c "import json; d=json.load(open('data/formasi.json',encoding='utf-8')); print(d['meta']['total_rows'], d['meta']['total_lowongan'], len({r['instansi'] for r in d['rows']}), len({r['lokasi'] for r in d['rows']}))"
```

---

## T3 — Shell halaman + design system

**Depends on:** —
**File:** `site/index.html`, `site/styles.css`

**Langkah**
1. `index.html` memuat struktur (tanpa data): header sticky, hero, bar info data, grid 4 kartu, panel filter, wrapper tabel, modal (hidden), footer.
2. Token warna di `:root`: `--primary:#269dd8`, `--dark:#1a1a1a`, `--body:#6b7280`, `--bg:#f8fafc`, `--border:#e2e8f0`, `--warning:#fbb92e`.
3. Font Poppins via Google Fonts + fallback `system-ui, -apple-system, "Segoe UI", sans-serif`.
4. Gaya mengikuti referensi SSCASN: header putih transparan + `backdrop-filter: blur`, kartu putih `border-radius: 12px`, shadow halus, badge pill, tabel garis tipis, tombol primary biru.
5. Responsif: >=1024 desktop tabel, 768–1023 tablet, <768 kartu daftar (kelas disiapkan, dipakai di T5).
6. Skeleton loading, state error, dan empty state sudah punya markup/gaya.
7. Aksesibilitas: `lang="id"`, landmark (`header/main/footer`), `aria-live` untuk info update, fokus terlihat, kontras AA.

**Acceptance criteria**
- `python -m http.server 8000 --directory site` lalu buka `http://localhost:8000` → tampil tanpa error console
- Layout rapi di lebar 360px, 768px, 1280px
- Tidak ada framework/CSS eksternal selain Google Fonts
- Semua elemen teks memakai bahasa Indonesia

**Verifikasi**
```powershell
python -m http.server 8000 --directory site
# buka browser, cek console kosong, screenshot 3 lebar
```

---

## T4 — Load data, filter, pencarian, sinkron URL

**Depends on:** T2, T3
**File:** `site/app.js` (bagian 1), `site/index.html` (hanya menambah `<script src="app.js" defer></script>` sebelum `</body>`)

**Langkah**
1. Fetch `../data/formasi.json?v=<generated_at>` dengan `cache: "no-store"`.
2. State: `{data, filters:{q,instansi,lokasi,jenis}, sort:{key,dir}}`.
3. Render bar info: "Data diperbarui: <tanggal Indonesia>" dari `meta.generated_at`, plus total formasi/lowongan.
4. Isi dropdown instansi (6), lokasi (82), jenis formasi (4) dari data — unik + terurut.
5. Filter: pencarian teks (instansi+jabatan+lokasi, case-insensitive), dropdown, kombinasi AND. Tampilkan chip filter aktif + tombol reset.
6. Sinkron URL query (`?q=&instansi=&lokasi=&jenis=&sort=`), restore saat halaman dibuka.
7. Update kartu angka mengikuti hasil filter; tampilkan "menampilkan X dari 98 formasi".
8. State loading/error/empty dengan tombol "Coba lagi".

**Acceptance criteria**
- Reload dengan `?instansi=Mahkamah%20Agung%20RI` memulihkan filter dan menampilkan **2 baris / 716 lowongan**
- Filter kombinasi (instansi + jenis) menghasilkan subset yang benar
- Reset mengosongkan semua filter dan URL
- Tidak ada `innerHTML` untuk data pengguna tanpa escape (pakai `textContent`/helper escape)
- Console bersih

**Verifikasi**
```powershell
# dengan server jalan
# cek manual skenario filter + salin URL, buka tab baru
```

---

## T5 — Tabel, sorting, modal detail

**Depends on:** T4
**File:** `site/app.js` (bagian 2), `site/styles.css` (penyesuaian bila perlu)

**Langkah**
1. Render tabel: Instansi, Jabatan, Lokasi, Jenis, Jumlah, Usia, Gaji. Default sort `jumlah` desc.
2. Header sortable (klik = toggle asc/desc), indikator panah, `aria-sort`.
3. Format angka: ribuan `id-ID`; gaji `Rp17.000.000 – Rp18.000.000`; usia `20–50 th`.
4. Klik baris → modal: judul jabatan, instansi, grid meta (lokasi, jenis formasi, jumlah, usia, gaji, kode jabatan), deskripsi pekerjaan, daftar persyaratan bernomor.
5. Baris tanpa jobdesc → teks "Tidak ada deskripsi untuk formasi ini."
6. Modal: tutup via tombol, ESC, klik backdrop; fokus pindah ke modal saat buka dan balik ke baris asal saat tutup; `role="dialog"` + `aria-modal`.
7. <768px: tabel diganti daftar kartu (instansi, jabatan, lokasi, jumlah, jenis).

**Acceptance criteria**
- 98 baris tampil, total kolom Jumlah = 1.386
- Sorting jumlah menampilkan Mahkamah Agung (716) di atas
- 10 baris Kementerian Hukum menampilkan fallback deskripsi
- Persyaratan tampil tanpa tag HTML
- Modal bisa ditutup 3 cara dan fokus kembali benar
- Mobile: tidak ada horizontal scroll halaman

**Verifikasi**
```powershell
# cek manual + DevTools responsive 375px
```

---

## T6 — Report Excel + CSV

**Depends on:** T2
**File:** `report.py` (atau `build.py --excel`), output `report/Laporan_Formasi_SI_CASN_2026.xlsx`

**Langkah**
1. Dependency: `openpyxl` saja (catat di README).
2. Sheet:
   - **Ringkasan**: total lowongan, formasi, instansi, lokasi, sebaran jenis formasi, top instansi
   - **Detail Formasi**: 98 baris, kolom lengkap + persyaratan digabung
   - **Per Instansi**: instansi, jumlah baris, total lowongan (desc)
   - **Per Lokasi**: lokasi, jumlah baris, total lowongan
   - **Kualifikasi**: token pendidikan unik + frekuensi
   - **Persyaratan**: dokumen unik + jumlah formasi yang memakainya
3. Format: header fill `#269dd8` teks putih bold, freeze pane baris header, autofilter, lebar kolom otomatis (maks 60), angka ribuan, tinggi baris wrap untuk teks panjang.

**Acceptance criteria**
- File bisa dibuka tanpa warning
- Angka di Ringkasan sama dengan `formasi.json` (98 / 1.386)
- 6 sheet ada dan terisi
- Tidak ada tag HTML di sel

**Verifikasi**
```powershell
pip install openpyxl
python report.py
python -c "import openpyxl; wb=openpyxl.load_workbook('report/Laporan_Formasi_SI_CASN_2026.xlsx'); print(wb.sheetnames)"
```

---

## T7 — Script verifikasi otomatis

**Depends on:** T2
**File:** `verify.py`

**Langkah**
1. Assert terhadap `data/formasi.json`:
   - `total_rows == 98`, `total_lowongan == 1386`
   - `sum(r.jumlah) == total_lowongan`
   - 6 instansi, 82 lokasi, 4 jenis formasi
   - semua `id` unik, semua field wajib tidak `None`
   - tidak ada tag HTML di `jobdesc`/`persyaratan`
   - `meta.generated_at` valid ISO +07:00
2. Cek `data/formasi.csv` ada dan 98 baris data.
3. Cetak ringkasan tabel ke stdout; exit 1 bila ada kegagalan dengan pesan per-assert.

**Acceptance criteria**
- `python verify.py` exit 0 dan mencetak ringkasan
- Kalau `formasi.json` sengaja dirusak (mis. hapus 1 baris), exit 1 dengan pesan jelas

**Verifikasi**
```powershell
python verify.py
```

---

## T8 — README / runbook

**Depends on:** T1–T7
**File:** `README.md`

**Langkah**
1. Ringkas proyek + sumber data + disclaimer "data belum final".
2. Struktur folder.
3. Cara update data (scrape → build → report → refresh).
4. Cara menjalankan lokal (`python -m http.server 8000 --directory site`).
5. Catatan deployment nanti (static hosting, cache-busting JSON).
6. Keterbatasan data (tanpa provinsi terstruktur, tanpa jumlah pelamar, 10 baris tanpa jobdesc).

**Acceptance criteria**
- Semua perintah di README sudah dijalankan dan berhasil
- Tidak ada instruksi yang mengarah ke file/folder yang tidak ada

---

## T9 — Paginasi tabel & kartu

**Depends on:** T5
**File:** `site/app.js`, `site/index.html`, `site/styles.css`

**Langkah**
1. Batasi render ke `PAGE_SIZE = 10` baris per halaman; tabel dan kartu mobile memakai sumber baris yang sama.
2. Tambah `<nav id="pagination" aria-label="Navigasi halaman">` di `index.html`; render tombol ‹, nomor halaman (dengan elipsis bila lebih dari 7 halaman), dan ›.
3. Simpan `page` di state dan URL (`?page=N`); nilai tidak valid atau melebihi jumlah halaman dijepit ke rentang valid.
4. Setiap perubahan pencarian, filter, sort, atau reset mengembalikan halaman ke 1.
5. Sembunyikan navigasi saat hasil kosong atau hanya 1 halaman; kembalikan fokus ke tombol halaman aktif setelah pindah halaman.
6. Gaya pagination mengikuti design system; di <768px tetap berada di bawah daftar kartu.

**Acceptance criteria**
- 98 formasi → 10 halaman: 9 halaman × 10 baris + 1 halaman 8 baris; total `jumlah` seluruh halaman = **1.386**
- Halaman 1: tombol ‹ nonaktif; halaman 10: tombol › nonaktif; `aria-current="page"` di halaman aktif
- `?page=2` memulihkan halaman 2 setelah reload; filter/sort/reset selalu kembali ke halaman 1
- Hasil filter kosong → navigasi tersembunyi
- Mobile 375px: 10 kartu per halaman, tanpa horizontal scroll

**Verifikasi**
```powershell
python -m http.server 8000
# buka http://localhost:8000/site/ lalu uji: klik halaman 2 (URL menjadi ?page=2),
# ubah filter (kembali ke halaman 1), dan kosongkan hasil (navigasi hilang).
```

---

## Definition of Done (proyek)

- [x] `python verify.py` hijau
- [x] Website lokal menampilkan 98 formasi / 1.386 lowongan, filter + modal berfungsi
- [x] Report Excel 6 sheet angkanya konsisten
- [x] Paginasi 10 formasi/halaman berfungsi di tabel & kartu (T9)
- [x] README akurat
- [x] Tidak ada file di luar struktur yang disepakati

## Papan status

| Tiket | Status | Catatan reviewer |
|---|---|---|
| T1 Scaffold + scraper | PASS | 2026-11-28 — AC terpenuhi: 3104 baris, sha256 cocok, exit 0/1 benar. Catatan minor: `fetched_at` dicatat setelah download; nama file bisa +1 detik saat tabrakan. |
| T2 Normalisasi + JSON | PASS | 2026-11-28 — 98/1386/6/82/4, diff sintetis benar, CSV bersih. Catatan: diff bersifat build-vs-build. |
| T3 Shell + design system | PASS | 2026-11-28 — 29 id lengkap, 0 dependency luar, layout 360/768/1280 diverifikasi ulang via iframe (tidak ada overflow). Catatan: T4 perlu menambah `<script src="app.js">`; title agak repetitif. |
| T4 Filter + URL | PASS | 2026-11-28 — diverifikasi headless: 98/1386 default (dropdown 6/82/4), MA 2/716, `q=koperasi` 19/32, `jenis=UMUM` 86/1245, param invalid diabaikan, chip & tanggal update tampil. Catatan: kartu statistik pakai `String()` bukan `formatNumber()` → "1386" vs "1.386"; diperbaiki di T5. |
| T5 Tabel + modal | PASS | 2026-11-28 — headless: 98 baris + 98 kartu, jumlah sel = 1.386, `aria-sort` descending di kolom Jumlah, sort instansi asc/desc benar, modal buka/tutup (tombol, Esc, backdrop), fokus ke `#modal-close` lalu balik ke baris, 6 item meta, fallback jobdesc untuk 10 baris Kementerian Hukum, 375px: tabel `display:none`, kartu `grid`, `scrollWidth == clientWidth`, panel modal 343px di dalam viewport. Catatan: baris teratas = MA 632 (716 adalah total instansi dari 2 baris); kartu statistik kini `1.386`. Paginasi 10 baris/halaman ditambahkan di T9; aksen warna per instansi dihapus, semua instansi memakai aksen brand. |
| T6 Report Excel | PASS | 2026-11-28 — 6 sheet, 98/1386 konsisten, 0 tag HTML, formatting sesuai. |
| T7 Verify script | PASS | 2026-11-28 — 26 pemeriksaan OK; uji negatif JSON/CSV/file hilang semuanya exit 1. |
| T8 README | PASS | 2026-11-28 — alur scrape→build→report→verify dijalankan ulang (semua exit 0); perintah server dikoreksi ke root proyek karena `--directory site` menghasilkan 404; timeout default 60 dtk. |
| T9 Paginasi | PASS | 2026-11-28 — headless (Edge): 10 halaman (9×10 + 8 baris), info "1–10 dari 98 formasi · 1.386 lowongan", total `jumlah` seluruh halaman = 1.386, `?page=10` pulih setelah reload, filter/sort/reset kembali ke halaman 1, hasil kosong menyembunyikan navigasi, mobile 375px 10 kartu tanpa overflow. Catatan: harness uji sementara sudah dihapus dari `site/`; aksen warna per instansi dihapus, semua instansi memakai aksen brand. |
