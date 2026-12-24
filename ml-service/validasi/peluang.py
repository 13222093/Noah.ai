"""Peluang TMA melewati ambang, dari sebaran error model di luar data latih.

Prakiraan satu angka cenderung menebak nilai tengah, sehingga jarang menyebut
Siaga 3 sebelum terjadi. Di sini error model (dihitung hanya dari blok yang
tidak ikut dilatih) dipakai sebagai sebaran kemungkinan di sekitar prakiraan.
Sebaran dibedakan dua: air sedang naik, dan air tidak naik.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import backtest, tma

KIND = "ridge"
RISING_MANGGARAI_CM = 5.0
RISING_DEPOK_CM = 10.0
MIN_RESIDUALS = 30


def rising(x: pd.DataFrame) -> np.ndarray:
    return ((x["manggarai_d1h"].fillna(0) >= RISING_MANGGARAI_CM)
            | (x["depok_d1h"].fillna(0) >= RISING_DEPOK_CM)).to_numpy()


def exceedance(pred: np.ndarray, is_rising: np.ndarray, res: dict[bool, np.ndarray],
               thr: float) -> np.ndarray:
    out = np.empty(len(pred))
    for flag in (True, False):
        m = is_rising == flag
        r = np.sort(res[flag])
        # P(pred + r >= thr); koreksi (k + 0.5) / (n + 1) supaya tidak pernah 0 atau 1
        k = len(r) - np.searchsorted(r, thr - pred[m], side="left")
        out[m] = (k + 0.5) / (len(r) + 1)
    return out


def interval(pred: np.ndarray, is_rising: np.ndarray, res: dict[bool, np.ndarray],
             lo: float = 0.1, hi: float = 0.9) -> tuple[np.ndarray, np.ndarray]:
    a, b = np.empty(len(pred)), np.empty(len(pred))
    for flag in (True, False):
        m = is_rising == flag
        a[m] = pred[m] + np.quantile(res[flag], lo)
        b[m] = pred[m] + np.quantile(res[flag], hi)
    return a, b


def _masks(issued: pd.DatetimeIndex, a: str, b: str) -> tuple[np.ndarray, np.ndarray]:
    ta, tb = pd.Timestamp(a), pd.Timestamp(b)
    inside = np.asarray((issued >= ta) & (issued < tb))
    outside = np.asarray((issued < ta - backtest.PURGE) | (issued >= tb + backtest.PURGE))
    return inside, outside


def residuals(x: pd.DataFrame, y: np.ndarray, usable: np.ndarray, hours: float) -> dict[bool, np.ndarray]:
    """Error model pada blok yang tidak ikut dilatih, dipisah naik / tidak naik."""
    up = rising(x)
    pool: dict[bool, list[np.ndarray]] = {True: [], False: []}
    for _, a, b in backtest.FOLDS:
        inside, outside = _masks(x.index, a, b)
        te, tr = usable & inside, usable & outside
        if te.sum() == 0 or tr.sum() < 100:
            continue
        e = y[te] - tma.Forecaster(KIND, hours).fit(x[tr], y[tr]).predict(x[te])
        for flag in (True, False):
            pool[flag].append(e[up[te] == flag])
    out = {k: np.concatenate(v) for k, v in pool.items()}
    if len(out[True]) < MIN_RESIDUALS:
        out[True] = np.concatenate([out[True], out[False]])
    return out


def out_of_fold(levels: dict[str, pd.Series]) -> pd.DataFrame:
    s = levels["manggarai"]
    issued = pd.date_range(s.index[0].ceil("30min"), s.index[-1], freq=tma.STEP)
    x = tma.features(levels, issued)
    rows = []
    for h in tma.HORIZONS_H:
        y = tma.target(levels, issued, h)
        valid = np.isfinite(y) & x["manggarai_now"].notna().to_numpy()
        for name, a, b in backtest.FOLDS:
            inside, outside = _masks(issued, a, b)
            te, tr = valid & inside, valid & outside
            pred = tma.Forecaster(KIND, h).fit(x[tr], y[tr]).predict(x[te])
            res = residuals(x, y, tr, h)
            up = rising(x)[te]
            lo, hi = interval(pred, up, res)
            rows.append(pd.DataFrame({
                "issued": issued[te], "h": h, "fold": name,
                "now": x["manggarai_now"].to_numpy()[te], "obs": y[te], "pred": pred,
                "lo": lo, "hi": hi, "p_siaga3": exceedance(pred, up, res, tma.SIAGA3_CM),
            }))
    return pd.concat(rows, ignore_index=True)


def onsets(s: pd.Series, thr: float = tma.SIAGA3_CM, merge_h: float = 6) -> list[tuple]:
    above = s >= thr
    out: list[tuple] = []
    for t0 in s.index[above & ~above.shift(fill_value=False)]:
        ends = s.index[(s.index > t0) & ~above]
        t1 = ends[0] if len(ends) else s.index[-1]
        if out and t0 - out[-1][1] < pd.Timedelta(hours=merge_h):
            out[-1] = (out[-1][0], t1)
        else:
            out.append((t0, t1))
    return out


def alert_episodes(oof: pd.DataFrame, s: pd.Series, p_min: float, max_h: int = 6) -> dict:
    """Peringatan dihitung per episode, bukan per 30 menit: peringatan yang
    berjarak paling jauh 3 jam digabung. Episode benar bila Siaga 3 mulai
    dalam `max_h` jam sejak episode dimulai atau selama episode berlangsung."""
    ev = onsets(s)
    g = oof[(oof["h"] <= max_h) & (oof["now"] < tma.SIAGA3_CM) & (oof["p_siaga3"] >= p_min)]
    t = pd.DatetimeIndex(sorted(g["issued"].unique()))
    eps: list[list[pd.Timestamp]] = []
    for ti in t:
        in_event = any(a <= ti <= b for a, b in ev)
        if in_event:
            continue
        if eps and ti - eps[-1][1] <= pd.Timedelta(hours=3):
            eps[-1][1] = ti
        else:
            eps.append([ti, ti])
    lead, used = [], set()
    for a, _ in ev:
        hit = [i for i, (p, q) in enumerate(eps)
               if p < a <= max(p + pd.Timedelta(hours=max_h), q + pd.Timedelta(hours=max_h))]
        used.update(hit)
        near = [ti for ti in t if a - pd.Timedelta(hours=max_h) <= ti < a]
        lead.append(int((a - min(near)).total_seconds() // 60) if hit and near else None)
    # Episode sesaat setelah kejadian (air masih tinggi lalu turun) bukan
    # peringatan dini, tetapi juga bukan alarm palsu; dihitung terpisah.
    tail = [i for i, (p, _) in enumerate(eps) if i not in used
            and any(b <= p <= b + pd.Timedelta(hours=6) for _, b in ev)]
    false = [eps[i][0] for i in range(len(eps)) if i not in used and i not in tail]
    n = len(ev)
    hits = sum(x is not None for x in lead)
    return {"p_min": p_min, "events": n, "warned": hits, "lead_min": lead,
            "false_episodes": len(false), "false_start": [f.isoformat() for f in false],
            "tail_episodes": len(tail),
            "pod": round(hits / n, 2) if n else None,
            "far": round(len(false) / (len(false) + hits), 2) if hits + len(false) else None}


def crossing(s: pd.Series, onset: pd.Timestamp, thr: float = tma.SIAGA3_CM) -> pd.Timestamp:
    """Perkiraan waktu air melewati ambang, interpolasi lurus antara dua pembacaan.

    Arsip dibaca kira-kira setiap 30 menit, jadi pembacaan pertama di atas
    ambang bisa tertinggal sampai setengah jam dari kejadian sebenarnya."""
    before = s.index[s.index < onset]
    if len(before) == 0:
        return onset
    a, va, vb = before[-1], s[before[-1]], s[onset]
    return a + (onset - a) * float((thr - va) / (vb - va)) if vb > va else onset


def level_rule(oof: pd.DataFrame, s: pd.Series, cm: float, max_h: int = 6) -> dict:
    """Pembanding tanpa model: beri peringatan begitu muka air sudah `cm`."""
    g = oof[oof["h"] == oof["h"].min()].assign(p_siaga3=lambda d: (d["now"] >= cm).astype(float))
    r = alert_episodes(g, s, 0.5, max_h)
    return {"level_cm": cm, **{k: r[k] for k in ("events", "warned", "lead_min", "false_episodes")}}


def point_rule(rows: pd.DataFrame, s: pd.Series, thr: float = tma.SIAGA3_CM, max_h: int = 6) -> dict:
    """Pembanding: beri peringatan bila prakiraan satu angka mencapai ambang."""
    r = alert_episodes(rows.assign(p_siaga3=(rows["pred"] >= thr).astype(float)), s, 0.5, max_h)
    return {k: r[k] for k in ("events", "warned", "lead_min", "false_episodes")}


def high_water(oof: pd.DataFrame, thr: float = tma.SIAGA3_CM) -> list[dict]:
    """Ketepatan khusus saat muka air yang terjadi berada di atas ambang.

    Rata-rata sebulan didominasi hari tenang, jadi angka ini dilaporkan terpisah."""
    out = []
    for h, g in oof[oof["obs"] >= thr].groupby("h"):
        out.append({"h": int(h), "n": int(len(g)),
                    "mae_cm": round(float((g["pred"] - g["obs"]).abs().mean()), 1),
                    "mae_persistence_cm": round(float((g["now"] - g["obs"]).abs().mean()), 1),
                    "coverage80": round(float(((g["obs"] >= g["lo"]) & (g["obs"] <= g["hi"])).mean()), 3)})
    return out


def reliability(oof: pd.DataFrame, bins=(0, .05, .1, .2, .35, .5, .75, 1.0)) -> list[dict]:
    o = (oof["obs"] >= tma.SIAGA3_CM).to_numpy()
    p = oof["p_siaga3"].to_numpy()
    out = []
    for a, b in zip(bins[:-1], bins[1:]):
        m = (p >= a) & (p < b if b < 1 else p <= b)
        if m.sum():
            out.append({"from": a, "to": b, "n": int(m.sum()), "mean_p": round(float(p[m].mean()), 3),
                        "observed": round(float(o[m].mean()), 3)})
    return out


def summary(levels: dict[str, pd.Series], oof: pd.DataFrame) -> dict:
    o = (oof["obs"] >= tma.SIAGA3_CM).astype(float)
    cover = ((oof["obs"] >= oof["lo"]) & (oof["obs"] <= oof["hi"]))
    now = (oof["now"] >= tma.SIAGA3_CM).astype(float)
    per_h = []
    for h, g in oof.groupby("h"):
        i = g.index
        b, bp = float(((g["p_siaga3"] - o[i]) ** 2).mean()), float(((now[i] - o[i]) ** 2).mean())
        per_h.append({"h": int(h), "coverage80": round(float(cover[i].mean()), 3),
                      "width_cm": round(float((g["hi"] - g["lo"]).mean()), 1),
                      "brier": round(b, 4), "brier_persistence": round(bp, 4),
                      "bss": round(1 - b / bp, 3)})
    s = levels["manggarai"]
    return {"per_horizon": per_h, "reliability": reliability(oof),
            "alerts": [alert_episodes(oof, s, p) for p in (.1, .2, .3, .4, .5)]}


if __name__ == "__main__":
    import json

    L = tma.load_archive("ml-service/data/tma_2020.xlsx.csv")
    o = out_of_fold(L)
    r = summary(L, o)
    for k in r["per_horizon"] + r["reliability"] + r["alerts"]:
        print(json.dumps(k))
