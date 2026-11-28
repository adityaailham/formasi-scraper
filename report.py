#!/usr/bin/env python3
"""T6 - Generate Excel report for SSCASN formasi data.

Reads ``data/formasi.json`` and writes
``report/Laporan_Formasi_SI_CASN_2026.xlsx`` with six sheets:

1. Ringkasan
2. Detail Formasi
3. Per Instansi
4. Per Lokasi
5. Kualifikasi
6. Persyaratan

Only external dependency: openpyxl. UTF-8, pathlib, no absolute paths.
Exit code 0 on success, 1 on error (informative message on stderr).
"""

from __future__ import annotations

import html
import json
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
except ImportError as exc:  # pragma: no cover - environment error
    sys.stderr.write(
        "ERROR: openpyxl tidak terpasang. Jalankan: python -m pip install openpyxl\n"
        f"Detail: {exc}\n"
    )
    raise SystemExit(1)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Relative paths only (no absolute paths); run from the project root.
INPUT_PATH = Path("data") / "formasi.json"
OUTPUT_PATH = Path("report") / "Laporan_Formasi_SI_CASN_2026.xlsx"

SHEET_SUMMARY = "Ringkasan"
SHEET_DETAIL = "Detail Formasi"
SHEET_INSTANSI = "Per Instansi"
SHEET_LOKASI = "Per Lokasi"
SHEET_KUALIFIKASI = "Kualifikasi"
SHEET_PERSYARATAN = "Persyaratan"

TITLE = "Laporan Formasi SI CASN 2026"
STATUS_FINAL = "Data final"
STATUS_NOT_FINAL = "Data belum final"
EMPTY_JOBDESC = "Tidak ada deskripsi"
JOIN_SEP = " | "

HEADER_FILL = PatternFill(patternType="solid", fgColor="269DD8")
HEADER_FONT = Font(color="FFFFFF", bold=True)
TOP_ALIGN = Alignment(vertical="top", wrap_text=True)
TITLE_FONT = Font(bold=True)

FMT_INT = "#,##0"
FMT_RUPIAH = '"Rp"#,##0'

MAX_COL_WIDTH = 60
MIN_COL_WIDTH = 8

# WIB = Western Indonesian Time, UTC+7 (no DST).
WIB = timezone(timedelta(hours=7), name="WIB")

INDONESIAN_MONTHS = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]

DETAIL_HEADERS = [
    "No", "Instansi", "Jabatan", "Kode Jabatan", "Jenis Formasi", "Lokasi",
    "Jumlah", "Usia Min", "Usia Max", "Gaji Min", "Gaji Max",
    "Deskripsi Pekerjaan", "Persyaratan", "Pendidikan Diterima",
]

# HTML tag pattern (defensive; source data is expected to be plain text).
_HTML_TAG_RE = re.compile(
    r"<!--.*?-->|<!\[CDATA\[.*?\]\]>|<!\s*[^>]*>|<\?[^>]*\?>|<\s*/?\s*[a-zA-Z][^>]*>",
    re.IGNORECASE | re.DOTALL,
)

REQUIRED_ROW_KEYS = (
    "instansi", "jabatan", "kode_jabatan", "jenis_formasi", "lokasi",
    "jumlah", "usia_min", "usia_max", "gaji_min", "gaji_max", "jobdesc",
    "persyaratan", "pendidikan_diterima",
)


class ReportError(Exception):
    """Informative, user-facing error."""


# ---------------------------------------------------------------------------
# Cleaning / parsing helpers
# ---------------------------------------------------------------------------

def clean_text(value: Any) -> str:
    """Convert to str, strip HTML tags, unescape HTML entities, no HTML output."""
    if value is None:
        return ""
    text = str(value)
    text = _HTML_TAG_RE.sub("", text)
    text = html.unescape(text)
    text = _HTML_TAG_RE.sub("", text)  # in case unescaping produced a tag
    return text


def clean_token(value: Any) -> str:
    """Clean a token and trim surrounding whitespace."""
    return clean_text(value).strip()


