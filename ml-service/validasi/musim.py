"""Uji model TMA pada beberapa musim hujan, dari riwayat Posko Banjir 2015-2026.

Aturan uji ditulis sebelum hasilnya dilihat:

1. Satu musim = 1 Juli sampai 30 Juni. Musim sebelum `TEST_FROM` dipakai untuk
   memilih model dan batas peluang. Musim sesudahnya hanya untuk uji akhir,
   dijalankan sekali.
2. Saat memilih, tiap musim diprakirakan oleh model yang hanya dilatih pada
   musim-musim sebelumnya. Untuk uji akhir, model dilatih pada semua musim
   sebelum `TEST_FROM` lalu dibekukan.
3. Batas peluang dipilih dengan satu aturan: jumlah alarm palsu tidak lebih
   banyak daripada aturan "muka air sudah 700 cm" pada musim pemilihan,
   lalu ambil yang paling sering memberi peringatan minimal 60 menit. Model
   dipilih dengan ukuran yang sama; kalau seri, yang errornya lebih kecil
   pada 3 jam saat air naik.
4. Lead time dihitung dari peringatan yang terus menyala sampai Siaga 3.
5. Model shadow mode (dilatih pada Januari 2020 saja, batas 20%) ikut diuji
   apa adanya pada musim yang sama.

Tahap `periksa` ditambahkan sesudah uji akhir untuk melihat apakah kesimpulannya
berubah kalau cara menghitungnya diganti. Hasilnya tidak dipakai untuk memilih apa pun.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import arsip, peluang, shadow, tma

TEST_FROM = pd.Timestamp("2023-07-01")
FIRST_DEV_TEST = 2017  # musim 2017/18 adalah musim pertama yang diprakirakan
RULE_CM = 700.0
USEFUL_MIN = 60
P_GRID = (.05, .075, .1, .125, .15, .2, .25, .3, .35, .4, .5, .6)
LEVEL_GRID = (640., 660., 680., 690., 700., 710., 720., 730., 740.)
KINDS = ("ridge", "gbm")
REPLAY = ("2019-12-31 00:00", "2020-01-02 12:00")


def season(t: pd.DatetimeIndex) -> np.ndarray:
    """Tahun awal musim: 1 Juli 2019-30 Juni 2020 -> 2019."""
    return np.asarray(t.year - (t.month < 7))


def table(levels: dict[str, pd.Series], freq: pd.Timedelta = tma.STEP):
    s = levels["manggarai"]
    issued = pd.date_range(s.index[0].ceil("30min"), s.index[-1], freq=freq)
    x = tma.features(levels, issued)
    keep = x["manggarai_now"].notna().to_numpy()
    x = x[keep]
    return x, {h: tma.target(levels, x.index, h) for h in tma.HORIZONS_H}


def _split(e: np.ndarray, up: np.ndarray) -> dict[bool, np.ndarray]:
    return {True: e[up], False: e[~up]}


def cross_residuals(x: pd.DataFrame, y: np.ndarray, train: np.ndarray, kind: str, h: int,
                    blocks: np.ndarray) -> dict[bool, np.ndarray]:
    """Error pada musim yang tidak ikut dilatih, diambil di dalam data latih."""
    up, e, u = peluang.rising(x), [], []
    for b in np.unique(blocks[train]):
        a, c = train & (blocks != b), train & (blocks == b)
        if a.sum() < 500 or not c.any():
            continue
        e.append(y[c] - tma.Forecaster(kind, h).fit(x[a], y[a]).predict(x[c]))
        u.append(up[c])
    if not e:
        raise ValueError("data latih perlu paling sedikit dua musim")
    return _split(np.concatenate(e), np.concatenate(u))


def forecast(x: pd.DataFrame, y: dict[int, np.ndarray], train: np.ndarray, test: np.ndarray,
             kind: str, blocks: np.ndarray) -> pd.DataFrame:
    """Latih pada `train`, prakirakan `test`."""
    up = peluang.rising(x)
    rows = []
    for h in tma.HORIZONS_H:
        tr = train & np.isfinite(y[h])
        res = cross_residuals(x, y[h], tr, kind, h, blocks)
        pred = tma.Forecaster(kind, h).fit(x[tr], y[h][tr]).predict(x[test])
        lo, hi = peluang.interval(pred, up[test], res)
        rows.append(pd.DataFrame({
            "issued": x.index[test], "h": h, "now": x["manggarai_now"].to_numpy()[test],
            "d1h": x["manggarai_d1h"].fillna(0).to_numpy()[test], "obs": y[h][test], "pred": pred,
            "lo": lo, "hi": hi, "p_siaga3": peluang.exceedance(pred, up[test], res, tma.SIAGA3_CM)}))
    return pd.concat(rows, ignore_index=True)


class SeasonModel(shadow.Trained):
    """Model uji akhir: dilatih pada semua musim sebelum `TEST_FROM`, lalu dibekukan."""

    def __init__(self, folder: str, kind: str = "gbm") -> None:
        x, y = table(arsip.load(folder))
        self.models, self.res = {}, {}
        digest = hashlib.sha256()
        for h in tma.HORIZONS_H:
            tr = np.asarray(x.index < TEST_FROM) & np.isfinite(y[h])
            self.models[h] = tma.Forecaster(kind, h).fit(x[tr], y[h][tr])
            self.res[h] = cross_residuals(x, y[h], tr, kind, h, season(x.index))
            digest.update(np.round(self.models[h].predict(x[tr]), 3).tobytes())
        self.version = f"{kind}-{x.index[0].year}-{TEST_FROM.year}-{digest.hexdigest()[:10]}"


def rolling(x, y, kind: str, seasons: list[int]) -> pd.DataFrame:
    se = season(x.index)
    out = [forecast(x, y, se < s, se == s, kind, se).assign(season=s) for s in seasons if (se == s).any()]
    return pd.concat(out, ignore_index=True)


def events(s: pd.Series, issued: pd.DatetimeIndex) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Kejadian Siaga 3 yang punya data satu jam sebelumnya."""
    lo, hi = issued.min(), issued.max()
    have = pd.Series(1, index=issued)
    ev = [(a, b) for a, b in peluang.onsets(s[(s.index >= lo) & (s.index <= hi)])]
    return [(a, b) for a, b in ev if len(have[a - pd.Timedelta(hours=2):a]) >= 2 and a > lo + pd.Timedelta(hours=2)]


