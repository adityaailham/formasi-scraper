# Formasi SI · CASN 2026

Website lokal + laporan Excel untuk data formasi **Seleksi CASN Nasional 2026**
dengan kualifikasi pendidikan **S-1 Sistem Informasi**.

- Sumber: API publik SSCASN BKN — `https://api-rekrutmen.bkn.go.id/portal/api/event`
  (daftar event) lalu `/portal/api/spf/<event_id>` (formasi per event)
  (halaman asal: `https://sscasn.bkn.go.id/daftar-formasi/`)
- Cakupan: 1 event (Seleksi CASN Nasional 2026), 1 token pendidikan
  (`S-1 SISTEM INFORMASI`) → **1.243 baris formasi / 4.403 lowongan**
- Status data: **belum final** — SSCASN dapat mengubah data sewaktu-waktu.

> Proyek ini bukan situs resmi. Selalu cocokkan dengan `sscasn.bkn.go.id`
> sebelum mengambil keputusan.

## Struktur folder

```
scrapper/
├── start.bat                  # one-click start: scrape → build → report → verify → server & browser
├── start.ps1                  # versi PowerShell dari one-click start
├── scrape.py                  # API → snapshot mentah + meta
├── build.py                   # snapshot → formasi.json / .csv / changes.json
├── verify.py                  # pemeriksaan integritas data
├── report.py                  # formasi.json → laporan Excel 6 sheet
├── tickets-formasi-si.md      # spesifikasi & papan status pekerjaan
├── data/
│   ├── raw/                   # snapshot mentah per unduhan (besar, ~8 MB/file)
│   │   ├── spf_<stamp>.json
│   │   └── spf_<stamp>.meta.json
│   ├── formasi.json           # data bersih untuk website
│   ├── formasi.csv            # data bersih untuk spreadsheet
│   └── changes.json           # selisih build terakhir vs build sebelumnya
├── site/
│   ├── index.html             # shell halaman
│   ├── styles.css             # design system (warna & tipografi SSCASN)
│   └── app.js                 # fetch data, filter, sort, paginasi, tabel, kartu, modal
└── report/
    └── Laporan_Formasi_SI_CASN_2026.xlsx
```

## Cara Cepat: One-Click Start

Cukup **dobel-klik file `start.bat`** di Windows Explorer (atau jalankan dari terminal):

```powershell
.\start.bat
```

Skrip ini akan secara otomatis:
1. Mengunduh data formasi terbaru dari API SSCASN BKN (`scrape.py`).
2. Memproses snapshot mentah menjadi data bersih web dan spreadsheet (`build.py`).
3. Menghasilkan laporan Excel 6 sheet (`report.py`).
4. Memeriksa validitas dan integritas data (`verify.py`).
5. Membuka browser default secara otomatis ke <http://localhost:8000/site/>.
6. Menjalankan Python web server di port 8000 dari root proyek.

> **Tips / Opsi tambahan:**
> - `.\start.bat 8010` — jalankan di port lain jika port 8000 sedang terpakai.
> - `.\start.bat --skip-scrape` — lewati unduhan API SSCASN dan gunakan snapshot lokal yang ada.
> - `.\start.bat --serve-only` — langsung jalankan server dan buka browser tanpa update data.
> - Tersedia juga `.\start.ps1` untuk pengguna PowerShell.

## Kebutuhan

- Python **3.10+** (memakai anotasi `list[str] | None`)
- `openpyxl` hanya untuk `report.py`:

```powershell
pip install openpyxl
```

`scrape.py`, `build.py`, dan `verify.py` hanya memakai standard library.

## Menjalankan website secara lokal

Server **harus dijalankan dari root proyek**, karena `site/app.js` mengambil
data dari `../data/formasi.json`:

```powershell
cd C:\projects\scrapper
python -m http.server 8000
```

Lalu buka <http://localhost:8000/site/>.

Jangan menjalankan `python -m http.server --directory site`, karena path
`/data/formasi.json` akan menghasilkan 404.

### Yang bisa dilakukan di halaman

- Cari teks bebas (instansi / jabatan / lokasi), filter instansi, lokasi, jenis formasi
- Paginasi 10 formasi per halaman; nomor halaman tersimpan di URL (`?page=2`),
  dan pencarian/filter/sort/reset otomatis kembali ke halaman 1
- Urutkan dengan klik header kolom (klik lagi untuk membalik arah)
- Klik baris atau kartu untuk membuka detail: gaji, usia, kode jabatan,
  jobdesc, dan daftar persyaratan
- Tutup detail lewat tombol ×, tombol `Esc`, atau klik area gelap di luar panel
- Filter dan urutan tersimpan di URL, mis. `?instansi=Mahkamah%20Agung%20RI&sort=jumlah:asc`

Di layar < 768px tabel otomatis diganti daftar kartu.

## Memperbarui data

Jalankan berurutan dari root proyek:

```powershell
python scrape.py      # unduh snapshot baru ke data/raw/
python build.py       # snapshot terbaru → data/formasi.json + .csv + changes.json
python report.py      # tulis ulang report/Laporan_Formasi_SI_CASN_2026.xlsx
python verify.py      # pemeriksaan integritas; exit 0 = lolos
```

