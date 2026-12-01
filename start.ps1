# Formasi SI CASN 2026 - One-Click Start (PowerShell)
param (
    [int]$Port = 8000,
    [switch]$SkipScrape,
    [switch]$ServeOnly
)

$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot

Write-Host "================================================================" -ForegroundColor Cyan
Write-Host "          FORMASI SI CASN 2026 - ONE CLICK START               " -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Cek Python
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "[ERROR] Python tidak ditemukan di PATH." -ForegroundColor Red
    Write-Host "Pastikan Python 3.10+ sudah terpasang." -ForegroundColor Yellow
    Write-Host "Unduh di: https://www.python.org/downloads/"
    Read-Host "Tekan Enter untuk keluar..."
    exit 1
}

if ($ServeOnly) {
    Write-Host "[INFO] Mode serve-only aktif. Melewati proses pembaruan data..." -ForegroundColor Cyan
} else {
    # 2. Scraping
    if ($SkipScrape) {
        Write-Host "[INFO] Melewati scraping data terbaru (-SkipScrape)." -ForegroundColor Cyan
    } else {
        Write-Host "----------------------------------------------------------------" -ForegroundColor DarkGray
        Write-Host "[1/4] Mengunduh data terbaru dari SSCASN (scrape.py)..." -ForegroundColor Yellow
        Write-Host "----------------------------------------------------------------" -ForegroundColor DarkGray
        python scrape.py
        if ($LASTEXITCODE -ne 0) {
            Write-Host ""
            Write-Host "[PERINGATAN] Gagal mengunduh data terbaru dari SSCASN." -ForegroundColor Yellow
            $lanjut = Read-Host "Apakah ingin tetap lanjut dengan data lokal yang ada? (Y/T) [Y]"
            if ($lanjut -eq 'T' -or $lanjut -eq 't') {
                Write-Host "Proses dibatalkan oleh pengguna." -ForegroundColor Red
                exit 1
            }
        }
    }

    # 3. Build
    Write-Host ""
    Write-Host "----------------------------------------------------------------" -ForegroundColor DarkGray
    Write-Host "[2/4] Memproses snapshot menjadi formasi.json & CSV (build.py)..." -ForegroundColor Yellow
    Write-Host "----------------------------------------------------------------" -ForegroundColor DarkGray
    python build.py
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Gagal memproses data dengan build.py." -ForegroundColor Red
        Read-Host "Tekan Enter untuk keluar..."
        exit 1
    }

    # 4. Report
    Write-Host ""
    Write-Host "----------------------------------------------------------------" -ForegroundColor DarkGray
    Write-Host "[3/4] Menghasilkan laporan Excel (report.py)..." -ForegroundColor Yellow
    Write-Host "----------------------------------------------------------------" -ForegroundColor DarkGray
    python report.py
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[PERINGATAN] Gagal membuat laporan Excel (pastikan openpyxl terpasang: pip install openpyxl)." -ForegroundColor Yellow
    }

    # 5. Verify
    Write-Host ""
    Write-Host "----------------------------------------------------------------" -ForegroundColor DarkGray
    Write-Host "[4/4] Memeriksa integritas data (verify.py)..." -ForegroundColor Yellow
    Write-Host "----------------------------------------------------------------" -ForegroundColor DarkGray
    python verify.py
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[PERINGATAN] Verifikasi menemukan catatan pada data." -ForegroundColor Yellow
    }
}

# 6. Buka browser & jalankan server
Write-Host ""
Write-Host "================================================================" -ForegroundColor Green
Write-Host "[SUKSES] Persiapan selesai." -ForegroundColor Green
Write-Host ""
Write-Host "Membuka website di browser: http://localhost:$Port/site/" -ForegroundColor Cyan
Write-Host "Menjalankan local server di port $Port..." -ForegroundColor Cyan
Write-Host ""
Write-Host "PETUNJUK:" -ForegroundColor White
Write-Host "- Jangan tutup jendela ini agar website tetap dapat diakses." -ForegroundColor White
Write-Host "- Tekan Ctrl+C untuk menghentikan server jika sudah selesai." -ForegroundColor White
Write-Host "================================================================" -ForegroundColor Green
Write-Host ""

Start-Job -ScriptBlock {
    param($u)
    Start-Sleep -Seconds 2
    Start-Process $u
} -ArgumentList "http://localhost:$Port/site/" | Out-Null

python -m http.server $Port
