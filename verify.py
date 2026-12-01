#!/usr/bin/env python3
"""Verify output pipeline formasi SSCASN (tiket T7).

Validasi `data/formasi.json` + `data/formasi.csv`, kumpulkan SEMUA kegagalan
(tidak fail-fast), cetak tabel ringkas per pemeriksaan, lalu:
  exit 0 + "SEMUA PEMERIKSAAN LOLOS" bila semua OK
  exit 1 + "N PEMERIKSAAN GAGAL"     bila ada kegagalan

CLI opsional: --data PATH (default data/formasi.json), --csv PATH (default data/formasi.csv),
--strict untuk ikut mengecek angka acuan (total baris/lowongan, instansi, lokasi,
jenis formasi) sesuai konstanta EXPECTED_* (default: hanya struktural).
Python 3.15, stdlib saja.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta

# --- Konstanta acuan -------------------------------------------------------
EXPECTED_TOTAL_ROWS = 1243
EXPECTED_TOTAL_LOWONGAN = 4403
EXPECTED_EVENT = "Seleksi CASN Nasional 2026"
EXPECTED_FILTER_PENDIDIKAN = "S-1 SISTEM INFORMASI"
EXPECTED_INSTANSI = 18
EXPECTED_LOKASI = 954
EXPECTED_JENIS_FORMASI = 4
EXPECTED_TZ_OFFSET = timedelta(hours=7)

# field wajib tidak None (jobdesc boleh string kosong)
REQUIRED_NOT_NONE = (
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
)

CSV_HEADER = [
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

HTML_TAG_RE = re.compile(r"<[^>]+>")
HTML_ENTITY_RE = re.compile(
    r"&(?:amp|lt|gt|quot|apos|#\d+|#[xX][0-9a-fA-F]+);", re.IGNORECASE
)

DEFAULT_DATA = os.path.join("data", "formasi.json")
DEFAULT_CSV = os.path.join("data", "formasi.csv")


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


def _numeric(v: object) -> bool:
    """int/float nyata (bool ditolak)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _short(text: object, width: int = 100) -> str:
    s = " ".join(str(text).split())
    if len(s) > width:
        s = s[: width - 3] + "..."
    return s