Lalu muat ulang halaman (`Ctrl+F5`).

Catatan:

- `build.py` otomatis memakai snapshot **terbaru** di `data/raw/`.
  Untuk memakai file tertentu: `python build.py --input data/raw/spf_....json`.
- `changes.json` membandingkan hasil build sekarang dengan `formasi.json`
  sebelumnya, jadi urutannya harus **scrape → build**, bukan build berulang
  tanpa scrape baru.
- `scrape.py --timeout 30` mengubah batas waktu HTTP (default 180 detik;
  payload satu event ±55 MB).
- `verify.py --data <path> --csv <path>` untuk memeriksa file lain.
- API SSCASN menolak permintaan dengan `Origin` asing (403), jadi data
  **tidak bisa** diambil langsung oleh browser pengunjung. Selalu lewat
  `scrape.py`.

## Angka acuan (invariant)

| Ukuran | Nilai |
|---|---|
| Baris formasi | 1.243 |
| Total lowongan | 4.403 |
| Instansi | 18 |
| Lokasi | 954 |
| Jenis formasi | 4 |
| Baris tanpa jobdesc | 10 (semua Kementerian Hukum) |

Sebaran lowongan: Badan Gizi Nasional 1.239 · Mahkamah Agung 716 ·
Kementerian Kehutanan 527 · Imigrasi dan Pemasyarakatan 453 · BPS 283 ·
Kementerian Hukum 276 · Kejaksaan 260.

Angka di atas hanya dicek dengan `python verify.py --strict`. Mode default
(`python verify.py`) hanya memeriksa struktur dan konsistensi internal, jadi
tidak gagal saat BKN menambah formasi. Kalau `--strict` melaporkan angka
berbeda, data sumber memang berubah — periksa `changes.json` sebelum
menyimpulkan ada bug, lalu perbarui angka acuan di `verify.py` dan README.

## Laporan Excel

`report/Laporan_Formasi_SI_CASN_2026.xlsx` berisi 6 sheet:

1. **Ringkasan** — total lowongan/formasi/instansi/lokasi, sebaran jenis, top instansi
2. **Detail Formasi** — 1.243 baris, kolom lengkap + persyaratan digabung
3. **Per Instansi** — jumlah baris & lowongan per instansi
4. **Per Lokasi** — jumlah baris & lowongan per lokasi
5. **Kualifikasi** — token pendidikan unik + frekuensi
6. **Persyaratan** — dokumen unik + jumlah formasi yang memakainya

## Keterbatasan data

- Tidak ada provinsi terstruktur; lokasi hanya berupa nama unit/instansi.
- Tidak ada jumlah pelamar atau tingkat persaingan.
- 10 formasi Kementerian Hukum tidak menyertakan jobdesc (ditampilkan sebagai
  "Tidak ada deskripsi untuk formasi ini.").
- Data masih dapat berubah sampai pengumuman final SSCASN.

## Deployment

Situs statis di GitHub Pages, disajikan dari root repo:

- URL: <https://adityaailham.github.io/formasi-scrapper/site/>
- Repo: <https://github.com/adityaailham/formasi-scrapper>
- Data: `data/formasi.json`; `site/app.js` mengambil `../data/formasi.json`.
- Aktifkan: **Settings → Pages → Deploy from a branch → `main` / `/ (root)`**.

Update data dilakukan manual dari lokal:

```powershell
python scrape.py
python build.py
python report.py
python verify.py
git add data report
git commit -m "data: perbarui formasi"
git push
```

Snapshot mentah `data/raw/*.json` tidak di-commit (lihat `.gitignore`);
hanya data bersih dan laporan Excel yang masuk repo. `scrape.py` memakai
User-Agent netral karena WAF BKN menolak UA yang mengandung `scraper`.

## Pemecahan masalah

| Gejala | Penyebab / solusi |
|---|---|
| Halaman kosong, pesan gagal memuat, 404 `formasi.json` | Server dijalankan di dalam `site/`; jalankan dari root proyek |
| Halaman dibuka dengan dobel klik `index.html` (alamat `file://`) | Browser memblokir `fetch` dari `file://`. Jalankan `python -m http.server 8000` lalu buka `http://localhost:8000/site/` |
| `scrape.py` gagal 404 `Cannot GET /api/spf` | Endpoint daftar pindah ke `/portal/api/spf/<event_id>`; skrip sudah mengambil `event_id` dari `/portal/api/event`. Jangan kembalikan ke URL lama. |
| `scrape.py` gagal 403 `bot access not allowed` | WAF BKN memblokir UA yang mengandung `scraper`, atau ada `Origin` asing. Skrip memakai UA netral dan tanpa Origin; jangan ubah ke UA bot. |
| `verify.py` exit 1 | Baca baris `FAIL` yang dicetak; bandingkan dengan `changes.json` |
| Port 8000 dipakai | `python -m http.server 8010` lalu buka port yang sesuai |
| Modal tidak muncul | Pastikan JavaScript aktif dan `data/formasi.json` termuat (cek tab Console) |
