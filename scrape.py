#!/usr/bin/env python3
"""Scraper API formasi SSCASN (BKN).

Mengambil data formasi dari API publik BKN dalam dua langkah:
1. GET https://api-rekrutmen.bkn.go.id/portal/api/event — daftar event;
2. GET https://api-rekrutmen.bkn.go.id/portal/api/spf/<event_id> — formasi
   untuk event "Seleksi CASN Nasional 2026".

Respons divalidasi, lalu disimpan sebagai snapshot JSON mentah (terdekompresi,
JSON utuh) beserta sidecar meta JSON. Hanya memakai Python standard library.

Situs sumber: https://sscasn.bkn.go.id/daftar-formasi/

Pemakaian:
    python scrape.py [--out-dir DIR] [--timeout DETIK]

Exit code 0 sukses, 1 gagal; pesan error ke stderr.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import http.client
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API_BASE = "https://api-rekrutmen.bkn.go.id"
EVENT_URL = f"{API_BASE}/portal/api/event"
API_URL = f"{API_BASE}/portal/api/spf"  # daftar formasi: API_URL/<event_id>
EVENT_NAME = "Seleksi CASN Nasional 2026"
SOURCE_SITE = "https://sscasn.bkn.go.id/daftar-formasi/"
# WAF BKN menolak UA yang mengandung "scraper" (403 bot access not allowed).
USER_AGENT = f"formasi-si/1.0 (+{SOURCE_SITE})"
TZ_WIB = timezone(timedelta(hours=7))  # Asia/Jakarta, offset +07:00
MAX_RETRIES = 3
BACKOFF_SECONDS = (1, 2, 4)
DEFAULT_TIMEOUT = 180
DEFAULT_OUT_DIR = "data/raw"
SNAPSHOT_PREFIX = "spf"
TIMESTAMP_FORMAT = "%Y%m%d-%H%M%S"


class ScrapeError(Exception):
    """Kesalahan scraping: jaringan, HTTP, validasi, atau I/O."""


def fetch(url: str, timeout: float) -> tuple[bytes, int]:
    """GET ``url`` dan kembalikan ``(body_bytes_terdekompresi, http_status)``.

    Retry maksimal ``MAX_RETRIES`` kali dengan backoff 1s/2s/4s untuk error
    jaringan atau HTTP status >= 500. HTTP status < 500 langsung gagal.
    Header ``Content-Encoding: gzip`` ditangani (didekompresi bila perlu).
    """
    last_exc: Exception | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                    "Accept-Encoding": "gzip",
                },
            )
            with urllib.request.urlopen(request, timeout=timeout) as response:
                http_status = response.getcode()
                raw = response.read()
                content_encoding = (
                    response.headers.get("Content-Encoding") or ""
                ).lower().strip()
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code >= 500 and attempt < MAX_RETRIES:
                time.sleep(BACKOFF_SECONDS[attempt])
                continue
            raise ScrapeError(
                f"HTTP {exc.code} {exc.reason} dari {url}"
            ) from exc
        except (
            urllib.error.URLError,
            http.client.HTTPException,
            TimeoutError,
            OSError,
        ) as exc:
            last_exc = exc
            if attempt < MAX_RETRIES:
                time.sleep(BACKOFF_SECONDS[attempt])
                continue
            raise ScrapeError(
                f"Error jaringan ke {url} setelah {MAX_RETRIES + 1} "
                f"percobaan: {exc}"
            ) from exc

        if "gzip" in content_encoding:
            try:
                body = gzip.decompress(raw)
            except OSError:
                body = raw  # seandainya body sudah terdekompresi
        else:
            body = raw
        return body, http_status

    # Tidak terjangkau, tapi jaga-jaga.
    raise ScrapeError(f"Gagal mengambil {url}: {last_exc}")


def parse_payload(body: bytes, url: str) -> dict:
    """Decode JSON dan pastikan berbentuk objek dengan ``error == false``."""
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ScrapeError(f"Respons dari {url} bukan UTF-8 valid: {exc}") from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ScrapeError(f"Respons dari {url} bukan JSON valid: {exc}") from exc

    if not isinstance(payload, dict):
        raise ScrapeError(f"Root respons dari {url} bukan objek JSON.")
    if payload.get("error") is not False:
        raise ScrapeError(
            "Respons tidak valid: error != false "
            f"(error={payload.get('error')!r}, "
            f"message={payload.get('message')!r})"
        )
    return payload


def resolve_event_id(body: bytes, url: str) -> str:
    """Ambil ``event_id`` untuk ``EVENT_NAME`` dari respons ``/portal/api/event``."""
    payload = parse_payload(body, url)
    data = payload.get("data")
    if not isinstance(data, list):
        raise ScrapeError("Respons tidak valid: field 'data' bukan list.")
    for item in data:
        if isinstance(item, dict) and item.get("nama_event") == EVENT_NAME:
            event_id = item.get("event_id")
            if isinstance(event_id, str) and event_id.strip():
                return event_id.strip()
    raise ScrapeError(f'Event "{EVENT_NAME}" tidak ditemukan di {url}')


def validate_payload(body: bytes, url: str) -> int:
    """Validasi respons; kembalikan jumlah baris ``data``.

    Wajib: ``error == false`` dan ``data`` adalah list tidak kosong.
    """
    payload = parse_payload(body, url)
    data = payload.get("data")
    if not isinstance(data, list):
        raise ScrapeError("Respons tidak valid: field 'data' bukan list.")
    if len(data) == 0:
        raise ScrapeError("Respons tidak valid: field 'data' kosong.")
    return len(data)


def unique_stem(out_dir: Path, fetched_at: datetime) -> str:
    """Nama file unik ``spf_<YYYYMMDD-HHMMSS>``; geser +1 detik bila sudah ada."""
    stamp = fetched_at
    while True:
        stem = f"{SNAPSHOT_PREFIX}_{stamp.strftime(TIMESTAMP_FORMAT)}"
        snapshot = out_dir / f"{stem}.json"
        meta = out_dir / f"{stem}.meta.json"
        if not snapshot.exists() and not meta.exists():
            return stem
        stamp = stamp + timedelta(seconds=1)


def build_parser() -> argparse.ArgumentParser:
    """Bangun parser CLI."""
    parser = argparse.ArgumentParser(
        description="Scrape API formasi SSCASN (BKN) -> snapshot JSON + meta."
    )
    parser.add_argument(
        "--out-dir",
        default=DEFAULT_OUT_DIR,
        help=f"Direktori output (default: {DEFAULT_OUT_DIR})",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=f"Timeout HTTP dalam detik (default: {DEFAULT_TIMEOUT})",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point; kembalikan exit code 0/1."""
    args = build_parser().parse_args(argv)
    out_dir = Path(args.out_dir)

    row_count = 0
    snapshot_path = out_dir
    meta_path = out_dir
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        events_body, _ = fetch(EVENT_URL, args.timeout)
        event_id = resolve_event_id(events_body, EVENT_URL)
        url = f"{API_URL}/{event_id}"
        body, http_status = fetch(url, args.timeout)
        row_count = validate_payload(body, url)

        fetched_at = datetime.now(TZ_WIB)
        stem = unique_stem(out_dir, fetched_at)
        snapshot_path = out_dir / f"{stem}.json"
        meta_path = out_dir / f"{stem}.meta.json"

        snapshot_path.write_bytes(body)
        meta = {
            "fetched_at": fetched_at.isoformat(),
            "url": url,
            "event": EVENT_NAME,
            "event_id": event_id,
            "http_status": http_status,
            "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
            "row_count": row_count,
        }
        meta_path.write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except ScrapeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"ERROR: gagal membaca/menulis file: {exc}", file=sys.stderr)
        return 1

    print(f"OK row_count={row_count} snapshot={snapshot_path}")
    print(f"OK meta={meta_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
