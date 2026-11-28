#!/usr/bin/env python3
"""Pipeline normalisasi formasi SSCASN (T2).

Membaca snapshot mentah terbaru dari ``data/raw/*.json`` (atau ``--input``),
memfilter event "Seleksi CASN Nasional 2026" dan pendidikan
"S-1 SISTEM INFORMASI", membersihkan teks HTML, lalu menulis:

- ``data/formasi.json``  : {"meta": {...}, "rows": [...]}
- ``data/formasi.csv``   : UTF-8, header, kolom sama
- ``data/changes.json``  : diff terhadap formasi.json lama (jika ada)

Hanya Python standard library. Exit code 0 sukses, 1 gagal;
pesan error informatif ke stderr.

Pemakaian:
    python build.py [--input PATH]
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SOURCE_URL = "https://api-rekrutmen.bkn.go.id/portal/api/spf"
SOURCE_PAGE = "https://sscasn.bkn.go.id/daftar-formasi/"
EVENT_NAME = "Seleksi CASN Nasional 2026"
FILTER_PENDIDIKAN = "S-1 SISTEM INFORMASI"

RAW_DIR = Path("data") / "raw"
DATA_DIR = Path("data")
FORMASI_JSON = DATA_DIR / "formasi.json"
FORMASI_CSV = DATA_DIR / "formasi.csv"
CHANGES_JSON = DATA_DIR / "changes.json"
META_SUFFIX = ".meta.json"

# Asia/Jakarta = UTC+07:00, tanpa DST.
TZ_WIB = timezone(timedelta(hours=7))

TAG_RE = re.compile(r"<[^>]*>")
WS_RE = re.compile(r"\s+")

ROW_KEYS = [
    "id",
    "instansi",
    "jabatan",
    "kode_jabatan",
    "jenis_formasi",
    "lokasi",
    "jumlah",
    "usia_min",
    "usia_max",
    "gaji_min",
    "gaji_max",
    "jobdesc",
    "persyaratan",
    "pendidikan_diterima",
]

CSV_COLUMNS = list(ROW_KEYS)

CHANGE_FIELDS = [
    "jumlah",
    "usia_min",
    "usia_max",
    "gaji_min",
    "gaji_max",
    "lokasi",
    "jabatan",
    "jenis_formasi",
    "instansi",
]


class BuildError(Exception):
    """Kesalahan pipeline: input tidak valid, snapshot hilang, atau I/O."""


def find_latest_snapshot(raw_dir: Path) -> Path:
    """Snapshot terbaru: ``*.json`` selain ``*.meta.json``, urut nama terakhir."""
    if not raw_dir.is_dir():
        raise BuildError(f"Direktori snapshot tidak ada: {raw_dir}")
    candidates = sorted(
        (
            p
            for p in raw_dir.glob("*.json")
            if p.is_file() and not p.name.endswith(META_SUFFIX)
        ),
        key=lambda p: p.name,
    )
    if not candidates:
        raise BuildError(f"Tidak ada snapshot *.json di {raw_dir}")
    return candidates[-1]


def load_snapshot(path: Path) -> list[dict]:
    """Baca snapshot JSON; kembalikan daftar baris ``data``."""
    if not path.is_file():
        raise BuildError(f"File snapshot tidak ditemukan: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise BuildError(f"Gagal membaca snapshot {path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise BuildError(f"Snapshot {path} bukan UTF-8 valid: {exc}") from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise BuildError(f"Snapshot {path} bukan JSON valid: {exc}") from exc
    if not isinstance(payload, dict):
        raise BuildError(f"Root snapshot {path} bukan objek JSON.")
    data = payload.get("data")
    if not isinstance(data, list):
        raise BuildError(f"Snapshot {path}: field 'data' bukan list.")
    return data


def split_pendidikan(value: str) -> list[str]:
    """Pecah ``nama_pendidikan`` pada ``|`` dan ``/`` di luar tanda kurung.

    Tiap token di-trim; token kosong dibuang. Teks asli dipertahankan
    (tanpa uppercase) untuk ``pendidikan_diterima``.
    """
    tokens: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in value:
        if ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch in ("|", "/") and depth == 0:
            tokens.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    tokens.append("".join(buf))
    return [t for t in (tok.strip() for tok in tokens) if t]


def normalize_token(token: str) -> str:
    """Normalisasi untuk pencocokan exact: uppercase + collapse whitespace."""
    return WS_RE.sub(" ", token).strip().upper()


def clean_text(value: object) -> str:
    """Hapus seluruh tag HTML, decode entity, rapikan whitespace.

    ``None`` -> string kosong. Tag dan entity diproses berulang sampai
    stabil (mis. ``&lt;b&gt;`` setelah decode jadi tag lalu dihapus).
    """
    if value is None:
        return ""
    text = str(value)
    prev: str | None = None
    while prev != text:
        prev = text
        text = TAG_RE.sub("", html.unescape(text))
    return WS_RE.sub(" ", text).strip()


def to_int(value: object) -> int | None:
    """Konversi ke int; kosong/tidak valid -> ``None``."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        try:
            return int(s)
        except ValueError:
            try:
                f = float(s)
            except ValueError:
                return None
            return int(f) if f.is_integer() else None
    return None