def judge(on: pd.Series, ev: list[tuple], max_h: float = 6) -> dict:
    """`on`: menyala atau tidak pada tiap waktu prakiraan (indeks waktu).

    lead       : menit dari awal nyala yang tidak putus sampai Siaga 3
    lead_first : menit dari nyala pertama dalam 6 jam sebelum Siaga 3"""
    span, gap = pd.Timedelta(hours=max_h), pd.Timedelta(hours=3)
    t = on.index
    lead, first = [], []
    for a, _ in ev:
        w = on[(t >= a - span) & (t < a)]
        if not len(w) or not w.iloc[-1]:
            lead.append(None)
        else:
            off = np.flatnonzero(~w.to_numpy())
            st = w.index[off[-1] + 1] if len(off) else w.index[0]
            lead.append(int((a - st).total_seconds() // 60))
        first.append(int((a - w.index[w.to_numpy()][0]).total_seconds() // 60) if w.any() else None)
    false = [p for p, _ in false_alarms(on, ev, max_h)]
    got = [m for m in lead if m is not None]
    return {"events": len(ev), "warned": len(got), "useful": sum(m >= USEFUL_MIN for m in got),
            "median_lead_min": int(np.median(got)) if got else None,
            "false": len(false), "lead": lead, "lead_first": first,
            "false_start": [f.isoformat() for f in false]}


def false_alarms(on: pd.Series, ev: list[tuple], max_h: float = 6, rest_h: float = 6,
                 from_start: bool = False) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Episode peringatan yang tidak diikuti Siaga 3 dalam `max_h` jam.

    Batas `max_h` dihitung sejak episode berakhir, atau sejak episode mulai kalau
    `from_start`. Peringatan selama kejadian dan `rest_h` jam sesudahnya dilewati."""
    span, gap = pd.Timedelta(hours=max_h), pd.Timedelta(hours=3)
    starts = np.array([a.value for a, _ in ev])
    ends = np.array([(b + pd.Timedelta(hours=rest_h)).value for _, b in ev])
    eps: list[list[pd.Timestamp]] = []
    for ti in on.index[on.to_numpy()]:
        i = np.searchsorted(starts, ti.value, side="right") - 1
        if i >= 0 and ti.value <= ends[i]:
            continue
        if eps and ti - eps[-1][1] <= gap:
            eps[-1][1] = ti
        else:
            eps.append([ti, ti])
    out = []
    for p, q in eps:
        j = np.searchsorted(starts, p.value, side="right")
        if not (j < len(starts) and starts[j] <= ((p if from_start else q) + span).value):
            out.append((p, q))
    return out


def alarm(oof: pd.DataFrame, p_min: float) -> pd.Series:
    g = oof[oof["now"] < tma.SIAGA3_CM].groupby("issued")["p_siaga3"].max()
    return g >= p_min


def level_alarm(oof: pd.DataFrame, cm: float) -> pd.Series:
    g = oof[(oof["h"] == 1) & (oof["now"] < tma.SIAGA3_CM)].set_index("issued")["now"]
    return g >= cm


def trend_alarm(oof: pd.DataFrame, hours: float) -> pd.Series:
    g = oof[(oof["h"] == 1) & (oof["now"] < tma.SIAGA3_CM)].set_index("issued")
    return g["now"] + g["d1h"].clip(-60, 60) * hours >= tma.SIAGA3_CM


def errors(oof: pd.DataFrame) -> list[dict]:
    out = []
    for h, g in oof[oof["obs"].notna()].groupby("h"):
        row = {"h": int(h), "n": int(len(g))}
        up = g["d1h"] >= peluang.RISING_MANGGARAI_CM
        for name, k in (("", g), ("_naik", g[up]), ("_tinggi", g[g["obs"] >= tma.SIAGA3_CM])):
            e, e0 = (k["pred"] - k["obs"]).abs(), (k["now"] - k["obs"]).abs()
            tr = (k["now"] + k["d1h"].clip(-60, 60) * h - k["obs"]).abs()
            row |= {f"n{name}": int(len(k)), f"mae{name}": round(float(e.mean()), 1),
                    f"mae_tetap{name}": round(float(e0.mean()), 1), f"mae_tren{name}": round(float(tr.mean()), 1),
                    f"cakupan{name}": round(float(((k["obs"] >= k["lo"]) & (k["obs"] <= k["hi"])).mean()), 3)}
        out.append(row)
    return out


def curve(oof: pd.DataFrame, ev: list[tuple]) -> dict:
    slim = lambda r: {k: r[k] for k in ("events", "warned", "useful", "median_lead_min", "false")}  # noqa: E731
    return {"peluang": [{"p": p, **slim(judge(alarm(oof, p), ev))} for p in P_GRID],
            "tinggi": [{"cm": c, **slim(judge(level_alarm(oof, c), ev))} for c in LEVEL_GRID],
            "tren": [{"jam": h, **slim(judge(trend_alarm(oof, h), ev))} for h in (.5, 1, 2, 3)]}


def pick(cv: dict) -> float:
    """Aturan 3 di atas. Seri diputus oleh alarm palsu yang lebih sedikit."""
    limit = next(r["false"] for r in cv["tinggi"] if r["cm"] == RULE_CM)
    ok = [r for r in cv["peluang"] if r["false"] <= limit] or cv["peluang"][-1:]
    return max(ok, key=lambda r: (r["useful"], -r["false"]))["p"]


def develop(folder: str) -> dict:
    levels = arsip.load(folder)
    x, y = table(levels)
    seasons = [s for s in range(FIRST_DEV_TEST, TEST_FROM.year)]
    doc = {}
    for kind in KINDS:
        oof = rolling(x, y, kind, seasons)
        ev = events(levels["manggarai"], pd.DatetimeIndex(np.sort(oof["issued"].unique())))
        cv = curve(oof, ev)
        doc[kind] = {"errors": errors(oof), "curve": cv, "p_min": pick(cv)}
    return doc


def final(folder: str, kind: str, p_min: float) -> tuple[dict, pd.DataFrame]:
    levels = arsip.load(folder)
    x, y = table(levels)
    test = np.asarray(x.index >= TEST_FROM)
    oof = forecast(x, y, ~test, test, kind, season(x.index))
    return {"kind": kind, **report(oof, levels["manggarai"], p_min)}, oof


def week_bootstrap(a: dict, b: dict, ev: list[tuple], span: tuple, n: int = 5000, seed: int = 1) -> dict:
    """Selisih a - b beserta rentang 95%, dengan mengambil ulang minggu secara acak."""
    weeks = pd.period_range(*span, freq="W")
    at = lambda t: weeks.get_indexer(pd.DatetimeIndex(t).to_period("W"))  # noqa: E731
    useful = lambda r: np.array([m is not None and m >= USEFUL_MIN for m in r["lead"]], int)  # noqa: E731
    du = np.bincount(at([e for e, _ in ev]), useful(a) - useful(b), len(weeks))
    df = (np.bincount(at(a["false_start"]), minlength=len(weeks)) - np.bincount(at(b["false_start"]), minlength=len(weeks)))
    k = np.random.default_rng(seed).integers(0, len(weeks), (n, len(weeks)))
    ci = lambda d: [int(round(v)) for v in np.percentile(d[k].sum(1), [2.5, 97.5])]  # noqa: E731
    return {"useful": int(du.sum()), "useful_ci": ci(du), "false": int(df.sum()), "false_ci": ci(df)}


def check(folder: str, csv: str, kind: str, p_min: float) -> dict:
    """Kepekaan hasil uji akhir terhadap cara menghitung."""
    levels = arsip.load(folder)
    s = levels["manggarai"]
    x, y = table(levels)
    train = x[np.asarray(x.index < TEST_FROM)]
    # Batas mana yang terpilih kalau alarm palsu dihitung sejak peringatan mulai?
    dev = rolling(x, y, kind, list(range(FIRST_DEV_TEST, TEST_FROM.year)))
    ev_dev = events(s, pd.DatetimeIndex(np.sort(dev["issued"].unique())))
    early = lambda on, ev: len(false_alarms(on, ev, from_start=True))  # noqa: E731
    p_alt = pick({"tinggi": [{"cm": RULE_CM, "false": early(level_alarm(dev, RULE_CM), ev_dev)}],
                  "peluang": [{"p": p, "useful": judge(alarm(dev, p), ev_dev)["useful"], "false": early(alarm(dev, p), ev_dev)}
                              for p in P_GRID]})
    fine, _ = table(levels, pd.Timedelta(minutes=10))
    xs = pd.concat([train, fine[np.asarray(fine.index >= TEST_FROM)]])
    y = {h: tma.target(levels, xs.index, h) for h in tma.HORIZONS_H}
    test = np.asarray(xs.index >= TEST_FROM)
    oof10 = forecast(xs, y, ~test, test, kind, season(xs.index))
    oof = oof10[oof10["issued"].dt.minute.isin((0, 30))]
    first = frozen(folder, csv, str(TEST_FROM.date()))
    ev = events(s, pd.DatetimeIndex(np.sort(oof["issued"].unique())))
    slim = lambda r: {k: r[k] for k in ("events", "warned", "useful", "median_lead_min", "false")}  # noqa: E731
    count = lambda on, step_h: {  # noqa: E731
        "sejak_berakhir": len(false_alarms(on, ev)), "sejak_mulai": len(false_alarms(on, ev, from_start=True)),
        "tanpa_jeda": len(false_alarms(on, ev, rest_h=0)),
        "jam": round(sum(int(on[p:q].sum()) for p, q in false_alarms(on, ev)) * step_h)}
    # Kejadian yang hanya satu atau dua pembacaan melonjak lebih dari 30 cm: kemungkinan gangguan sensor.
    glitch = [a for a, b in ev if len(s[a:b]) <= 3 and s[a] - s[:a].iloc[-2] > 30]
    ev_ok = [e for e in ev if e[0] not in glitch]
    pairs = {"batas_uji": (alarm(oof, p_min), level_alarm(oof, RULE_CM)),
             "20_vs_730": (alarm(oof, .2), level_alarm(oof, 730)), "20_vs_tren1": (alarm(oof, .2), trend_alarm(oof, 1))}
    span = (oof["issued"].min(), oof["issued"].max())
    z = oof[(oof["now"] < tma.SIAGA3_CM) & oof["obs"].notna()]
    cal = []
    for lo, hi in ((0, .01), (.01, .05), (.05, .1), (.1, .2), (.2, .4), (.4, .75), (.75, 1.01)):
        k = z[(z["p_siaga3"] >= lo) & (z["p_siaga3"] < hi)]
        cal.append({"dari": lo, "sampai": min(hi, 1), "n": len(k), "peluang": round(float(k["p_siaga3"].mean()), 3),
                    "terjadi": round(float((k["obs"] >= tma.SIAGA3_CM).mean()), 3)})
    high = []
    for name, o in (("akhir", oof), ("pertama", first)):
        for h, k in o[(o["now"] >= tma.SIAGA3_CM) & o["obs"].notna()].groupby("h"):
            high.append({"model": name, "h": int(h), "n": len(k), "mae": round(float((k["pred"] - k["obs"]).abs().mean()), 1),
                         "mae_tetap": round(float((k["now"] - k["obs"]).abs().mean()), 1)})
    top = lambda on: [float(s[p:p + pd.Timedelta(hours=12)].max()) for p, _ in false_alarms(on, ev)]  # noqa: E731
    puncak = top(alarm(oof, p_min))
    return {"pemilihan_sejak_mulai": {"p": p_alt, "useful": judge(alarm(oof, p_alt), ev)["useful"], "false": early(alarm(oof, p_alt), ev)},
            "palsu": {"model": count(alarm(oof, p_min), .5), "aturan": count(level_alarm(oof, RULE_CM), .5)},
            "palsu_model_puncak_12_jam": {"n": len(puncak), "min_700": sum(v >= 700 for v in puncak), "min_740": sum(v >= 740 for v in puncak)},
            "tiap_10_menit": {"model": slim(judge(alarm(oof10, p_min), ev)), "aturan": slim(judge(level_alarm(oof10, RULE_CM), ev)),
                              "aturan_730": slim(judge(level_alarm(oof10, 730), ev))},
            "tanpa_gangguan_sensor": {"dibuang": [t.isoformat() for t in glitch], "model": slim(judge(alarm(oof, p_min), ev_ok)),
                                      "aturan": slim(judge(level_alarm(oof, RULE_CM), ev_ok))},
            "selisih": {k: week_bootstrap(judge(a, ev), judge(b, ev), ev, span) for k, (a, b) in pairs.items()},
            "kalibrasi": cal, "mae_saat_sudah_siaga3": high}


def frozen(folder: str, archive_csv: str, start: str, end: str | None = None) -> pd.DataFrame:
    """Prakiraan model shadow mode (dilatih pada Januari 2020 saja) untuk
    rentang lain, dengan data yang sudah terbit pada tiap waktu prakiraan."""
    model = shadow.Trained(archive_csv)
    x, y = table(arsip.load(folder))
    m = np.asarray(x.index >= pd.Timestamp(start))
    if end:
        m &= np.asarray(x.index < pd.Timestamp(end))
    x, up, rows = x[m], peluang.rising(x)[m], []
    for h in tma.HORIZONS_H:
        pred = model.models[h].predict(x)
        lo, hi = peluang.interval(pred, up, model.res[h])
        rows.append(pd.DataFrame({
            "issued": x.index, "h": h, "now": x["manggarai_now"].to_numpy(),
            "d1h": x["manggarai_d1h"].fillna(0).to_numpy(), "obs": y[h][m], "pred": pred, "lo": lo, "hi": hi,
            "p_siaga3": peluang.exceedance(pred, up, model.res[h], tma.SIAGA3_CM)}))
    return pd.concat(rows, ignore_index=True)


def by_season(ev: list[tuple], result: dict) -> dict[str, dict]:
    """Hasil `judge` dipecah per musim."""
    out: dict[str, dict] = {}
    blank = {"events": 0, "warned": 0, "useful": 0, "false": 0}
    of = lambda t: f"{int(season(pd.DatetimeIndex([t]))[0])}"  # noqa: E731
    for (a, _), m in zip(ev, result["lead"]):
        r = out.setdefault(of(a), dict(blank))
        r["events"] += 1
        r["warned"] += m is not None
        r["useful"] += m is not None and m >= USEFUL_MIN
    for f in result["false_start"]:
        out.setdefault(of(pd.Timestamp(f)), dict(blank))["false"] += 1
    return dict(sorted(out.items()))


def report(oof: pd.DataFrame, s: pd.Series, p_min: float) -> dict:
    ev = events(s, pd.DatetimeIndex(np.sort(oof["issued"].unique())))
    model, rule = judge(alarm(oof, p_min), ev), judge(level_alarm(oof, RULE_CM), ev)
    return {"model_season": by_season(ev, model), "rule_season": by_season(ev, rule), "p_min": p_min, "from": oof["issued"].min().isoformat(), "to": oof["issued"].max().isoformat(),
            "errors": errors(oof), "curve": curve(oof, ev),
            "model": model, "rule": rule,
            "event_list": [[a.isoformat(), b.isoformat(), float(s[a:b].max())] for a, b in ev]}


def replay_rows(oof: pd.DataFrame) -> list[list]:
    """Tiap baris: [dibuat, muka air, [[jam, prakiraan, bawah, atas, peluang], ...]]."""
    r = lambda v, n=0: round(float(v), n)  # noqa: E731
    g = oof[(oof["issued"] >= REPLAY[0]) & (oof["issued"] <= REPLAY[1])]
    return [[t.strftime("%Y-%m-%dT%H:%M"), r(q["now"].iloc[0]),
             [[int(h), r(p), r(lo), r(hi), r(c, 3)]
              for h, p, lo, hi, c in zip(q["h"], q["pred"], q["lo"], q["hi"], q["p_siaga3"])]]
            for t, q in g.sort_values("h").groupby("issued")]


def replay(folder: str, kind: str, p_min: float) -> dict:
    """Prakiraan untuk jam replay di /operator (banjir 1 Januari 2020), dari model
    yang hanya dilatih pada musim-musim sebelumnya (sebelum Juli 2019)."""
    levels = arsip.load(folder)
    x, y = table({k: s[s.index < "2020-07-01"] for k, s in levels.items()})
    oof = rolling(x, y, kind, [2019])
    g = oof[(oof["issued"] >= REPLAY[0]) & (oof["issued"] <= REPLAY[1])]
    ev = events(levels["manggarai"], pd.DatetimeIndex(np.sort(g["issued"].unique())))
    return {"alert_p": p_min, "trained_until": "2019-06-30",
            "events": [a.strftime("%Y-%m-%dT%H:%M") for a, _ in ev],
            "lead": judge(alarm(g, p_min), ev)["lead"], "lead_rule": judge(level_alarm(g, RULE_CM), ev)["lead"],
            "rows": replay_rows(oof)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arsip", required=True)
    ap.add_argument("--csv", default="ml-service/data/tma_2020.xlsx.csv")
    ap.add_argument("--tahap", choices=("pilih", "akhir", "replay", "periksa"), required=True)
    ap.add_argument("--model", default="gbm")
    ap.add_argument("--p", type=float, default=0.05)
    ap.add_argument("--out", default="ml-service/validasi/hasil")
    ap.add_argument("--simpan", help="folder untuk menyimpan seluruh prakiraan uji akhir (besar, tidak ikut repo)")
    a = ap.parse_args()
    out = Path(a.out)
    if a.tahap == "pilih":
        doc = develop(a.arsip)
    elif a.tahap == "replay":
        doc = replay(a.arsip, a.model, a.p)
    elif a.tahap == "periksa":
        doc = check(a.arsip, a.csv, a.model, a.p)
    else:
        doc, oof = final(a.arsip, a.model, a.p)
        old = frozen(a.arsip, a.csv, str(TEST_FROM.date()))
        doc["shadow_model"] = report(old, arsip.load(a.arsip)["manggarai"], 0.2)
        if a.simpan:
            oof.to_pickle(Path(a.simpan) / "oof_akhir.pkl")
            old.to_pickle(Path(a.simpan) / "oof_beku.pkl")
    (out / f"musim_{a.tahap}.json").write_text(json.dumps(doc, indent=1), encoding="utf8")
    print(json.dumps(doc)[:3000])


if __name__ == "__main__":
    main()
