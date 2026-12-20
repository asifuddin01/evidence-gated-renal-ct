"""
robust_download.py — resumable HTTP downloads with a progress bar.

Drop-in replacement for urllib.request.urlretrieve for large files.
urlretrieve has no resume, no retry, and validates Content-Length at the end,
so any dropped connection on a 20+ GB transfer raises ContentTooShortError and
leaves a half-written file behind.

    pip install requests tqdm

Usage:
    from robust_download import download, safe_extract, zenodo_file_info

    info = zenodo_file_info(7262581, "amos22.zip")
    download(info["url"], Path(r"F:\\kidney\\data\\amos22\\amos22.zip"),
             expected_size=info["size"], expected_md5=info["md5"])
"""

from __future__ import annotations

import hashlib
import os
import shutil
import time
import zipfile
from pathlib import Path

import requests
from tqdm.auto import tqdm

CHUNK = 8 * 1024 * 1024          # 8 MiB per read
CONNECT_TIMEOUT = 15             # seconds to establish the connection
READ_TIMEOUT = 120               # seconds of silence before we call it dead
MAX_RETRIES = 30                 # a 23 GB transfer will drop; that is expected
USER_AGENT = "robust-download/1.0 (+research use)"


# --------------------------------------------------------------------------
# Zenodo helper — pulls the authoritative size and checksum for a file
# --------------------------------------------------------------------------
def zenodo_file_info(record_id: int | str, filename: str) -> dict:
    """Return {'url', 'size', 'md5'} for one file in a Zenodo record.

    Querying the API means we never hardcode a size or checksum that could go
    stale if the record is versioned. Zenodo has shipped two response shapes
    over the years (a flat `files` list, and InvenioRDM's `files.entries` dict),
    so both are handled; if the API is unreachable we fall back to the public
    download URL with no checksum and let Content-Length drive the progress bar.
    """
    fallback = {
        "url": f"https://zenodo.org/records/{record_id}/files/{filename}?download=1",
        "size": None,
        "md5": None,
    }

    def unpack(entry: dict) -> dict:
        checksum = entry.get("checksum") or ""          # e.g. "md5:1a2b3c..."
        links = entry.get("links") or {}
        return {
            "url": links.get("self") or links.get("content") or fallback["url"],
            "size": int(entry["size"]) if entry.get("size") else None,
            "md5": checksum.split(":", 1)[1] if checksum.startswith("md5:") else None,
        }

    try:
        r = requests.get(f"https://zenodo.org/api/records/{record_id}",
                         timeout=(CONNECT_TIMEOUT, 30),
                         headers={"User-Agent": USER_AGENT})
        r.raise_for_status()
        files = r.json().get("files")

        if isinstance(files, list):                     # legacy shape
            for f in files:
                if f.get("key") == filename:
                    return unpack(f)
            raise FileNotFoundError(
                f"{filename!r} not in record {record_id}. "
                f"Found: {[f.get('key') for f in files]}"
            )

        if isinstance(files, dict):                     # InvenioRDM shape
            entries = files.get("entries") or {}
            if filename in entries:
                return unpack({**entries[filename], "size": entries[filename].get("size")})
            raise FileNotFoundError(
                f"{filename!r} not in record {record_id}. Found: {list(entries)}"
            )
    except FileNotFoundError:
        raise
    except (requests.RequestException, ValueError, KeyError) as e:
        print(f"Zenodo API unavailable ({e}); using the public URL without a checksum")

    return fallback


# --------------------------------------------------------------------------
# The downloader
# --------------------------------------------------------------------------
def _remote_size(url: str, session: requests.Session) -> int | None:
    """Content-Length via HEAD, or None if the server won't say."""
    try:
        r = session.head(url, allow_redirects=True, timeout=(CONNECT_TIMEOUT, 30))
        if r.ok and "Content-Length" in r.headers:
            return int(r.headers["Content-Length"])
    except requests.RequestException:
        pass
    return None


