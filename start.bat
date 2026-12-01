@echo off
setlocal

:: Pastikan selalu berada di direktori root proyek
cd /d "%~dp0"

title Formasi SI CASN 2026 - One Click Start

echo ================================================================
echo           FORMASI SI CASN 2026 - ONE CLICK START
echo ================================================================
echo.

:: 1. Periksa ketersediaan Python
where python >nul 2>&1
if errorlevel 1 goto python_not_found

:: Deteksi argumen (Port atau Flag)
set PORT=8000
set SKIP_SCRAPE=0
set SERVE_ONLY=0

:parse_args
if "%~1"=="" goto after_args
if /i "%~1"=="--skip-scrape" set SKIP_SCRAPE=1& shift& goto parse_args
if /i "%~1"=="--no-scrape" set SKIP_SCRAPE=1& shift& goto parse_args
if /i "%~1"=="--serve-only" set SERVE_ONLY=1& shift& goto parse_args
echo %~1| findstr /r "^[0-9][0-9]*$" >nul
if not errorlevel 1 set PORT=%~1
shift
goto parse_args

:after_args

if "%SERVE_ONLY%"=="1" goto skip_all_pipeline

:: 2. Scraping data terbaru dari API SSCASN BKN
if "%SKIP_SCRAPE%"=="1" (
    echo [INFO] Melewati scraping data terbaru [--skip-scrape].
    goto do_build
)

echo ----------------------------------------------------------------
echo [1/4] Mengunduh data terbaru dari SSCASN - scrape.py
echo ----------------------------------------------------------------
python scrape.py
if not errorlevel 1 goto do_build

echo.
echo [PERINGATAN] Gagal mengunduh data terbaru dari SSCASN.
echo Kemungkinan koneksi internet terputus atau WAF SSCASN membatasi akses.
echo.
set "CONTINUE_EXISTING=Y"
set /p "CONTINUE_EXISTING=Apakah ingin tetap lanjut dengan data lokal yang ada? [Y/T, default: Y]: "
if /i "%CONTINUE_EXISTING%"=="T" (
    echo.
    echo Proses dibatalkan oleh pengguna.
    pause
    exit /b 1
)

:do_build
:: 3. Build data untuk web dan CSV
echo.
echo ----------------------------------------------------------------
echo [2/4] Memproses snapshot menjadi formasi.json dan CSV - build.py
echo ----------------------------------------------------------------
python build.py
if errorlevel 1 goto build_failed

:: 4. Buat laporan Excel
echo.
echo ----------------------------------------------------------------
echo [3/4] Menghasilkan laporan Excel - report.py
echo ----------------------------------------------------------------
python report.py
if errorlevel 1 (
    echo.
    echo [PERINGATAN] Gagal membuat laporan Excel.
    echo Pastikan library openpyxl terpasang: pip install openpyxl
    echo Melanjutkan proses...
)

:: 5. Verifikasi integritas data
echo.
echo ----------------------------------------------------------------
echo [4/4] Memeriksa integritas data - verify.py
echo ----------------------------------------------------------------
python verify.py
if errorlevel 1 (
    echo.
    echo [PERINGATAN] Pemeriksaan verifikasi menemukan catatan.
)

:skip_all_pipeline
echo.
echo ================================================================
echo [SUKSES] Persiapan selesai.
echo.
echo Membuka website di browser: http://localhost:%PORT%/site/
echo Menjalankan local server di port %PORT%...
echo.
echo PETUNJUK:
echo - Jangan tutup jendela ini agar website tetap dapat diakses.
echo - Tekan Ctrl+C untuk menghentikan server jika sudah selesai.
echo ================================================================
echo.

:: Tunggu 2 detik di background lalu buka browser default
start "" cmd /c "ping 127.0.0.1 -n 3 >nul & start http://localhost:%PORT%/site/"

:: Jalankan server HTTP python dari root proyek
python -m http.server %PORT%

if errorlevel 1 goto server_failed
exit /b 0

:python_not_found
echo [ERROR] Python tidak terdeteksi di sistem atau belum masuk ke PATH.
echo Pastikan Python 3.10+ sudah terpasang.
echo Unduh Python di: https://www.python.org/downloads/
echo.
pause
exit /b 1

:build_failed
echo.
echo [ERROR] Gagal memproses data dengan build.py.
pause
exit /b 1

:server_failed
echo.
echo [ERROR] Server berhenti atau port %PORT% sedang digunakan.
echo Anda dapat mencoba port lain, contoh: start.bat 8010
echo.
pause
exit /b 1
