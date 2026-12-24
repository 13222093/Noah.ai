"""Shadow mode: prakiraan dicatat di samping data live, tanpa mengirim apa pun
ke publik maupun operator.

- `issue`  menulis satu prakiraan per horizon ke log JSONL yang hanya ditambah.
  Tiap baris memuat hash baris sebelumnya, sehingga perubahan belakangan ketahuan.
- `verify` memasangkan prakiraan yang jatuh tempo dengan TMA yang teramati.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import peluang, tma

WIB = timezone(timedelta(hours=7))
LIVE_IDS = {"122": "manggarai", "118": "depok", "151": "katulampa"}
GENESIS = "0" * 64


def load_live(csv: str) -> dict[str, pd.Series]:
    """CSV pengumpul Posko Banjir -> deret cm per pos, waktu WIB tanpa zona."""
    d = pd.read_csv(csv, dtype={"ext_id": str})
    d["ts"] = (pd.to_datetime(d["ts_utc"], utc=True).dt.tz_convert("Asia/Jakarta").dt.tz_localize(None))
    out = {}
    for ext, key in LIVE_IDS.items():
        s = d[d["ext_id"] == ext].drop_duplicates("ts", keep="last").set_index("ts")["level_mm"]
        out[key] = (s.sort_index() / 10.0).astype(float)
    return out


class Trained:
    """Model yang dilatih pada seluruh arsip Januari 2020."""

    def __init__(self, archive_csv: str) -> None:
        levels = tma.load_archive(archive_csv)
        s = levels["manggarai"]
        issued = pd.date_range(s.index[0].ceil("30min"), s.index[-1], freq=tma.STEP)
        x = tma.features(levels, issued)
        self.models, self.res = {}, {}
        digest = hashlib.sha256()
        for h in tma.HORIZONS_H:
            y = tma.target(levels, issued, h)
            ok = np.isfinite(y) & x["manggarai_now"].notna().to_numpy()
            self.models[h] = tma.Forecaster(peluang.KIND, h).fit(x[ok], y[ok])
            self.res[h] = peluang.residuals(x, y, ok, h)
            digest.update(np.round(self.models[h].predict(x[ok]), 3).tobytes())
        self.version = f"{peluang.KIND}-jan2020-{digest.hexdigest()[:10]}"

    def forecast(self, levels: dict[str, pd.Series], at: pd.Timestamp) -> list[dict]:
        x = tma.features(levels, pd.DatetimeIndex([at]))
        now = x["manggarai_now"].iloc[0]
        if not np.isfinite(now):
            return []
        up = peluang.rising(x)
        rows = []
        for h in tma.HORIZONS_H:
            pred = self.models[h].predict(x)
            lo, hi = peluang.interval(pred, up, self.res[h])
            rows.append({
                "h": h, "valid_at": (at + pd.Timedelta(hours=h)).isoformat(),
                "now_cm": round(float(now), 1), "pred_cm": round(float(pred[0]), 1),
                "lo80_cm": round(float(lo[0]), 1), "hi80_cm": round(float(hi[0]), 1),
                "p_siaga3": round(float(peluang.exceedance(pred, up, self.res[h], tma.SIAGA3_CM)[0]), 4),
                "missing_features": int(x.isna().sum(axis=1).iloc[0]),
            })
        return rows


def _last_hash(log: Path) -> str:
    if not log.exists() or not log.stat().st_size:
        return GENESIS
    return json.loads(log.read_text(encoding="utf8").splitlines()[-1])["hash"]


def _hash(row: dict) -> str:
    body = {k: v for k, v in row.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def append(log: Path, rows: list[dict]) -> None:
    prev = _last_hash(log)
    with log.open("a", encoding="utf8") as f:
        for r in rows:
            r = {**r, "prev": prev}
            r["hash"] = prev = _hash(r)
            f.write(json.dumps(r, sort_keys=True) + "\n")


def chain_ok(log: Path) -> bool:
    prev = GENESIS
    for line in log.read_text(encoding="utf8").splitlines():
        r = json.loads(line)
        if r["prev"] != prev or r["hash"] != _hash(r):
            return False
        prev = r["hash"]
    return True


def verify(log: Path, levels: dict[str, pd.Series]) -> pd.DataFrame:
    rows = [json.loads(x) for x in log.read_text(encoding="utf8").splitlines()]
    d = pd.DataFrame(rows)
    d["issued_at"] = pd.to_datetime(d["issued_at"])
    d["obs_cm"] = np.nan
    for h, g in d.groupby("h"):
        d.loc[g.index, "obs_cm"] = tma.target(levels, pd.DatetimeIndex(g["issued_at"]), h)
    return d


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--archive", default="ml-service/data/tma_2020.xlsx.csv")
    ap.add_argument("--hours", type=float, default=0.0)
    ap.add_argument("--every-min", type=int, default=30)
    a = ap.parse_args()
    model, log = Trained(a.archive), Path(a.log)
    print("model", model.version, flush=True)
    end = time.time() + a.hours * 3600
    while True:
        now = datetime.now(WIB).replace(tzinfo=None, microsecond=0)
        at = pd.Timestamp(now).floor("min")
        try:
            rows = model.forecast(load_live(a.live), at)
            stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            append(log, [{"issued_at": at.isoformat(), "written_at_utc": stamp,
                          "model_version": model.version, **r} for r in rows])
            print(at, [(r["h"], r["pred_cm"], r["p_siaga3"]) for r in rows], flush=True)
        except Exception as e:  # satu putaran gagal tidak menghentikan uji coba
            print(at, "ERR", type(e).__name__, str(e)[:160], flush=True)
        step = a.every_min * 60
        wait = step - time.time() % step + 60  # satu menit setelah jam bulat
        if time.time() + wait > end:
            break
        time.sleep(wait)


if __name__ == "__main__":
    main()