def download(url: str,
             dest: str | Path,
             expected_size: int | None = None,
             expected_md5: str | None = None,
             max_retries: int = MAX_RETRIES,
             desc: str | None = None) -> Path:
    """Download `url` to `dest`, resuming an existing partial file.

    Safe to re-run: if the file is already complete it verifies and returns
    immediately. If it is partial it sends a Range request and continues.
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    desc = desc or dest.name

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    total = expected_size or _remote_size(url, session)

    # Already done?
    pos = dest.stat().st_size if dest.exists() else 0
    if total is not None and pos == total:
        print(f"{desc}: already complete ({pos:,} bytes)")
        _verify(dest, total, expected_md5)
        return dest
    if total is not None and pos > total:
        print(f"{desc}: local file is LARGER than remote ({pos:,} > {total:,}) — restarting")
        dest.unlink()
        pos = 0

    _check_space(dest, total, pos)

    bar = tqdm(total=total, initial=pos, unit="B", unit_scale=True,
               unit_divisor=1024, desc=desc, miniters=1)

    attempt = 0
    try:
        while total is None or pos < total:
            headers = {"Range": f"bytes={pos}-"} if pos else {}
            try:
                r = session.get(url, headers=headers, stream=True,
                                timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
                                allow_redirects=True)

                # 416 = we already asked past the end; treat as complete.
                if r.status_code == 416:
                    break
                # 429/5xx: back off rather than hammering the host.
                if r.status_code in (429, 500, 502, 503, 504):
                    wait = int(r.headers.get("Retry-After", 0)) or min(60, 2 ** attempt)
                    raise requests.RequestException(f"HTTP {r.status_code}, retry in {wait}s")
                r.raise_for_status()

                # We asked to resume but got a fresh 200: server ignored Range.
                if pos and r.status_code == 200:
                    bar.write(f"{desc}: server ignored Range — restarting from 0")
                    r.close()
                    dest.unlink(missing_ok=True)
                    pos = 0
                    bar.reset()
                    bar.total = total
                    continue

                if total is None:
                    cl = r.headers.get("Content-Length")
                    if cl:
                        total = pos + int(cl)
                        bar.total = total

                mode = "ab" if pos else "wb"
                with open(dest, mode) as fh:
                    for block in r.iter_content(chunk_size=CHUNK):
                        if not block:
                            continue
                        fh.write(block)
                        pos += len(block)
                        bar.update(len(block))
                    fh.flush()
                    os.fsync(fh.fileno())     # survive a machine crash mid-transfer

                attempt = 0                    # a clean pass resets the backoff

                if total is not None and pos >= total:
                    break
                if total is None:
                    break                      # no length known and stream ended

            except (requests.RequestException, ConnectionError, OSError) as e:
                attempt += 1
                if attempt > max_retries:
                    raise RuntimeError(
                        f"{desc}: gave up after {max_retries} retries at "
                        f"{pos:,}/{total:,} bytes. Re-run to continue."
                    ) from e
                wait = min(60, 2 ** min(attempt, 6))
                bar.write(f"{desc}: {type(e).__name__}: {e} — retry {attempt}/{max_retries} in {wait}s")
                time.sleep(wait)
                pos = dest.stat().st_size if dest.exists() else 0
                bar.n = pos
                bar.refresh()
    finally:
        bar.close()

    _verify(dest, total, expected_md5)
    return dest


def _check_space(dest: Path, total: int | None, pos: int) -> None:
    if total is None:
        return
    need = total - pos
    free = shutil.disk_usage(dest.parent).free
    if free < need * 1.05:
        raise RuntimeError(
            f"Not enough space on {dest.drive or dest.parent}: "
            f"need ~{need/1e9:.1f} GB, have {free/1e9:.1f} GB free"
        )


def _verify(dest: Path, total: int | None, expected_md5: str | None) -> None:
    size = dest.stat().st_size
    if total is not None and size != total:
        raise RuntimeError(f"{dest.name}: size mismatch — got {size:,}, expected {total:,}")
    print(f"{dest.name}: {size:,} bytes")

    if not expected_md5:
        return
    h = hashlib.md5()
    with open(dest, "rb") as fh, tqdm(total=size, unit="B", unit_scale=True,
                                      unit_divisor=1024, desc=f"md5 {dest.name}") as bar:
        while chunk := fh.read(CHUNK):
            h.update(chunk)
            bar.update(len(chunk))
    got = h.hexdigest()
    if got != expected_md5:
        raise RuntimeError(
            f"{dest.name}: MD5 mismatch — got {got}, expected {expected_md5}. "
            "The file is corrupt; delete it and re-run."
        )
    print(f"{dest.name}: MD5 OK ({got})")


# --------------------------------------------------------------------------
# Extraction
# --------------------------------------------------------------------------
def safe_extract(zip_path: str | Path, out_dir: str | Path,
                 skip_existing: bool = True) -> Path:
    """Extract with a progress bar, a space precheck, and path-traversal guard."""
    zip_path, out_dir = Path(zip_path), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path) as z:
        bad = z.testzip()
        if bad is not None:
            raise RuntimeError(f"{zip_path.name}: corrupt member {bad!r} — re-download")

        members = z.infolist()
        need = sum(m.file_size for m in members)
        free = shutil.disk_usage(out_dir).free
        if free < need * 1.05:
            raise RuntimeError(
                f"Extract needs ~{need/1e9:.1f} GB, only {free/1e9:.1f} GB free"
            )

        out_root = out_dir.resolve()
        with tqdm(total=need, unit="B", unit_scale=True, unit_divisor=1024,
                  desc=f"extract {zip_path.name}") as bar:
            for m in members:
                target = (out_root / m.filename).resolve()
                if not str(target).startswith(str(out_root)):
                    raise RuntimeError(f"Unsafe path in archive: {m.filename}")
                if skip_existing and target.exists() and target.stat().st_size == m.file_size:
                    bar.update(m.file_size)
                    continue
                z.extract(m, out_root)
                bar.update(m.file_size)

    print(f"extracted to {out_dir}")
    return out_dir