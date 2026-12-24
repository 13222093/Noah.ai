"""Shadow mode untuk model uji akhir (`musim.SeasonModel`).

Datanya diambil dari halaman riwayat Posko Banjir, dari alat ukur yang sama
dengan yang dipakai saat pengujian. Tidak ada peringatan yang dikirim.

    PYTHONPATH=ml-service python -m validasi.langsung --arsip <folder> --log prakiraan.jsonl --tma tma.csv --hours 10
"""

from __future__ import annotations

import argparse
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import arsip, musim, shadow

SOURCES = {k: ids[0] for k, ids in arsip.STATION_IDS.items()}


def load(csv: str | Path) -> dict[str, pd.Series]:
    d = pd.read_csv(csv, parse_dates=["wib"])
    return {k: g.set_index("wib")["cm"].astype(float).sort_index() for k, g in d.groupby("pos")}


def merge(old: dict[str, pd.Series], new: dict[str, pd.Series]) -> dict[str, pd.Series]:
    """Pembacaan yang sudah tersimpan tidak pernah diganti oleh kiriman berikutnya."""
    out = {}
    for k, s in new.items():
        both = pd.concat([old[k], s]) if k in old else s
        out[k] = both[~both.index.duplicated(keep="first")].sort_index()
    return out


def save(levels: dict[str, pd.Series], csv: Path) -> None:
    d = pd.concat([s.rename("cm").rename_axis("wib").reset_index().assign(pos=k) for k, s in levels.items()])
    d[["pos", "wib", "cm"]].to_csv(csv, index=False)


def poll(now: pd.Timestamp) -> dict[str, pd.Series]:
    a, b = (now - pd.Timedelta(days=1)).strftime("%Y-%m-%d"), now.strftime("%Y-%m-%d")
    out = {}
    for k, ext in SOURCES.items():
        out[k] = arsip.clean(arsip.fetch_range(ext, a, b), *arsip.RANGE_CM[k])
        time.sleep(1)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arsip", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--tma", required=True)
    ap.add_argument("--hours", type=float, default=0.0)
    ap.add_argument("--every-min", type=int, default=30)
    a = ap.parse_args()
    model, log, csv = musim.SeasonModel(a.arsip), Path(a.log), Path(a.tma)
    print("model", model.version, flush=True)
    end = time.time() + a.hours * 3600
    while True:
        at = pd.Timestamp(datetime.now(shadow.WIB).replace(tzinfo=None)).floor("min")
        try:
            levels = merge(load(csv) if csv.exists() else {}, poll(at))
            save(levels, csv)
            rows = model.forecast(levels, at)
            stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            shadow.append(log, [{"issued_at": at.isoformat(), "written_at_utc": stamp,
                                 "model_version": model.version, **r} for r in rows])
            print(at, [(r["h"], r["pred_cm"], r["p_siaga3"]) for r in rows], flush=True)
        except Exception as e:  # satu putaran gagal tidak menghentikan uji coba
            print(at, "ERR", type(e).__name__, str(e)[:160], flush=True)
        step = a.every_min * 60
        wait = step - time.time() % step + 60
        if time.time() + wait > end:
            break
        time.sleep(wait)


if __name__ == "__main__":
    main()
