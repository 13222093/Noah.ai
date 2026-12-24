"""Ambil tinggi muka air live dari Posko Banjir DSDA ke CSV yang hanya ditambah.

Satu permintaan tiap 5 menit ke halaman publik. Tiap pos adalah satu baris
tabel `<tr id="..._DXDataRow<n>" onclick="ShowPopup(...)">`. Tabel menampilkan
cm, sedangkan argumen onclick memuat mm; keduanya dicocokkan supaya perubahan
satuan ketahuan.

    PYTHONPATH=ml-service python -m validasi.ambil --out tma.csv --hours 13
"""

from __future__ import annotations

import argparse
import csv
import html
import re
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

URL = "https://poskobanjir.dsdadki.web.id/"
AGENT = "flood-research-client/1.0"
WIB = timezone(timedelta(hours=7))
EVERY_S = 300
COLUMNS = ("fetched_at_utc", "ts_utc", "ext_id", "name", "river", "level_mm",
           "siaga1_mm", "siaga2_mm", "siaga3_mm", "status", "lat", "lon")
_ROW = re.compile(r"_DXDataRow\d+$")
_ARG = re.compile(r"'((?:[^'\\]|\\.)*)'")


class _Grid(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[tuple[str, list[str]]] = []
        self._row: tuple[str, list[str]] | None = None
        self._cell: list[str] | None = None
        self._depth = 0

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "tr":
            if self._row is not None:
                self._depth += 1
            elif _ROW.search(a.get("id", "")):
                self._row, self._depth = (a.get("onclick", ""), []), 0
        elif tag == "td" and self._row is not None and self._depth == 0:
            self._cell = []

    def handle_endtag(self, tag):
        if self._row is None:
            return
        if tag == "td" and self._cell is not None:
            self._row[1].append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr":
            if self._depth:
                self._depth -= 1
            else:
                self.rows.append(self._row)
                self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def _num(s: str) -> float | None:
    try:
        return float(s.strip().replace(",", "."))
    except ValueError:
        return None


def parse(page: str, fetched: datetime) -> list[dict]:
    """Baca semua pos. Baris yang rusak dilewati; halaman tanpa tabel dianggap gagal."""
    g = _Grid()
    g.feed(page)
    g.close()
    if not g.rows:
        raise ValueError("tabel pos tidak ditemukan; tata letak halaman berubah atau akses ditolak")
    out = []
    for onclick, cells in g.rows:
        args = _ARG.findall(html.unescape(onclick))
        if len(cells) < 8 or len(args) < 6:
            continue
        info = args[5].split(",")
        mm, shown = _num(args[1]), _num(cells[3])
        if mm is None or len(info) < 3 or (shown is not None and abs(mm / 10 - shown) > 1):
            continue
        try:
            ts = datetime.strptime(f"{cells[5]} {cells[6]}", "%d/%m/%Y %H:%M").replace(tzinfo=WIB)
        except ValueError:
            continue
        out.append(dict(zip(COLUMNS, (
            fetched.isoformat(timespec="seconds"), ts.astimezone(timezone.utc).isoformat(), info[-1].strip(),
            cells[1], cells[2], mm, *(_num(a) for a in args[2:5]),
            info[-2].replace("Status :", "").strip(), _num(info[0]), _num(info[1])))))
    return out


def fetch() -> str:
    q = urllib.request.Request(URL, headers={"User-Agent": AGENT, "Accept": "text/html"})
    with urllib.request.urlopen(q, timeout=40) as r:
        return r.read().decode("utf-8", errors="replace")


def append(path: Path, rows: list[dict]) -> None:
    new = not path.exists()
    with path.open("a", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, COLUMNS)
        if new:
            w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--hours", type=float, default=0, help="0 berarti sekali saja")
    a = ap.parse_args()
    end = time.time() + a.hours * 3600
    while True:
        t0 = time.time()
        try:
            rows = parse(fetch(), datetime.now(timezone.utc))
            append(Path(a.out), rows)
            print(f"{len(rows)} pos", flush=True)
        except (OSError, ValueError) as e:
            print(f"gagal: {e}", flush=True)
        if time.time() + EVERY_S > end:
            return
        time.sleep(max(5, EVERY_S - (time.time() - t0)))


if __name__ == "__main__":
    main()
