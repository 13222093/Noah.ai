"""Backtest model TMA pada arsip DSDA Januari 2020.

Aturan uji ditetapkan sebelum melihat hasil:
- lima blok waktu berurutan; satu blok diuji, sisanya dilatih;
- data latih dalam 12 jam di sekitar blok uji dibuang (purge);
- empat model dinilai dengan data yang sama, termasuk dua baseline tanpa ML.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import tma

FOLDS = [
    ("1-3 Jan", "2019-12-31 12:00", "2020-01-04 12:00"),
    ("6-12 Jan", "2020-01-04 12:00", "2020-01-13 00:00"),
    ("13-18 Jan", "2020-01-13 00:00", "2020-01-19 00:00"),
    ("19-24 Jan", "2020-01-19 00:00", "2020-01-25 00:00"),
    ("25-31 Jan", "2020-01-25 00:00", "2020-02-01 12:00"),
]
PURGE = pd.Timedelta(hours=12)


def contingency(pred: np.ndarray, obs: np.ndarray, thr: float) -> dict:
    p, o = pred >= thr, obs >= thr
    hit, miss, fa = int((p & o).sum()), int((~p & o).sum()), int((p & ~o).sum())
    ratio = lambda a, b: round(a / b, 3) if b else None  # noqa: E731
    return {
        "hit": hit, "miss": miss, "false_alarm": fa, "correct_negative": int((~p & ~o).sum()),
        "pod": ratio(hit, hit + miss), "far": ratio(fa, hit + fa), "csi": ratio(hit, hit + miss + fa),
    }


def onset_skill(issued: pd.DatetimeIndex, now: np.ndarray, pred: np.ndarray, obs: np.ndarray,
                thr: float) -> dict:
    """Kasus yang penting bagi operator: sekarang masih di bawah ambang,
    pada waktu sasaran sudah di atas ambang."""
    below = now < thr
    return contingency(pred[below], obs[below], thr)


def out_of_fold(levels: dict[str, pd.Series]) -> pd.DataFrame:
    s = levels["manggarai"]
    issued = pd.date_range(s.index[0].ceil("30min"), s.index[-1], freq=tma.STEP)
    x = tma.features(levels, issued)
    rows = []
    for h in tma.HORIZONS_H:
        y = tma.target(levels, issued, h)
        valid = np.isfinite(y) & x["manggarai_now"].notna().to_numpy()
        for name, a, b in FOLDS:
            a, b = pd.Timestamp(a), pd.Timestamp(b)
            test = valid & (issued >= a) & (issued < b)
            train = valid & ((issued < a - PURGE) | (issued >= b + PURGE))
            for kind in tma.MODELS:
                m = tma.Forecaster(kind, h).fit(x[train], y[train])
                rows.append(pd.DataFrame({
                    "issued": issued[test], "h": h, "fold": name, "model": kind,
                    "now": x["manggarai_now"].to_numpy()[test], "obs": y[test],
                    "pred": m.predict(x[test]),
                }))
    return pd.concat(rows, ignore_index=True)


def score(oof: pd.DataFrame) -> list[dict]:
    out = []
    for (h, kind), g in oof.groupby(["h", "model"], sort=False):
        err = (g["pred"] - g["obs"]).to_numpy()
        base = (g["now"] - g["obs"]).to_numpy()
        out.append({
            "h": int(h), "model": kind, "n": int(len(g)),
            "mae_cm": round(float(np.abs(err).mean()), 1),
            "rmse_cm": round(float(np.sqrt((err**2).mean())), 1),
            # 0 = sama dengan persistence, 1 = sempurna, negatif = lebih buruk
            "skill_vs_persistence": round(float(1 - (err**2).sum() / (base**2).sum()), 3),
            "siaga3": contingency(g["pred"].to_numpy(), g["obs"].to_numpy(), tma.SIAGA3_CM),
            "siaga3_onset": onset_skill(g["issued"], g["now"].to_numpy(), g["pred"].to_numpy(),
                                        g["obs"].to_numpy(), tma.SIAGA3_CM),
        })
    return out


def events(levels: dict[str, pd.Series], oof: pd.DataFrame, kind: str) -> list[dict]:
    """Untuk tiap kenaikan ke Siaga 3: prakiraan paling awal yang sudah
    menyebut >= 750 cm pada horizon berapa pun sampai 6 jam, dan lead time-nya."""
    s = levels["manggarai"]
    above = s >= tma.SIAGA3_CM
    starts = s.index[above & ~above.shift(fill_value=False)]
    out, last = [], None
    for t0 in starts:
        if last is not None and t0 - last < pd.Timedelta(hours=6):
            continue  # turun sebentar lalu naik lagi: satu kejadian
        ends = s.index[(s.index > t0) & ~above]
        last = ends[0] if len(ends) else s.index[-1]
        g = oof[(oof["model"] == kind) & (oof["issued"] < t0)
                & (oof["issued"] >= t0 - pd.Timedelta(hours=6)) & (oof["pred"] >= tma.SIAGA3_CM)
                & (oof["now"] < tma.SIAGA3_CM)]
        g = g[g["issued"] + pd.to_timedelta(g["h"], unit="h") >= t0]
        first = g["issued"].min() if len(g) else None
        out.append({
            "onset": t0.isoformat(), "peak_cm": float(s[(s.index >= t0) & (s.index <= last)].max()),
            "warned": first is not None,
            "lead_min": int((t0 - first).total_seconds() // 60) if first is not None else None,
        })
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="ml-service/data/tma_2020.xlsx.csv")
    ap.add_argument("--out", default="ml-service/validasi/hasil")
    a = ap.parse_args()
    levels = tma.load_archive(a.csv)
    oof = out_of_fold(levels)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    oof.to_csv(out / "tma_oof.csv", index=False, float_format="%.1f", date_format="%Y-%m-%dT%H:%M")
    table = score(oof)
    doc = {"folds": [f[0] for f in FOLDS], "purge_h": 12, "latency_min": 10, "scores": table,
           "events": {k: events(levels, oof, k) for k in tma.MODELS}}
    (out / "tma_backtest.json").write_text(json.dumps(doc, indent=1), encoding="utf8")
    for r in table:
        s, o = r["siaga3"], r["siaga3_onset"]
        print(f"+{r['h']}h {r['model']:<12} n={r['n']} MAE={r['mae_cm']:>5} RMSE={r['rmse_cm']:>5} "
              f"skill={r['skill_vs_persistence']:>6} | S3 POD={s['pod']} FAR={s['far']} CSI={s['csi']} "
              f"| onset hit={o['hit']} miss={o['miss']} fa={o['false_alarm']}")
    for k, ev in doc["events"].items():
        print(k, [(e["onset"][5:16], e["peak_cm"], e["lead_min"]) for e in ev])


if __name__ == "__main__":
    main()
