"""Tes modul validasi. Jalankan dari akar repo:
PYTHONPATH=ml-service python -m pytest ml-service/tests/validasi -q
"""

import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from validasi import ambil, backtest, ekspor, hand, peluang, shadow, tma

T0 = pd.Timestamp("2020-01-01 00:00")


def deret(nilai, langkah="30min", mulai=T0):
    return pd.Series(np.asarray(nilai, float), index=pd.date_range(mulai, periods=len(nilai), freq=langkah))


def level(n=200):
    t = np.arange(n)
    return {"manggarai": deret(600 + 40 * np.sin(t / 9)), "depok": deret(120 + 30 * np.sin(t / 7)),
            "katulampa": deret(30 + 10 * np.sin(t / 5))}


# --- fitur dan sasaran -------------------------------------------------------

def test_fitur_tidak_melihat_data_setelah_prakiraan_dibuat():
    lv = level()
    issued = pd.DatetimeIndex([T0 + pd.Timedelta(hours=30)])
    sebelum = tma.features(lv, issued)
    for k in lv:  # ubah semua data yang belum terbit pada saat itu
        lv[k] = lv[k].copy()
        lv[k][lv[k].index > issued[0] - tma.LATENCY] = 9999.0
    pd.testing.assert_frame_equal(sebelum, tma.features(lv, issued))


def test_asof_menolak_data_terlalu_tua():
    s = deret([500, 510])
    at = pd.DatetimeIndex([T0 + pd.Timedelta(minutes=45), T0 + pd.Timedelta(hours=5)])
    got = tma.asof(s, at)
    assert got[0] == 510 and np.isnan(got[1])


def test_sasaran_kosong_bila_ada_celah_data():
    s = pd.Series([500.0, 520.0, 700.0], index=[T0, T0 + pd.Timedelta(minutes=30), T0 + pd.Timedelta(hours=4)])
    y = tma.target({"manggarai": s}, pd.DatetimeIndex([T0 - pd.Timedelta(minutes=45), T0 + pd.Timedelta(hours=1)]), 1)
    assert y[0] == pytest.approx(510)  # 00:15, di antara dua pengamatan
    assert np.isnan(y[1])  # 02:00, di tengah celah 3,5 jam


def test_persistence_sama_dengan_nilai_terakhir():
    lv = level()
    x = tma.features(lv, pd.date_range(T0 + pd.Timedelta(hours=5), periods=5, freq="30min"))
    assert np.array_equal(tma.Forecaster("persistence", 3).predict(x), x["manggarai_now"].to_numpy())


# --- skor --------------------------------------------------------------------

def test_tabel_kontingensi():
    c = backtest.contingency(np.array([760, 760, 700, 700]), np.array([800, 700, 800, 700]), 750)
    assert (c["hit"], c["false_alarm"], c["miss"], c["correct_negative"]) == (1, 1, 1, 1)
    assert c["pod"] == 0.5 and c["far"] == 0.5 and c["csi"] == pytest.approx(1 / 3, abs=1e-3)


def test_kejadian_yang_turun_sebentar_dihitung_satu():
    s = deret([700, 760, 760, 740, 760, 700] + [700] * 30 + [760, 700])
    assert len(peluang.onsets(s)) == 2


def test_peringatan_dan_alarm_palsu_per_episode():
    s = deret([700] * 20 + [760] * 4 + [700] * 60)
    onset = s.index[20]
    rows = [(onset - pd.Timedelta(hours=2), 0.4), (onset - pd.Timedelta(hours=1), 0.6),  # satu episode benar
            (onset + pd.Timedelta(hours=20), 0.5), (onset + pd.Timedelta(hours=21), 0.5)]  # satu alarm palsu
    oof = pd.DataFrame([{"issued": t, "h": 3, "now": 700.0, "p_siaga3": p} for t, p in rows])
    a = peluang.alert_episodes(oof, s, 0.3)
    assert a["warned"] == 1 and a["lead_min"] == [120] and a["false_episodes"] == 1


def test_waktu_lewat_ambang_diinterpolasi_di_antara_dua_pembacaan():
    s = deret([700, 740, 760, 800])
    onset = s.index[2]
    assert peluang.crossing(s, onset, 750) == s.index[1] + pd.Timedelta(minutes=15)
    assert peluang.crossing(s.iloc[2:], onset, 750) == onset


def test_aturan_muka_air_dan_ketepatan_saat_air_tinggi():
    s = deret([600] * 6 + [710, 760, 800] + [600] * 30)
    now = s.iloc[:30]
    oof = pd.DataFrame({"issued": now.index, "h": 1, "now": now.to_numpy(),
                        "obs": s.iloc[2:32].to_numpy(dtype=float)})
    oof["pred"], oof["lo"], oof["hi"] = oof["obs"] - 10, oof["obs"] - 20, oof["obs"] - 5
    r = peluang.level_rule(oof, s, 700)
    assert (r["warned"], r["lead_min"], r["false_episodes"]) == (1, [30], 0)
    hw = peluang.high_water(oof)
    assert hw[0]["n"] == 2 and hw[0]["mae_cm"] == 10 and hw[0]["coverage80"] == 0


def test_aturan_prakiraan_satu_angka():
    s = deret([600] * 6 + [710, 760, 800] + [600] * 30)
    rows = pd.DataFrame({"issued": s.index[:30], "h": 1, "now": s.iloc[:30].to_numpy(),
                         "pred": s.iloc[2:32].to_numpy(dtype=float)})
    r = peluang.point_rule(rows, s)
    assert (r["warned"], r["lead_min"], r["false_episodes"]) == (1, [60], 0)


