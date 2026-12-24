"""Prediksi tinggi muka air (TMA) Manggarai 1, 2, 3, dan 6 jam ke depan.

Rantai Ciliwung: Bendung Katulampa (hulu) -> Pos Depok -> Pintu Air Manggarai.
Semua fitur hanya memakai data yang sudah terbit saat prakiraan dibuat
(`LATENCY`), dan paling jauh `LOOKBACK` ke belakang supaya model yang sama bisa
langsung dipakai di shadow mode.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

STATIONS = {
    "manggarai": "PA. Manggarai",
    "depok": "PS. Depok",
    "katulampa": "PS. Katulampa (Hulu)",
}
HORIZONS_H = (1, 2, 3, 6)
SIAGA3_CM = 750.0
STEP = pd.Timedelta(minutes=30)
LATENCY = pd.Timedelta(minutes=10)
MAX_AGE = pd.Timedelta(minutes=90)  # observasi lebih tua dari ini dianggap hilang
LOOKBACK_H = (0.5, 1, 2, 3)
MODELS = ("persistence", "tren", "ridge", "gbm")


def load_archive(csv: str) -> dict[str, pd.Series]:
    """Arsip DSDA 2020 (mm) menjadi deret cm per pos, tanpa duplikat waktu."""
    raw = pd.read_csv(csv)
    raw["name"] = raw["nama_pintu_air"].str.strip()
    raw["ts"] = pd.to_datetime(raw["tanggal"])
    raw = raw[raw["ts"] >= "2019-12-31 12:00"]
    out = {}
    for key, name in STATIONS.items():
        s = raw[raw["name"] == name].drop_duplicates("ts").set_index("ts")["tinggi_air"]
        out[key] = (s.sort_index() / 10.0).astype(float)
    return out


def asof(series: pd.Series, at: pd.DatetimeIndex, max_age: pd.Timedelta = MAX_AGE) -> np.ndarray:
    """Nilai terakhir pada atau sebelum `at`; NaN kalau sudah terlalu tua."""
    left = pd.DataFrame({"t": at})
    right = pd.DataFrame({"t": series.index, "v": series.to_numpy()}).sort_values("t")
    left["t"] = left["t"].astype("datetime64[ns]")
    right["t"] = right["t"].astype("datetime64[ns]")
    order = np.argsort(left["t"].to_numpy(), kind="stable")
    got = pd.merge_asof(left.iloc[order], right, on="t", tolerance=max_age)["v"].to_numpy()
    out = np.empty(len(at))
    out[order] = got
    return out


def features(levels: dict[str, pd.Series], issued: pd.DatetimeIndex) -> pd.DataFrame:
    cols: dict[str, np.ndarray] = {}
    known = issued - LATENCY
    for key in STATIONS:
        now = asof(levels[key], known)
        cols[f"{key}_now"] = now
        for back in LOOKBACK_H:
            past = asof(levels[key], known - pd.Timedelta(hours=back))
            cols[f"{key}_d{back:g}h"] = now - past
    return pd.DataFrame(cols, index=issued)


def target(levels: dict[str, pd.Series], issued: pd.DatetimeIndex, hours: float) -> np.ndarray:
    """TMA teramati di waktu sasaran: interpolasi linier hanya antar dua
    pengamatan yang berjarak paling jauh 60 menit; selain itu NaN."""
    s = levels["manggarai"]
    t = s.index.to_numpy().astype("datetime64[s]").astype("int64")
    v = s.to_numpy()
    x = (issued + pd.Timedelta(hours=hours)).to_numpy().astype("datetime64[s]").astype("int64")
    right = np.searchsorted(t, x, side="left")
    ok = (right > 0) & (right < len(t))
    out = np.full(len(x), np.nan)
    r = right[ok]
    exact = t[r] == x[ok]
    gap = t[r] - t[r - 1]
    w = (x[ok] - t[r - 1]) / gap
    val = v[r - 1] * (1 - w) + v[r] * w
    out[ok] = np.where(exact, v[r], np.where(gap <= 3600, val, np.nan))
    return out


@dataclass
class Forecaster:
    """Satu model per horizon; sasaran berupa perubahan terhadap TMA terakhir."""

    kind: str
    hours: float
    est: object | None = None
    fill: pd.Series | None = None

    def fit(self, x: pd.DataFrame, y: np.ndarray) -> "Forecaster":
        if self.kind in ("persistence", "tren"):
            return self
        self.fill = x.median()
        dy = y - x["manggarai_now"].to_numpy()
        if self.kind == "ridge":
            self.est = make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(-1, 4, 16)))
            self.est.fit(x.fillna(self.fill), dy)
        elif self.kind == "gbm":
            self.est = HistGradientBoostingRegressor(
                max_iter=150, learning_rate=0.05, max_leaf_nodes=8, min_samples_leaf=25,
                l2_regularization=5.0, random_state=0,
            )
            self.est.fit(x, dy)
        else:
            raise ValueError(self.kind)
        return self

    def predict(self, x: pd.DataFrame) -> np.ndarray:
        now = x["manggarai_now"].to_numpy()
        if self.kind == "persistence":
            return now
        if self.kind == "tren":
            slope = np.clip(x["manggarai_d1h"].fillna(0.0).to_numpy(), -60, 60)
            return now + slope * self.hours
        assert self.est is not None
        xx = x.fillna(self.fill) if self.kind == "ridge" else x
        return now + self.est.predict(xx)
