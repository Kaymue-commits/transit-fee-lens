"""Shared helpers for transit-fee-lens: read-only HTTP, raw-response logging, small math utils.

Nothing in this package signs, sends or simulates a transaction. Every call is a public,
key-free, read-only quote request (GET, or the one POST that Relay's public quote API requires).
"""
from __future__ import annotations

import gzip
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta

UA = "Mozilla/5.0 (transit-fee-lens; read-only research; github.com/Kaymue-commits/transit-fee-lens)"
EVM_DUMMY = "0x000000000000000000000000000000000000dEaD"      # never signs anything; quote recipient only
SOL_DUMMY = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"      # public address used as quote recipient only
TRON_DUMMY = "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb"
NATIVE0 = "0x0000000000000000000000000000000000000000"          # Transit's native-token placeholder (EVM)
NATIVE_E = "0xEeeeeEeeeEeEeeEeEeEeeEEEeeeeEeeeeeeeEEeE"        # Kyber / ParaSwap native placeholder
BJ = timezone(timedelta(hours=8))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def to_beijing(iso_utc: str) -> str:
    return datetime.fromisoformat(iso_utc).astimezone(BJ).strftime("%Y-%m-%d %H:%M:%S")


class RawLog:
    """Thread-safe log of every request and its untouched JSON response."""

    def __init__(self) -> None:
        self.rows: list[dict] = []
        self._lock = threading.Lock()

    def add(self, row: dict) -> None:
        with self._lock:
            self.rows.append(row)

    def save_gz(self, path: str) -> int:
        with gzip.open(path, "wt", encoding="utf-8") as f:
            for r in self.rows:
                f.write(json.dumps(r, separators=(",", ":")) + "\n")
        return len(self.rows)


def http_json(url: str, params: dict | None = None, *, method: str = "GET", body: dict | None = None,
              timeout: float = 30.0, retries: int = 2, log: RawLog | None = None, tag: str = "",
              meta: dict | None = None) -> tuple[dict | None, str | None, str]:
    """Return (json_or_None, error_or_None, fetched_at_utc). Retries on 429/5xx/timeouts."""
    full = url + ("?" + urllib.parse.urlencode(params) if params else "")
    data = json.dumps(body).encode() if body is not None else None
    headers = {"User-Agent": UA, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    err: str | None = None
    parsed: dict | None = None
    fetched = utc_now()
    for attempt in range(retries + 1):
        fetched = utc_now()
        try:
            req = urllib.request.Request(full, data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                parsed = json.loads(r.read().decode())
            err = None
            break
        except urllib.error.HTTPError as e:
            try:
                parsed = json.loads(e.read().decode())
            except Exception:
                parsed = None
            err = f"HTTP {e.code}"
            if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(1.5 * (attempt + 1))
                continue
            break
        except Exception as e:  # network / timeout / bad json
            err = f"{type(e).__name__}: {str(e)[:120]}"
            if attempt < retries:
                time.sleep(1.0 * (attempt + 1))
                continue
            break
    if log is not None:
        log.add({"tag": tag, "fetched_at_utc": fetched, "method": method, "url": url, "params": params or {},
                 "body": body, "error": err, "response": parsed, "meta": meta or {}})
    return parsed, err, fetched


def bps(x: float | None) -> float | None:
    return None if x is None else x * 1e4


def rel_bps(a: float | None, b: float | None) -> float | None:
    """(a / b - 1) in basis points; None if either is missing."""
    if a is None or not b:
        return None
    return (a / b - 1.0) * 1e4
