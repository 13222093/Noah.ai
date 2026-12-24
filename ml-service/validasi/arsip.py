"""Ambil riwayat tinggi muka air dari halaman grafik publik Posko Banjir DSDA.

Halaman itu melayani data sejak 2013 per pos dan rentang tanggal. Diambil per
bulan, satu permintaan tiap dua detik, dan bulan yang sudah ada tidak diminta
ulang. Untuk Januari 2020 isinya sama persis dengan `tma_2020.xlsx.csv`.

    PYTHONPATH=ml-service python -m validasi.arsip --out <folder> --dari 2015-01 --sampai 2026-12
"""

from __future__ import annotations

import argparse
import time
import urllib.request
from pathlib import Path

import pandas as pd

from .ambil import AGENT

URL = ("https://poskobanjir.dsdadki.web.id/Pages/GenerateDataTinggiAir.aspx"
       "?IdPintuAir={id}&StartDate={a}&EndDate={b}")
WAIT_S = 2.0
# Tiap lokasi punya alat baru dan alat lama. Setelah alat baru terpasang, alat lama
# sempat membaca 60-85 cm lebih rendah selama beberapa bulan (Depok dan Katulampa, 2024),
# jadi alat lama hanya dipakai untuk masa sebelum alat baru mulai mencatat.
STATION_IDS = {"manggarai": (157, 122), "depok": (156, 118), "katulampa": (151, 116)}
RANGE_CM = {"manggarai": (300.0, 1200.0), "depok": (0.0, 700.0), "katulampa": (-50.0, 400.0)}
JUMP_CM = 80.0


def parse(body: str) -> pd.Series:
    """`2020-01-01 00.10.00,639;...|9500;8500;7500|<html>` menjadi deret cm (WIB)."""
    t, v = [], []
    for item in body.split("|", 1)[0].split(";"):
        a, sep, b = item.strip().partition(",")
        if sep:
            t.append(a.strip().replace(".", ":"))
            v.append(float(b))
    s = pd.Series(v, index=pd.to_datetime(t, format="%Y-%m-%d %H:%M:%S"), dtype=float)
    return s[~s.index.duplicated(keep="last")].sort_index()


def fetch_range(ext_id: int, a: str, b: str) -> pd.Series:
    """Pembacaan tanggal `a` sampai `b` (YYYY-MM-DD, keduanya ikut)."""
    q = urllib.request.Request(URL.format(id=ext_id, a=a, b=b), headers={"User-Agent": AGENT})
    with urllib.request.urlopen(q, timeout=90) as r:
        return parse(r.read().decode("utf-8", errors="replace"))


def fetch(ext_id: int, month: pd.Period) -> pd.Series:
    s = fetch_range(ext_id, month.start_time.strftime("%Y-%m-%d"), month.end_time.strftime("%Y-%m-%d"))
    return s[s.index < month.end_time]  # tengah malam bulan berikutnya ikut terkirim


def clean(s: pd.Series, lo: float, hi: float, jump: float = JUMP_CM) -> pd.Series:
    """Buang nilai di luar rentang alat dan lonjakan sesaat.

    Lonjakan: satu pembacaan yang berbeda lebih dari `jump` cm dari pembacaan
    sebelum dan sesudahnya ke arah yang sama, sedangkan keduanya berdekatan."""
    s = s[(s >= lo) & (s <= hi)]
    while len(s) > 2:
        d1, d2 = s.diff(), -s.diff(-1)
        spike = ((d1 > jump) & (d2 < -jump)) | ((d1 < -jump) & (d2 > jump))
        near = pd.Series(s.index, index=s.index)
        spike &= (near.shift(-1) - near.shift(1)) <= pd.Timedelta(hours=2)
        if not spike.any():
            break
        s = s[~spike]
    return s


def load(folder: str | Path, raw: bool = False) -> dict[str, pd.Series]:
    """Gabungkan berkas bulanan menjadi satu deret per lokasi."""
    out = {}
    for key, ids in STATION_IDS.items():
        merged: pd.Series | None = None
        for ext in ids:
            files = sorted(Path(folder).glob(f"{ext}_*.csv"))
            parts = [pd.read_csv(f, index_col=0, parse_dates=True)["cm"] for f in files]
            parts = [p for p in parts if len(p)]
            if not parts:
                continue
            s = pd.concat(parts).sort_index()
            s = s if raw else clean(s, *RANGE_CM[key])
            merged = s if merged is None else pd.concat([s[s.index < merged.index[0]], merged])
        assert merged is not None, key
        out[key] = merged[~merged.index.duplicated(keep="first")].astype(float)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--dari", default="2015-01")
    ap.add_argument("--sampai", default=pd.Timestamp.now().strftime("%Y-%m"))
    a = ap.parse_args()
    folder = Path(a.out)
    folder.mkdir(parents=True, exist_ok=True)
    months = pd.period_range(a.dari, a.sampai, freq="M")[::-1]  # terbaru dulu
    for m in months:
        for ext in (i for ids in STATION_IDS.values() for i in ids):
            f = folder / f"{ext}_{m}.csv"
            if f.exists():
                continue
            try:
                s = fetch(ext, m)
            except (OSError, ValueError) as e:
                print(f"{ext} {m} gagal: {e}", flush=True)
                time.sleep(10)
                continue
            s.rename("cm").rename_axis("wib").to_csv(f, float_format="%.0f")
            print(f"{ext} {m} {len(s)}", flush=True)
            time.sleep(WAIT_S)


if __name__ == "__main__":
    main()
