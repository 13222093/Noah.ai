"""Ringkas hasil validasi menjadi satu JSON untuk halaman /operator/validasi."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import backtest, langsung, peluang, shadow, tma

ALERT_P = 0.2
RULE_CM = 700.0


def _r(x, n=1):
    return None if x is None or not np.isfinite(x) else round(float(x), n)


def musim_block(folder: Path) -> dict:
    """Uji beberapa musim (`musim.py`), diringkas untuk halaman dan laporan."""
    akhir = json.loads((folder / "musim_akhir.json").read_text(encoding="utf8"))
    pilih = json.loads((folder / "musim_pilih.json").read_text(encoding="utf8"))[akhir["kind"]]
    slim = lambda r: {k: r[k] for k in ("events", "warned", "useful", "median_lead_min", "false")}  # noqa: E731
    at = lambda c, key, v: slim(next(r for r in c if r[key] == v))  # noqa: E731
    p, old = akhir["p_min"], akhir["shadow_model"]
    return {
        "kind": akhir["kind"], "alert_p": p, "rule_cm": RULE_CM, "train_from": "2015-01", "from": akhir["from"][:10],
        "to": akhir["to"][:10], "model": slim(akhir["model"]), "rule": slim(akhir["rule"]),
        "seasons": [{"year": int(y), "events": m["events"], "useful": m["useful"], "false": m["false"],
                     "rule_useful": akhir["rule_season"][y]["useful"], "rule_false": akhir["rule_season"][y]["false"]}
                    for y, m in akhir["model_season"].items()],
        "horizons": [{"h": r["h"], "n": r["n"], "mae_cm": r["mae"], "mae_persistence_cm": r["mae_tetap"],
                      "coverage80": r["cakupan"], "n_high": r["n_tinggi"], "mae_high_cm": r["mae_tinggi"],
                      "mae_persistence_high_cm": r["mae_tetap_tinggi"], "coverage80_high": r["cakupan_tinggi"]}
                     for r in akhir["errors"]],
        "curve": {"model": [{"at": r["p"], "useful": r["useful"], "false": r["false"]} for r in akhir["curve"]["peluang"]],
                  "rule": [{"at": r["cm"], "useful": r["useful"], "false": r["false"]} for r in akhir["curve"]["tinggi"]],
                  "trend": [{"at": r["jam"], "useful": r["useful"], "false": r["false"]} for r in akhir["curve"]["tren"]]},
        "selection": {"model": at(pilih["curve"]["peluang"], "p", p), "rule": at(pilih["curve"]["tinggi"], "cm", RULE_CM)},
        "first_model": {"alert_p": old["p_min"], **slim(old["model"]),
                        "strict": {"at": 0.4, **slim(next(r for r in old["curve"]["peluang"] if r["p"] == 0.4))},
                        "horizons": [{"h": r["h"], "mae_cm": r["mae"], "mae_high_cm": r["mae_tinggi"]} for r in old["errors"]]},
    }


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
            "reliability": s["reliability"], "series_h3": series}


def shadow_block(live_csv: str, log: str, load=shadow.load_live) -> dict | None:
    p = Path(log)
    if not p.exists():
        return None
    levels = load(live_csv)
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
    ap.add_argument("--live-musim", default="ml-service/validasi/hasil/shadow_musim_tma.csv")
    ap.add_argument("--log-musim", default="ml-service/validasi/hasil/shadow_musim_prakiraan.jsonl")
    ap.add_argument("--hand", default="ml-service/validasi/hasil/hand.json")
    ap.add_argument("--out", default="lib/ops/validasi/data.json")
    a = ap.parse_args()
    hand = Path(a.hand)
    hasil = hand.parent
    doc = {"musim": musim_block(hasil), "replay": json.loads((hasil / "musim_replay.json").read_text(encoding="utf8")),
           "tma": tma_block(a.archive), "shadow": shadow_block(a.live, a.log),
           "shadow_musim": shadow_block(a.live_musim, a.log_musim, langsung.load),
           "hand": json.loads(hand.read_text(encoding="utf8")) if hand.exists() else None}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(doc, separators=(",", ":")), encoding="utf8")
    brief = lambda b: {k: v for k, v in (b or {}).items() if k not in ("obs", "h3")}  # noqa: E731
    print(json.dumps({"musim": doc["musim"], "shadow": brief(doc["shadow"]), "shadow_musim": brief(doc["shadow_musim"])}))


if __name__ == "__main__":
    main()