def test_prakiraan_replay_hanya_memuat_jam_replay_dan_urut():
    t = pd.to_datetime(["2019-12-30 23:30", "2020-01-01 01:00", "2020-01-01 01:30", "2020-01-02 12:30"])
    oof = pd.DataFrame([{"issued": x, "h": h, "now": 659.0, "pred": 700.4, "lo": 670.0, "hi": 738.0, "p_siaga3": .0812}
                        for x in t for h in (6, 1)])
    out = ekspor.replay_block(oof)
    assert [r[0] for r in out] == ["2020-01-01T01:00", "2020-01-01T01:30"]
    assert out[0][1] == 659 and out[0][2] == [[1, 700.0, 670.0, 738.0, 0.081], [6, 700.0, 670.0, 738.0, 0.081]]


def test_peluang_naik_bersama_prakiraan_dan_tidak_pernah_mutlak():
    res = {True: np.linspace(-50, 50, 101), False: np.linspace(-5, 5, 101)}
    p = peluang.exceedance(np.array([500.0, 720.0, 750.0, 900.0]), np.array([True] * 4), res, 750)
    assert np.all(np.diff(p) >= 0) and p[0] > 0 and p[-1] < 1
    assert p[2] == pytest.approx(0.5, abs=0.02)


# --- HAND --------------------------------------------------------------------

def lembah(n=41):
    """Lembah bentuk V: sungai di kolom tengah, miring ke selatan."""
    r, c = np.mgrid[0:n, 0:n]
    return np.abs(c - n // 2) * 2.0 + (n - r) * 0.1


def test_hand_nol_di_sungai_dan_naik_ke_lereng():
    z = lembah()
    out = hand.hand(z, drain_cells=60)
    tengah = z.shape[1] // 2
    baris = out["hand"][25]
    assert out["drain"][25, tengah] and baris[tengah] == 0
    assert baris[tengah + 6] == pytest.approx(12, abs=1.0)
    assert np.all(np.diff(baris[tengah + 1:tengah + 12]) > 0)


def test_cekungan_terisi_dan_air_tetap_keluar():
    z = lembah()
    z[15:18, 30:33] -= 8  # lubang buatan di lereng
    filled, recv, order = hand.fill_and_route(z)
    assert np.all(filled >= z)
    acc = hand.accumulate(hand.steepest(filled, recv, order), order)
    assert acc.reshape(z.shape)[[0, -1]].sum() + acc.reshape(z.shape)[1:-1, [0, -1]].sum() >= z.size


def test_hand_tidak_pernah_negatif():
    z = np.random.default_rng(1).normal(10, 3, (60, 60))
    assert np.nanmin(hand.hand(z, 30)["hand"]) >= 0


# --- shadow mode -------------------------------------------------------------

def baris(nama, cm, mm, jam="22:40"):
    klik = f"ShowPopup('{nama}','{mm}','9500','8500','7500','-6.2,106.8,{nama},{mm},Status : Normal,122','')"
    sel = "".join(f"<td>{x}</td>" for x in ("1", nama, "Ciliwung", cm, "", "24/12/2026", jam, ""))
    return f'<tr id="grid_DXDataRow0" onclick="{klik}">{sel}</tr>'


def test_halaman_posko_banjir_dibaca_dalam_mm_dan_utc():
    now = datetime(2026, 12, 24, 15, 45, tzinfo=timezone.utc)
    r = ambil.parse("<table>" + baris("Manggarai", "562", "5620") + "</table>", now)
    assert (r[0]["ext_id"], r[0]["level_mm"], r[0]["siaga3_mm"]) == ("122", 5620, 7500)
    assert r[0]["ts_utc"] == "2026-12-24T15:40:00+00:00"


def test_baris_dengan_satuan_janggal_dilewati_dan_halaman_kosong_gagal():
    now = datetime(2026, 12, 24, 15, 45, tzinfo=timezone.utc)
    assert ambil.parse(baris("Manggarai", "562", "562"), now) == []
    with pytest.raises(ValueError):
        ambil.parse("<html></html>", now)


def test_log_berantai_mendeteksi_perubahan(tmp_path):
    log = tmp_path / "log.jsonl"
    shadow.append(log, [{"issued_at": "2026-12-24T22:00:00", "h": 1, "pred_cm": 560.0}])
    shadow.append(log, [{"issued_at": "2026-12-24T22:30:00", "h": 1, "pred_cm": 565.0}])
    assert shadow.chain_ok(log)
    lines = log.read_text().splitlines()
    first = json.loads(lines[0])
    first["pred_cm"] = 999.0
    log.write_text("\n".join([json.dumps(first, sort_keys=True), *lines[1:]]) + "\n")
    assert not shadow.chain_ok(log)


def test_verifikasi_hanya_untuk_yang_sudah_jatuh_tempo(tmp_path):
    log = tmp_path / "log.jsonl"
    at = "2026-12-24T22:00:00"
    shadow.append(log, [{"issued_at": at, "h": h, "pred_cm": 560.0, "now_cm": 558.0} for h in (1, 6)])
    obs = deret([558, 560, 562, 564], mulai=pd.Timestamp(at))
    d = shadow.verify(log, {"manggarai": obs}).set_index("h")
    assert d.loc[1, "obs_cm"] == pytest.approx(562) and np.isnan(d.loc[6, "obs_cm"])
