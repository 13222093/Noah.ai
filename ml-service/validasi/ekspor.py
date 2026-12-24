"""Ringkas hasil validasi menjadi satu JSON untuk halaman /operator/validasi."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import backtest, peluang, shadow, tma

ALERT_P = 0.2
RULE_CM = 700.0
REPLAY = ("2019-12-31 00:00", "2020-01-02 12:00")


def _r(x, n=1):
    return None if x is None or not np.isfinite(x) else round(float(x), n)


def replay_block(oof: pd.DataFrame) -> list[list]:
    """Prakiraan untuk jam replay di /operator, dari model yang dilatih tanpa
    blok 31 Des-4 Jan. Tiap baris: [dibuat, muka air, [[h, prakiraan, bawah, atas, peluang], ...]]."""
    g = oof[(oof["issued"] >= REPLAY[0]) & (oof["issued"] <= REPLAY[1])]
    return [[t.strftime("%Y-%m-%dT%H:%M"), _r(r["now"].iloc[0], 0),
             [[int(h), _r(p, 0), _r(lo, 0), _r(hi, 0), _r(q, 3)]
              for h, p, lo, hi, q in zip(r["h"], r["pred"], r["lo"], r["hi"], r["p_siaga3"])]]
            for t, r in g.sort_values("h").groupby("issued")]


def tma_block(csv: str) -> dict:
    levels = tma.load_archive(csv)
    raw = backtest.out_of_fold(levels)
    points = pd.DataFrame(backtest.score(raw))
    oof = peluang.out_of_fold(levels)
    s = peluang.summary(levels, oof)
    h3 = oof[oof["h"] == 3]
    series = [
        [(t + pd.Timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M"), _r(o), _r(p), _r(lo), _r(hi)]
        for t, o, p, lo, hi in zip(h3["issued"], h3["obs"], h3["pred"], h3["lo"], h3["hi"])
    ]
    alert = next(a for a in s["alerts"] if a["p_min"] == ALERT_P)
    lv = levels["manggarai"]
    cross = [peluang.crossing(lv, a) for a, _ in peluang.onsets(lv)]
    events = [
        {"onset": a.strftime("%Y-%m-%dT%H:%M"), "cross_est": c.round("min").strftime("%Y-%m-%dT%H:%M"),
         "peak_cm": _r(lv[(lv.index >= a) & (lv.index <= b)].max()),
         "lead_min": lead}
        for (a, b), c, lead in zip(peluang.onsets(lv), cross, alert["lead_min"])
    ]
    horizons = []
    for row in s["per_horizon"]:
        g = points[points["h"] == row["h"]].set_index("model")
        horizons.append({
            **row, "n": int(g.loc["ridge", "n"]),
            "mae_cm": g.loc["ridge", "mae_cm"], "mae_persistence_cm": g.loc["persistence", "mae_cm"],
            "mae_tren_cm": g.loc["tren", "mae_cm"], "mae_gbm_cm": g.loc["gbm", "mae_cm"],
            "skill": g.loc["ridge", "skill_vs_persistence"],
        })
    return {"alert_p": ALERT_P, "horizons": horizons, "events": events, "alerts": s["alerts"],
            "level_rule": peluang.level_rule(oof, lv, RULE_CM), "trend_rule": peluang.point_rule(raw[raw["model"] == "tren"], lv),
            "high_water": peluang.high_water(oof),
            "reliability": s["reliability"], "series_h3": series,
            "replay": replay_block(oof)}


def shadow_block(live_csv: str, log: str) -> dict | None:
    p = Path(log)
    if not p.exists():
        return None
    levels = shadow.load_live(live_csv)
    d = shadow.verify(p, levels)
    done = d[d["obs_cm"].notna()]
    per_h = []
    for h, g in done.groupby("h"):
        e = g["pred_cm"] - g["obs_cm"]
        e0 = g["now_cm"] - g["obs_cm"]
        per_h.append({
            "h": int(h), "n": int(len(g)), "mae_cm": _r(e.abs().mean()), "mae_persistence_cm": _r(e0.abs().mean()),
            "bias_cm": _r(e.mean()),
            "coverage80": _r(((g["obs_cm"] >= g["lo80_cm"]) & (g["obs_cm"] <= g["hi80_cm"])).mean(), 3),
        })
    lv = levels["manggarai"]
    start = d["issued_at"].min()
    obs = lv[lv.index >= start - pd.Timedelta(hours=1)]
    h3 = d[d["h"] == 3]
    return {
        "start": start.strftime("%Y-%m-%dT%H:%M"), "end": d["issued_at"].max().strftime("%Y-%m-%dT%H:%M"),
        "issued": int(d["issued_at"].nunique()), "forecasts": int(len(d)), "verified": int(len(done)),
        "model_version": str(d["model_version"].iloc[-1]), "chain_ok": shadow.chain_ok(p),
        "max_p": _r(d["p_siaga3"].max(), 4), "max_obs_cm": _r(obs.max()), "per_horizon": per_h,
        "obs": [[t.strftime("%Y-%m-%dT%H:%M"), _r(v)] for t, v in obs.items()],
        "h3": [[(t + pd.Timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M"), a, b, c]
               for t, a, b, c in zip(h3["issued_at"], h3["pred_cm"], h3["lo80_cm"], h3["hi80_cm"])],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--archive", default="ml-service/data/tma_2020.xlsx.csv")
    ap.add_argument("--live", default="ml-service/validasi/hasil/shadow_tma.csv")
    ap.add_argument("--log", default="ml-service/validasi/hasil/shadow_prakiraan.jsonl")
    ap.add_argument("--hand", default="ml-service/validasi/hasil/hand.json")
    ap.add_argument("--out", default="lib/ops/validasi/data.json")
    a = ap.parse_args()
    hand = Path(a.hand)
    doc = {"tma": tma_block(a.archive), "shadow": shadow_block(a.live, a.log),
           "hand": json.loads(hand.read_text(encoding="utf8")) if hand.exists() else None}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(doc, separators=(",", ":")), encoding="utf8")
    print(json.dumps({"events": doc["tma"]["events"], "horizons": doc["tma"]["horizons"],
                      "shadow": {k: v for k, v in (doc["shadow"] or {}).items() if k not in ("obs", "h3")}}, indent=1))


if __name__ == "__main__":
    main()