def to_int(value: Any, field: str, where: str) -> int:
    """Coerce to int with informative error."""
    if isinstance(value, bool):
        raise ReportError(f"{where}: field '{field}' harus angka, dapat boolean: {value!r}")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value.is_integer():
            return int(value)
        raise ReportError(f"{where}: field '{field}' harus bilangan bulat, dapat: {value!r}")
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            raise ReportError(f"{where}: field '{field}' harus angka, dapat: {value!r}") from None
    raise ReportError(f"{where}: field '{field}' harus angka, dapat: {value!r}")


def format_wib(value: Any) -> str:
    """Format meta.generated_at as '28 November 2026, 10.00 WIB' (WIB, UTC+7)."""
    if value is None:
        raise ReportError("meta.generated_at kosong; tidak bisa memformat waktu data.")
    text = str(value).strip()
    if not text:
        raise ReportError("meta.generated_at kosong; tidak bisa memformat waktu data.")
    iso = text
    if iso.endswith(("Z", "z")):
        iso = iso[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError as exc:
        raise ReportError(
            f"meta.generated_at tidak bisa diparse sebagai ISO-8601: {value!r} ({exc})"
        ) from None
    if dt.tzinfo is not None:
        dt = dt.astimezone(WIB)  # convert to WIB
    else:
        dt = dt.replace(tzinfo=WIB)  # assume already WIB; no shift
    month = INDONESIAN_MONTHS[dt.month - 1]
    return f"{dt.day} {month} {dt.year}, {dt.hour:02d}.{dt.minute:02d} WIB"


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

def load_formasi(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Load and validate data/formasi.json; return (meta, normalized_rows)."""
    if not path.is_file():
        raise ReportError(f"File input tidak ditemukan: {path}")
    try:
        raw_text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ReportError(f"Gagal membaca file input {path}: {exc}") from None
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ReportError(f"JSON tidak valid di {path}: {exc}") from None

    if not isinstance(data, dict):
        raise ReportError(f"Struktur JSON tidak valid: root harus object, dapat {type(data).__name__}.")
    meta = data.get("meta")
    if not isinstance(meta, dict):
        raise ReportError("Field 'meta' harus object.")
    rows = data.get("rows")
    if not isinstance(rows, list):
        raise ReportError("Field 'rows' harus list.")

    normalized: list[dict[str, Any]] = []
    for idx, row in enumerate(rows, start=1):
        where = f"rows[{idx - 1}]"
        if not isinstance(row, dict):
            raise ReportError(f"{where}: harus object, dapat {type(row).__name__}.")
        missing = [k for k in REQUIRED_ROW_KEYS if k not in row]
        if missing:
            raise ReportError(f"{where}: field wajib hilang: {', '.join(missing)}")

        persyaratan_raw = row["persyaratan"]
        pendidikan_raw = row["pendidikan_diterima"]
        if not isinstance(persyaratan_raw, list):
            raise ReportError(f"{where}.persyaratan: harus list.")
        if not isinstance(pendidikan_raw, list):
            raise ReportError(f"{where}.pendidikan_diterima: harus list.")

        persyaratan = [p for p in (clean_text(p) for p in persyaratan_raw) if p.strip()]
        pendidikan = [t for t in (clean_token(t) for t in pendidikan_raw) if t]

        normalized.append({
            "id": clean_text(row.get("id", "")),
            "instansi": clean_token(row["instansi"]),
            "jabatan": clean_text(row["jabatan"]).strip(),
            "kode_jabatan": clean_token(row["kode_jabatan"]),
            "jenis_formasi": clean_token(row["jenis_formasi"]),
            "lokasi": clean_token(row["lokasi"]),
            "jumlah": to_int(row["jumlah"], "jumlah", where),
            "usia_min": to_int(row["usia_min"], "usia_min", where),
            "usia_max": to_int(row["usia_max"], "usia_max", where),
            "gaji_min": to_int(row["gaji_min"], "gaji_min", where),
            "gaji_max": to_int(row["gaji_max"], "gaji_max", where),
            "jobdesc": clean_text(row["jobdesc"]).strip(),
            "persyaratan": persyaratan,
            "pendidikan_diterima": pendidikan,
        })
    return meta, normalized


# ---------------------------------------------------------------------------
# Sheet helpers
# ---------------------------------------------------------------------------

def style_header(ws, row_idx: int, ncols: int) -> None:
    for col in range(1, ncols + 1):
        cell = ws.cell(row=row_idx, column=col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = TOP_ALIGN


def apply_common_formatting(ws, ncols: int) -> None:
    """Wrap text + vertical top for every cell."""
    for row in ws.iter_rows(min_col=1, max_col=ncols):
        for cell in row:
            cell.alignment = TOP_ALIGN


def set_number_format(ws, col_idx: int, first_data_row: int, last_row: int, fmt: str) -> None:
    for r in range(first_data_row, last_row + 1):
        ws.cell(row=r, column=col_idx).number_format = fmt


def autosize_columns(ws, ncols: int, max_width: int = MAX_COL_WIDTH) -> None:
    """Set column widths automatically, capped at max_width."""
    widths = {c: MIN_COL_WIDTH for c in range(1, ncols + 1)}
    for row in ws.iter_rows(min_col=1, max_col=ncols):
        for cell in row:
            value = cell.value
            if value is None:
                continue
            text = str(value)
            if not text:
                continue
            lines = text.splitlines() or [""]
            longest = max(len(line) for line in lines)
            needed = longest + 2
            col = cell.column
            if needed > widths.get(col, MIN_COL_WIDTH):
                widths[col] = needed
    for col in range(1, ncols + 1):
        width = min(max_width, max(MIN_COL_WIDTH, widths.get(col, MIN_COL_WIDTH)))
        ws.column_dimensions[get_column_letter(col)].width = width


def finalize_table_sheet(ws, header_row: int, ncols: int, last_row: int) -> None:
    """Freeze pane at header, autofilter, wrap/top alignment, autosize."""
    ws.freeze_panes = f"A{header_row + 1}"
    last_col = get_column_letter(ncols)
    ws.auto_filter.ref = f"A{header_row}:{last_col}{last_row}"
    apply_common_formatting(ws, ncols)
    autosize_columns(ws, ncols)


def write_row(ws, row_idx: int, values: list[Any]) -> None:
    for col_idx, value in enumerate(values, start=1):
        ws.cell(row=row_idx, column=col_idx, value=value)


# ---------------------------------------------------------------------------
# Sheet builders
# ---------------------------------------------------------------------------

def build_summary(wb, meta: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    ws = wb.active
    ws.title = SHEET_SUMMARY
    ncols = 4

    total_lowongan = sum(r["jumlah"] for r in rows)
    total_formasi = len(rows)
    instansi_names = sorted({r["instansi"] for r in rows})
    lokasi_names = sorted({r["lokasi"] for r in rows})

    # Judul (merged + bold)
    ws.cell(row=1, column=1, value=TITLE)
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    ws.cell(row=1, column=1).font = TITLE_FONT
    ws.cell(row=1, column=1).alignment = TOP_ALIGN

    # Sumber, waktu data, status
    source = clean_text(meta.get("source", "")) or clean_text(meta.get("source_page", ""))
    waktu_data = format_wib(meta.get("generated_at"))
    status = STATUS_FINAL if meta.get("final") else STATUS_NOT_FINAL
    write_row(ws, 2, ["Sumber", source])
    write_row(ws, 3, ["Waktu Data", waktu_data])
    write_row(ws, 4, ["Status", status])

    r = 6
    first_table_header_row = r

    # --- Tabel ringkas ---
    write_row(ws, r, ["Metrik", "Nilai"])
    style_header(ws, r, 2)
    r += 1
    summary_rows = [
        ("Total Lowongan", total_lowongan),
        ("Jumlah Formasi", total_formasi),
        ("Instansi", len(instansi_names)),
        ("Lokasi", len(lokasi_names)),
    ]
    summary_first = r
    for label, value in summary_rows:
        write_row(ws, r, [label, value])
        ws.cell(row=r, column=2).number_format = FMT_INT
        r += 1
    summary_last = r - 1
    r += 1

    # --- Sebaran jenis formasi ---
    jenis_counter: Counter[str] = Counter()
    for row in rows:
        jenis_counter[row["jenis_formasi"]] += 1
    jenis_totals: Counter[str] = Counter()
    for row in rows:
        jenis_totals[row["jenis_formasi"]] += row["jumlah"]
    jenis_rows = sorted(
        jenis_counter.keys(),
        key=lambda j: (-jenis_totals[j], j),
    )
    write_row(ws, r, ["Jenis Formasi", "Jumlah Baris", "Total Lowongan"])
    style_header(ws, r, 3)
    r += 1
    for jenis in jenis_rows:
        write_row(ws, r, [jenis, jenis_counter[jenis], jenis_totals[jenis]])
        ws.cell(row=r, column=2).number_format = FMT_INT
        ws.cell(row=r, column=3).number_format = FMT_INT
        r += 1
    r += 1

    # --- Top instansi (urut total lowongan desc) ---
    instansi_agg = aggregate(rows, key=lambda x: x["instansi"])
    write_row(ws, r, ["Instansi", "Jumlah Baris", "Total Lowongan"])
    style_header(ws, r, 3)
    r += 1
    for name, count, total in instansi_agg:
        write_row(ws, r, [name, count, total])
        ws.cell(row=r, column=2).number_format = FMT_INT
        ws.cell(row=r, column=3).number_format = FMT_INT
        r += 1

    # Freeze pane di baris header (tabel pertama) + autofilter.
    ws.freeze_panes = f"A{first_table_header_row + 1}"
    ws.auto_filter.ref = f"A{first_table_header_row}:B{summary_last}"
    apply_common_formatting(ws, ncols)
    autosize_columns(ws, ncols)


def aggregate(rows: list[dict[str, Any]], key) -> list[tuple[str, int, int]]:
    """Return sorted [(name, count, total_lowongan)] sorted total desc, name asc."""
    counts: Counter[str] = Counter()
    totals: Counter[str] = Counter()
    for row in rows:
        name = key(row)
        counts[name] += 1
        totals[name] += row["jumlah"]
    names = list(counts.keys())
    names.sort(key=lambda n: (-totals[n], n))
    return [(n, counts[n], totals[n]) for n in names]


def build_detail(wb, rows: list[dict[str, Any]]) -> None:
    ws = wb.create_sheet(SHEET_DETAIL)
    ncols = len(DETAIL_HEADERS)
    header_row = 1

    write_row(ws, header_row, DETAIL_HEADERS)
    style_header(ws, header_row, ncols)

    r = header_row + 1
    for no, row in enumerate(rows, start=1):
        jobdesc = row["jobdesc"] if row["jobdesc"].strip() else EMPTY_JOBDESC
        persyaratan = JOIN_SEP.join(row["persyaratan"])
        pendidikan = JOIN_SEP.join(row["pendidikan_diterima"])
        write_row(ws, r, [
            no,
            row["instansi"],
            row["jabatan"],
            row["kode_jabatan"],
            row["jenis_formasi"],
            row["lokasi"],
            row["jumlah"],
            row["usia_min"],
            row["usia_max"],
            row["gaji_min"],
            row["gaji_max"],
            jobdesc,
            persyaratan,
            pendidikan,
        ])
        r += 1
    last_row = r - 1

    set_number_format(ws, 7, header_row + 1, last_row, FMT_INT)    # Jumlah
    set_number_format(ws, 8, header_row + 1, last_row, FMT_INT)    # Usia Min
    set_number_format(ws, 9, header_row + 1, last_row, FMT_INT)    # Usia Max
    set_number_format(ws, 10, header_row + 1, last_row, FMT_RUPIAH)  # Gaji Min
    set_number_format(ws, 11, header_row + 1, last_row, FMT_RUPIAH)  # Gaji Max

    finalize_table_sheet(ws, header_row, ncols, last_row)


def build_per_instansi(wb, rows: list[dict[str, Any]]) -> None:
    ws = wb.create_sheet(SHEET_INSTANSI)
    _build_aggregate_sheet(
        ws,
        headers=["Instansi", "Jumlah Formasi", "Total Lowongan"],
        agg=aggregate(rows, key=lambda x: x["instansi"]),
    )


def build_per_lokasi(wb, rows: list[dict[str, Any]]) -> None:
    ws = wb.create_sheet(SHEET_LOKASI)
    _build_aggregate_sheet(
        ws,
        headers=["Lokasi", "Jumlah Formasi", "Total Lowongan"],
        agg=aggregate(rows, key=lambda x: x["lokasi"]),
    )


def _build_aggregate_sheet(ws, headers: list[str], agg: list[tuple[str, int, int]]) -> None:
    ncols = len(headers)
    header_row = 1
    write_row(ws, header_row, headers)
    style_header(ws, header_row, ncols)
    r = header_row + 1
    for name, count, total in agg:
        write_row(ws, r, [name, count, total])
        r += 1
    last_row = r - 1
    set_number_format(ws, 2, header_row + 1, last_row, FMT_INT)
    set_number_format(ws, 3, header_row + 1, last_row, FMT_INT)
    finalize_table_sheet(ws, header_row, ncols, last_row)


def build_kualifikasi(wb, rows: list[dict[str, Any]]) -> None:
    ws = wb.create_sheet(SHEET_KUALIFIKASI)
    # Frekuensi formasi yang mencantumkan token (unik per baris formasi).
    freq: Counter[str] = Counter()
    for row in rows:
        for token in set(row["pendidikan_diterima"]):
            freq[token] += 1
    ordered = sorted(freq.keys(), key=lambda t: (-freq[t], t))

    headers = ["Pendidikan", "Frekuensi"]
    ncols = len(headers)
    header_row = 1
    write_row(ws, header_row, headers)
    style_header(ws, header_row, ncols)
    r = header_row + 1
    for token in ordered:
        write_row(ws, r, [token, freq[token]])
        r += 1
    last_row = r - 1
    set_number_format(ws, 2, header_row + 1, last_row, FMT_INT)
    finalize_table_sheet(ws, header_row, ncols, last_row)


def build_persyaratan(wb, rows: list[dict[str, Any]]) -> None:
    ws = wb.create_sheet(SHEET_PERSYARATAN)
    # Dokumen unik (sama persis); hitung baris formasi yang memuatnya.
    freq: Counter[str] = Counter()
    for row in rows:
        for doc in set(row["persyaratan"]):
            freq[doc] += 1
    ordered = sorted(freq.keys(), key=lambda d: (-freq[d], d))

    headers = ["Dokumen", "Jumlah Formasi"]
    ncols = len(headers)
    header_row = 1
    write_row(ws, header_row, headers)
    style_header(ws, header_row, ncols)
    r = header_row + 1
    for doc in ordered:
        write_row(ws, r, [doc, freq[doc]])
        r += 1
    last_row = r - 1
    set_number_format(ws, 2, header_row + 1, last_row, FMT_INT)
    finalize_table_sheet(ws, header_row, ncols, last_row)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def generate_report(input_path: Path, output_path: Path) -> Path:
    meta, rows = load_formasi(input_path)

    wb = openpyxl.Workbook()
    build_summary(wb, meta, rows)
    build_detail(wb, rows)
    build_per_instansi(wb, rows)
    build_per_lokasi(wb, rows)
    build_kualifikasi(wb, rows)
    build_persyaratan(wb, rows)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        wb.save(output_path)
    except OSError as exc:
        raise ReportError(f"Gagal menulis file output {output_path}: {exc}") from None
    return output_path


def main(argv: list[str] | None = None) -> int:
    try:
        out = generate_report(INPUT_PATH, OUTPUT_PATH)
    except ReportError as exc:
        sys.stderr.write(f"ERROR: {exc}\n")
        return 1
    except Exception as exc:  # noqa: BLE001 - report any unexpected failure clearly
        sys.stderr.write(f"ERROR: terjadi kesalahan tak terduga: {exc!r}\n")
        return 1
    sys.stdout.write(f"OK: laporan dibuat di {out.as_posix()}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