def build_row(raw: dict) -> dict:
    """Bentuk objek output per baris (urutan key sesuai kontrak T2)."""
    persyaratan_raw = raw.get("persyaratan") or []
    persyaratan: list[str] = []
    if isinstance(persyaratan_raw, list):
        for req in persyaratan_raw:
            if isinstance(req, dict):
                persyaratan.append(clean_text(req.get("nama")))
            elif isinstance(req, str):
                persyaratan.append(clean_text(req))

    nama_pendidikan = raw.get("nama_pendidikan")
    pendidikan_diterima = (
        split_pendidikan(nama_pendidikan) if isinstance(nama_pendidikan, str) else []
    )

    row = {
        "id": raw.get("id"),
        "instansi": raw.get("instansi"),
        "jabatan": raw.get("nama_jabatan"),
        "kode_jabatan": raw.get("jabatan_kode"),
        "jenis_formasi": raw.get("jenis_formasi"),
        "lokasi": raw.get("lokasi_formasi"),
        "jumlah": to_int(raw.get("jumlah")),
        "usia_min": to_int(raw.get("usia_min")),
        "usia_max": to_int(raw.get("usia_max")),
        "gaji_min": to_int(raw.get("penghasilan_min")),
        "gaji_max": to_int(raw.get("penghasilan_max")),
        "jobdesc": clean_text(raw.get("jobdesc")),
        "persyaratan": persyaratan,
        "pendidikan_diterima": pendidikan_diterima,
    }
    # Jamin urutan key persis seperti kontrak.
    return {key: row[key] for key in ROW_KEYS}


def select_rows(data: list[dict]) -> list[dict]:
    """Filter event + pendidikan exact, bentuk baris, urutkan output."""
    rows: list[dict] = []
    for raw in data:
        if not isinstance(raw, dict):
            continue
        if raw.get("nama_event") != EVENT_NAME:
            continue
        nama_pendidikan = raw.get("nama_pendidikan")
        if not isinstance(nama_pendidikan, str):
            continue
        tokens = split_pendidikan(nama_pendidikan)
        if not any(normalize_token(t) == FILTER_PENDIDIKAN for t in tokens):
            continue
        rows.append(build_row(raw))

    def sort_key(row: dict) -> tuple:
        jumlah = row["jumlah"]
        return (
            -(jumlah if isinstance(jumlah, int) else -1),
            row["instansi"] if isinstance(row["instansi"], str) else "",
            row["lokasi"] if isinstance(row["lokasi"], str) else "",
        )

    rows.sort(key=sort_key)
    return rows


def compute_changes(old_rows: list[dict], new_rows: list[dict], generated_at: str) -> dict:
    """Diff old vs new berdasarkan ``id`` untuk field yang dibandingkan."""
    old_by_id = {r["id"]: r for r in old_rows if isinstance(r, dict) and r.get("id") is not None}
    new_by_id = {r["id"]: r for r in new_rows if r.get("id") is not None}

    added = sorted(rid for rid in new_by_id if rid not in old_by_id)
    removed = sorted(rid for rid in old_by_id if rid not in new_by_id)
    changed: list[dict] = []
    for rid in sorted(new_by_id):
        if rid not in old_by_id:
            continue
        old_row = old_by_id[rid]
        new_row = new_by_id[rid]
        fields = [f for f in CHANGE_FIELDS if old_row.get(f) != new_row.get(f)]
        if fields:
            changed.append({"id": rid, "fields": fields})

    return {
        "generated_at": generated_at,
        "added": added,
        "removed": removed,
        "changed": changed,
    }