def _scan_clean(rows: list) -> tuple[list[str], list[str]]:
    """Kumpulkan id baris yang mengandung tag HTML / entity HTML tersisa."""
    tag_hits: list[str] = []
    entity_hits: list[str] = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        rid = str(row.get("id") or f"#{idx}")
        parts: list[str] = []
        jobdesc = row.get("jobdesc")
        if isinstance(jobdesc, str):
            parts.append(jobdesc)
        persyaratan = row.get("persyaratan")
        if isinstance(persyaratan, list):
            parts.extend(s for s in persyaratan if isinstance(s, str))
        blob = "\n".join(parts)
        if HTML_TAG_RE.search(blob):
            tag_hits.append(rid)
        if HTML_ENTITY_RE.search(blob):
            entity_hits.append(rid)
    return tag_hits, entity_hits


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validasi output pipeline formasi SSCASN (data/formasi.json + data/formasi.csv)."
    )
    parser.add_argument("--data", default=DEFAULT_DATA, help="path JSON formasi (default data/formasi.json)")
    parser.add_argument("--csv", default=DEFAULT_CSV, help="path CSV formasi (default data/formasi.csv)")
    parser.add_argument("--strict", action="store_true", help="cek juga angka acuan EXPECTED_* (total baris/lowongan, instansi, lokasi, jenis)")
    args = parser.parse_args(argv)

    # konsol Windows aman untuk output non-ASCII
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

    results: list[Check] = []

    def add(name: str, ok: bool, detail: object = "") -> None:
        results.append(Check(name=name, ok=bool(ok), detail=_short(detail)))

    def guarded(name: str, fn) -> None:
        """Jalankan satu pemeriksaan terisolasi; kegagalan dikumpulkan, tidak fail-fast."""
        try:
            ok, detail = fn()
        except Exception as e:  # noqa: BLE001 - semua kegagalan dikumpulkan
            add(name, False, f"error: {e}")
        else:
            add(name, ok, detail)

    # ================= 1. data/formasi.json ada, JSON valid, root object, meta+rows benar =================
    data_path = args.data
    data: object = None

    file_ok = os.path.isfile(data_path)
    add("1.json.file_ada", file_ok, data_path if file_ok else f"tidak ada file: {data_path}")

    if file_ok:
        try:
            with open(data_path, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError, OSError) as e:
            add("1.json.valid", False, f"JSON tidak valid: {e}")
        else:
            root_ok = isinstance(data, dict)
            add("1.json.valid", root_ok, "JSON valid, root object" if root_ok else f"JSON valid tapi root bukan object: {type(data).__name__}")
    else:
        add("1.json.valid", False, "tidak bisa memeriksa: file tidak ada")

    meta = data.get("meta") if isinstance(data, dict) else None
    rows = data.get("rows") if isinstance(data, dict) else None

    meta_ok = isinstance(meta, dict)
    rows_ok = isinstance(rows, list)
    add("1.meta.tipe", meta_ok, "meta object" if meta_ok else f"meta bukan object: {type(meta).__name__}")
    add("1.rows.tipe", rows_ok, f"rows list ({len(rows)} elemen)" if rows_ok else f"rows bukan list: {type(rows).__name__}")

    if rows_ok:
        non_dict = [i for i, r in enumerate(rows) if not isinstance(r, dict)]
        add("1.rows.elemen_objek", not non_dict, "semua elemen object" if not non_dict else f"elemen bukan object di index {non_dict[:5]}")
    else:
        add("1.rows.elemen_objek", False, "tidak bisa memeriksa: rows bukan list")

    # dict_rows: hanya elemen object, dipakai pemeriksaan isi
    dict_rows: list = [r for r in rows if isinstance(r, dict)] if rows_ok else []

    def need_meta() -> dict:
        if not meta_ok:
            raise ValueError("meta tidak tersedia/bukan object")
        return meta  # type: ignore[return-value]

    def need_rows() -> list:
        if not rows_ok:
            raise ValueError("rows tidak tersedia/bukan list")
        return rows  # type: ignore[return-value]

    # ================= 2. totals =================
    def chk_total_rows_expected():
        m = need_meta()
        v = m.get("total_rows")
        return v == EXPECTED_TOTAL_ROWS, f"total_rows={v!r} diharapkan={EXPECTED_TOTAL_ROWS}"

    def chk_total_rows_len():
        m = need_meta()
        r = need_rows()
        v = m.get("total_rows")
        return v == len(r), f"total_rows={v!r} len(rows)={len(r)}"

    def chk_total_lowongan_expected():
        m = need_meta()
        v = m.get("total_lowongan")
        return v == EXPECTED_TOTAL_LOWONGAN, f"total_lowongan={v!r} diharapkan={EXPECTED_TOTAL_LOWONGAN}"

    def chk_total_lowongan_sum():
        m = need_meta()
        r = need_rows()
        bad = [i for i, row in enumerate(r) if not isinstance(row, dict) or not _numeric(row.get("jumlah"))]
        if bad:
            return False, f"total_lowongan tidak bisa dijumlahkan; jumlah bukan angka di index {bad[:5]}"
        total = sum(row["jumlah"] for row in r if isinstance(row, dict))
        v = m.get("total_lowongan")
        return v == total, f"total_lowongan={v!r} sum(jumlah)={total}"

    if args.strict:
        guarded(f"2.meta.total_rows == {EXPECTED_TOTAL_ROWS}", chk_total_rows_expected)
    guarded("2.meta.total_rows == len(rows)", chk_total_rows_len)
    if args.strict:
        guarded(f"2.meta.total_lowongan == {EXPECTED_TOTAL_LOWONGAN}", chk_total_lowongan_expected)
    guarded("2.meta.total_lowongan == sum(jumlah)", chk_total_lowongan_sum)

    # ================= 3. meta.final / event / filter_pendidikan / snapshot =================
    def chk_final():
        m = need_meta()
        v = m.get("final")
        return v is False, f"final={v!r} diharapkan False"

    def chk_event():
        m = need_meta()
        v = m.get("event")
        return v == EXPECTED_EVENT, f"event={v!r} diharapkan={EXPECTED_EVENT!r}"

    def chk_filter():
        m = need_meta()
        v = m.get("filter_pendidikan")
        return v == EXPECTED_FILTER_PENDIDIKAN, f"filter_pendidikan={v!r} diharapkan={EXPECTED_FILTER_PENDIDIKAN!r}"

    def chk_snapshot():
        m = need_meta()
        v = m.get("snapshot")
        ok = v is not None and str(v).strip() != ""
        return ok, f"snapshot={v!r}" + ("" if ok else " (kosong)")

    guarded("3.meta.final is False", chk_final)
    guarded("3.meta.event", chk_event)
    guarded("3.meta.filter_pendidikan", chk_filter)
    guarded("3.meta.snapshot tidak kosong", chk_snapshot)

    # ================= 4. meta.generated_at ISO +07:00 =================
    def chk_generated_at():
        m = need_meta()
        v = m.get("generated_at")
        if not isinstance(v, str) or not v.strip():
            return False, f"generated_at={v!r} (harus string ISO non-kosong)"
        try:
            dt = datetime.fromisoformat(v)
        except ValueError as e:
            return False, f"generated_at={v!r} tidak bisa diparse datetime.fromisoformat: {e}"
        if dt.tzinfo is None or dt.utcoffset() is None:
            return False, f"generated_at={v!r} bukan timezone-aware"
        off = dt.utcoffset()
        ok = off == EXPECTED_TZ_OFFSET
        return ok, f"generated_at={v!r} utcoffset={off} diharapkan={EXPECTED_TZ_OFFSET}"

    guarded("4.meta.generated_at ISO +07:00", chk_generated_at)

    # ================= 5. jumlah unik: instansi 6, lokasi 82, jenis_formasi 4 =================
    def _unique_count(field: str) -> int:
        vals = [row.get(field) for row in dict_rows]
        try:
            return len(set(vals))
        except TypeError:
            # elemen unhashable; hitung unik via repr sebagai fallback
            return len({repr(v) for v in vals})

    def chk_unik_instansi():
        if not rows_ok:
            raise ValueError("rows tidak tersedia")
        n = _unique_count("instansi")
        return n == EXPECTED_INSTANSI, f"unik instansi={n} diharapkan={EXPECTED_INSTANSI}"

    def chk_unik_lokasi():
        if not rows_ok:
            raise ValueError("rows tidak tersedia")
        n = _unique_count("lokasi")
        return n == EXPECTED_LOKASI, f"unik lokasi={n} diharapkan={EXPECTED_LOKASI}"

    def chk_unik_jenis():
        if not rows_ok:
            raise ValueError("rows tidak tersedia")
        n = _unique_count("jenis_formasi")
        return n == EXPECTED_JENIS_FORMASI, f"unik jenis_formasi={n} diharapkan={EXPECTED_JENIS_FORMASI}"

    if args.strict:
        guarded("5.unik.instansi == 6", chk_unik_instansi)
        guarded("5.unik.lokasi == 82", chk_unik_lokasi)
        guarded("5.unik.jenis_formasi == 4", chk_unik_jenis)

    # ================= 6. id unik, tidak None/kosong =================
    def chk_id_kosong():
        if not rows_ok:
            raise ValueError("rows tidak tersedia")
        bad = [
            i
            for i, row in enumerate(need_rows())
            if not isinstance(row, dict)
            or row.get("id") is None
            or str(row.get("id")).strip() == ""
        ]
        return not bad, "semua id terisi" if not bad else f"id None/kosong di index {bad[:5]}"

    def chk_id_unik():
        if not rows_ok:
            raise ValueError("rows tidak tersedia")
        ids = [row.get("id") for row in dict_rows]
        try:
            unik = len(set(ids))
        except TypeError:
            unik = len({repr(v) for v in ids})
        ok = unik == len(ids) == len(need_rows())
        return ok, f"id unik={unik} dari {len(ids)} baris" + ("" if ok else " (ada duplikat/non-object)")

    guarded("6.id tidak None/kosong", chk_id_kosong)
    guarded("6.id unik", chk_id_unik)

    # ================= 7. field wajib tidak None; persyaratan & pendidikan_diterima list; jobdesc string =================
    def chk_required_not_none():
        if not rows_ok:
            raise ValueError("rows tidak tersedia")
        bad: list[str] = []
        for i, row in enumerate(need_rows()):
            rid = str(row.get("id") or f"#{i}") if isinstance(row, dict) else f"#{i}"
            if not isinstance(row, dict):
                bad.append(f"{rid}: bukan object")
                continue
            for field in REQUIRED_NOT_NONE:
                if field not in row or row[field] is None:
                    bad.append(f"{rid}: {field} None/kurang")
        return not bad, "semua field wajib tidak None" if not bad else f"{len(bad)} masalah, contoh {bad[:5]}"

    def chk_jobdesc_string():
        if not rows_ok:
            raise ValueError("rows tidak tersedia")
        bad = [str(row.get("id") or f"#{i}") for i, row in enumerate(need_rows()) if not isinstance(row, dict) or not isinstance(row.get("jobdesc"), str)]
        return not bad, "jobdesc string (boleh kosong) di semua baris" if not bad else f"jobdesc bukan string/kurang di {bad[:5]}"

    def chk_list_field(field: str):
        def _inner():
            if not rows_ok:
                raise ValueError("rows tidak tersedia")
            bad = [str(row.get("id") or f"#{i}") for i, row in enumerate(need_rows()) if not isinstance(row, dict) or not isinstance(row.get(field), list)]
            return not bad, f"{field} list di semua baris" if not bad else f"{field} bukan list/kurang di {bad[:5]}"
        return _inner

    guarded("7.field wajib tidak None", chk_required_not_none)
    guarded("7.jobdesc string (boleh kosong)", chk_jobdesc_string)
    guarded("7.persyaratan list", chk_list_field("persyaratan"))
    guarded("7.pendidikan_diterima list", chk_list_field("pendidikan_diterima"))

    # ================= 8. tanpa tag HTML; tanpa entity HTML tersisa =================
    def chk_no_html_tags():
        if not rows_ok:
            raise ValueError("rows tidak tersedia")
        tag_hits, _ = _scan_clean(need_rows())
        return not tag_hits, "tidak ada tag HTML" if not tag_hits else f"tag HTML di {len(tag_hits)} baris, contoh id={tag_hits[:5]}"

    def chk_no_html_entities():
        if not rows_ok:
            raise ValueError("rows tidak tersedia")
        _, entity_hits = _scan_clean(need_rows())
        return not entity_hits, "tidak ada entity HTML tersisa" if not entity_hits else f"entity HTML di {len(entity_hits)} baris, contoh id={entity_hits[:5]}"

    guarded("8.tanpa tag HTML (jobdesc+persyaratan)", chk_no_html_tags)
    guarded("8.tanpa entity HTML (jobdesc+persyaratan)", chk_no_html_entities)

    # ================= 9. jumlah > 0 semua baris =================
    def chk_jumlah_positif():
        if not rows_ok:
            raise ValueError("rows tidak tersedia")
        bad = []
        for i, row in enumerate(need_rows()):
            j = row.get("jumlah") if isinstance(row, dict) else None
            if not _numeric(j) or j <= 0:  # type: ignore[operator]
                bad.append(str(row.get("id") or f"#{i}") if isinstance(row, dict) else f"#{i}")
        return not bad, "jumlah > 0 semua baris" if not bad else f"jumlah <=0/bukan angka di {bad[:5]}"

    guarded("9.jumlah > 0", chk_jumlah_positif)

    # ================= 10. data/formasi.csv: ada, header persis, jumlah baris == len(rows) =================
    csv_path = args.csv
    csv_file_ok = os.path.isfile(csv_path)
    add("10.csv.file_ada", csv_file_ok, csv_path if csv_file_ok else f"tidak ada file: {csv_path}")

    if csv_file_ok:
        try:
            with open(csv_path, encoding="utf-8", newline="") as f:
                csv_rows = list(csv.reader(f))
        except (csv.Error, UnicodeDecodeError, OSError) as e:
            add("10.csv.header", False, f"CSV tidak bisa dibaca: {e}")
            add("10.csv.jumlah_baris == len(rows)", False, f"CSV tidak bisa dibaca: {e}")
        else:
            header = csv_rows[0] if csv_rows else []
            data_rows = [r for r in csv_rows[1:] if r]
            header_ok = header == CSV_HEADER
            add("10.csv.header", header_ok, "header persis" if header_ok else f"header={header!r}")
            expected_csv = len(rows) if rows_ok else None
            add(
                "10.csv.jumlah_baris == len(rows)",
                expected_csv is not None and len(data_rows) == expected_csv,
                f"jumlah baris data={len(data_rows)} diharapkan={expected_csv}",
            )
    else:
        add("10.csv.header", False, "tidak bisa memeriksa: file tidak ada")
        add("10.csv.jumlah_baris == len(rows)", False, "tidak bisa memeriksa: file tidak ada")

    # ================= output =================
    name_w = max([len(c.name) for c in results] + [len("PEMERIKSAAN")])
    bar = "-" * (name_w + 8 + 100)
    print()
    print(f"{'PEMERIKSAAN':<{name_w}}  {'STATUS':<6}  DETAIL")
    print(bar)
    for c in results:
        print(f"{c.name:<{name_w}}  {'OK' if c.ok else 'FAIL':<6}  {c.detail}")
    print(bar)
    failed = sum(1 for c in results if not c.ok)
    if failed == 0:
        print("SEMUA PEMERIKSAAN LOLOS")
    else:
        print(f"{failed} PEMERIKSAAN GAGAL")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