def read_old_rows(path: Path) -> list[dict]:
    """Baca rows dari formasi.json lama; kosong jika file belum ada."""
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise BuildError(f"Gagal membaca {path}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise BuildError(f"File lama {path} bukan UTF-8 valid: {exc}") from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise BuildError(f"File lama {path} bukan JSON valid: {exc}") from exc
    if not isinstance(payload, dict):
        raise BuildError(f"File lama {path}: root bukan objek JSON.")
    rows = payload.get("rows", [])
    if not isinstance(rows, list):
        raise BuildError(f"File lama {path}: field 'rows' bukan list.")
    return rows


def csv_cell(value: object) -> object:
    """Nilai sel CSV; list digabung ' | ', None -> string kosong."""
    if value is None:
        return ""
    if isinstance(value, list):
        return " | ".join(str(v) for v in value)
    return value


def write_csv(path: Path, rows: list[dict]) -> None:
    """Tulis CSV UTF-8 dengan header dan urutan kolom kontrak T2."""
    try:
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(CSV_COLUMNS)
            for row in rows:
                writer.writerow([csv_cell(row.get(col)) for col in CSV_COLUMNS])
    except OSError as exc:
        raise BuildError(f"Gagal menulis {path}: {exc}") from exc


def write_json(path: Path, payload: dict) -> None:
    """Tulis JSON UTF-8, indent=2, ensure_ascii=False."""
    try:
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    except OSError as exc:
        raise BuildError(f"Gagal menulis {path}: {exc}") from exc


def build_parser() -> argparse.ArgumentParser:
    """Bangun parser CLI."""
    parser = argparse.ArgumentParser(
        description=(
            "Normalisasi snapshot SSCASN -> formasi.json + formasi.csv + "
            "changes.json (filter event CASN 2026 + S-1 Sistem Informasi)."
        )
    )
    parser.add_argument(
        "--input",
        default=None,
        help="Path snapshot mentah; default snapshot terbaru di data/raw/.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point; kembalikan exit code 0/1."""
    args = build_parser().parse_args(argv)
    try:
        snapshot = Path(args.input) if args.input else find_latest_snapshot(RAW_DIR)
        data = load_snapshot(snapshot)

        rows = select_rows(data)

        # Baca formasi.json LAMA sebelum menimpa, untuk diff changes.json.
        # Jika belum ada file lama, ketiga array kosong.
        old_exists = FORMASI_JSON.is_file()
        old_rows = read_old_rows(FORMASI_JSON) if old_exists else None

        generated_at = datetime.now(TZ_WIB).isoformat()
        total_lowongan = sum(r["jumlah"] for r in rows if isinstance(r["jumlah"], int))

        meta = {
            "generated_at": generated_at,
            "source": SOURCE_URL,
            "source_page": SOURCE_PAGE,
            "event": EVENT_NAME,
            "filter_pendidikan": FILTER_PENDIDIKAN,
            "final": False,
            "total_rows": len(rows),
            "total_lowongan": total_lowongan,
            "snapshot": snapshot.name,
        }

        DATA_DIR.mkdir(parents=True, exist_ok=True)
        write_json(FORMASI_JSON, {"meta": meta, "rows": rows})
        write_csv(FORMASI_CSV, rows)
        if old_rows is None:
            changes = {
                "generated_at": generated_at,
                "added": [],
                "removed": [],
                "changed": [],
            }
        else:
            changes = compute_changes(old_rows, rows, generated_at)
        write_json(CHANGES_JSON, changes)
    except BuildError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"ERROR: gagal membaca/menulis file: {exc}", file=sys.stderr)
        return 1

    n_instansi = len({r["instansi"] for r in rows})
    n_lokasi = len({r["lokasi"] for r in rows})
    n_jenis = len({r["jenis_formasi"] for r in rows})

    print(
        f"OK total_rows={len(rows)} total_lowongan={total_lowongan} "
        f"instansi={n_instansi} lokasi={n_lokasi} jenis_formasi={n_jenis}"
    )
    print(f"OK formasi_json={FORMASI_JSON}")
    print(f"OK formasi_csv={FORMASI_CSV}")
    print(f"OK changes={CHANGES_JSON}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
