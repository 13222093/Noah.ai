"""Tes pengambil arsip dan uji antar musim. Tanpa jaringan."""

import numpy as np
import pandas as pd

from validasi import arsip, musim, tma


def _t(*jam):
    return pd.DatetimeIndex([pd.Timestamp("2026-12-17") + pd.Timedelta(hours=h) for h in jam])


def test_parse_reads_dots_drops_duplicates_and_ignores_footer():
    s = arsip.parse("2020-01-01 00.00.00,636;2020-01-01 00.10.00,639;2020-01-01 00.10.00,639;|9500;8500;7500|\n<html>")
    assert list(s) == [636.0, 639.0]
    assert s.index[1] == pd.Timestamp("2020-01-01 00:10")
    assert arsip.parse("|9500;8500;7500|<html>").empty


def test_clean_removes_single_spike_but_keeps_real_rise():
    i = pd.date_range("2026-12-17", periods=6, freq="10min")
    assert list(arsip.clean(pd.Series([600, 602, 900, 603, 604, 605.0], i), 300, 1200)) == [600, 602, 603, 604, 605]
    naik = pd.Series([600, 690, 780, 860, 900, 905.0], i)
    assert list(arsip.clean(naik, 300, 1200)) == list(naik)
    assert 5000.0 not in list(arsip.clean(pd.Series([600, 5000, 601, 602, 603, 604.0], i), 300, 1200))


def test_season_starts_in_july():
    t = pd.DatetimeIndex(["2020-06-30 23:30", "2020-07-01", "2021-01-15"])
    assert list(musim.season(t)) == [2019, 2020, 2020]


def test_judge_counts_unbroken_lead_and_false_alarm():
    t = pd.date_range("2026-12-17", periods=48, freq="30min")
    on = pd.Series(False, t)
    ev = [(t[12], t[16])]
    on.iloc[[4, 9, 10, 11]] = True  # berkedip sekali, lalu menyala terus 1,5 jam
    on.iloc[[40, 41]] = True  # tidak diikuti Siaga 3
    r = musim.judge(on, ev)
    assert r["lead"] == [90] and r["lead_first"] == [240]
    assert r["warned"] == 1 and r["useful"] == 1 and r["false"] == 1
    on.iloc[11] = False  # padam tepat sebelum kejadian: tidak dihitung
    assert musim.judge(on, ev)["lead"] == [None]


def test_alarm_after_event_is_not_false():
    t = pd.date_range("2026-12-17", periods=48, freq="30min")
    on = pd.Series(False, t)
    on.iloc[20] = True  # dua jam setelah kejadian selesai
    assert musim.judge(on, [(t[12], t[16])])["false"] == 0


def test_false_alarm_window_from_end_or_start():
    t = pd.date_range("2026-12-17", periods=96, freq="30min")
    on = pd.Series(False, t)
    ev = [(t[60], t[64])]
    on.iloc[40:50] = True  # mulai 10 jam sebelum kejadian, berakhir 5,5 jam sebelumnya
    assert musim.false_alarms(on, ev) == []
    assert musim.false_alarms(on, ev, from_start=True) == [(t[40], t[49])]
    on.iloc[70] = True  # tiga jam sesudah kejadian
    assert musim.false_alarms(on, ev) == []
    assert musim.false_alarms(on, ev, rest_h=0) == [(t[70], t[70])]


def test_week_bootstrap_is_zero_for_identical_alarms():
    t = pd.date_range("2026-01-05", periods=48 * 28, freq="30min")
    on = pd.Series(False, t)
    ev = [(t[300], t[304])]
    on.iloc[290:300] = True
    r = musim.judge(on, ev)
    assert musim.week_bootstrap(r, r, ev, (t[0], t[-1]), n=50) == {
        "useful": 0, "useful_ci": [0, 0], "false": 0, "false_ci": [0, 0]}


def test_pick_respects_false_alarm_limit():
    cv = {"tinggi": [{"cm": 700.0, "false": 5}],
          "peluang": [{"p": .1, "useful": 9, "false": 8}, {"p": .2, "useful": 7, "false": 5},
                      {"p": .3, "useful": 7, "false": 3}, {"p": .4, "useful": 4, "false": 1}]}
    assert musim.pick(cv) == .3


def test_rolling_never_trains_on_later_seasons(monkeypatch):
    t = pd.date_range("2018-07-01", "2021-06-30", freq="6h")
    x = pd.DataFrame({"manggarai_now": 600.0, "manggarai_d1h": 0.0, "depok_d1h": 0.0}, index=t)
    seen = []

    def spy(x_, y_, train, test, kind, blocks):
        seen.append((blocks[train].max(), set(blocks[test])))
        return pd.DataFrame({"issued": x_.index[test]})

    monkeypatch.setattr(musim, "forecast", spy)
    musim.rolling(x, {h: np.zeros(len(t)) for h in tma.HORIZONS_H}, "ridge", [2019, 2020])
    assert seen == [(2018, {2019}), (2019, {2020})]


def test_old_gauge_is_ignored_once_the_new_one_reports(tmp_path):
    def tulis(ext, mulai, nilai):
        s = pd.Series(nilai, pd.date_range(mulai, periods=len(nilai), freq="10min"), name="cm").rename_axis("wib")
        s.to_csv(tmp_path / f"{ext}_2023-11.csv")

    for baru, lama in arsip.STATION_IDS.values():
        tulis(lama, "2023-11-01 00:00", [310.0] * 12)
        tulis(baru, "2023-11-01 01:00", [320.0, 321.0])
    s = arsip.load(tmp_path)["manggarai"]
    assert list(s) == [310.0] * 6 + [320.0, 321.0]
    assert s.index.is_monotonic_increasing and s.index.is_unique


def test_by_season_splits_warnings_and_false_alarms():
    t = pd.Timestamp
    ev = [(t("2023-12-01"), t("2023-12-01 02:00")), (t("2024-08-01"), t("2024-08-01 02:00"))]
    r = musim.by_season(ev, {"lead": [90, None], "false_start": ["2024-01-05T00:00:00"]})
    assert r["2023"] == {"events": 1, "warned": 1, "useful": 1, "false": 1}
    assert r["2024"] == {"events": 1, "warned": 0, "useful": 0, "false": 0}


def test_saved_readings_are_never_replaced(tmp_path):
    from validasi import langsung

    t = pd.date_range("2026-12-25 00:00", periods=3, freq="10min")
    old = {"manggarai": pd.Series([560.0, 561.0], t[:2])}
    new = {"manggarai": pd.Series([999.0, 562.0], t[1:])}
    got = langsung.merge(old, new)
    assert list(got["manggarai"]) == [560.0, 561.0, 562.0]
    langsung.save(got, tmp_path / "tma.csv")
    pd.testing.assert_series_equal(langsung.load(tmp_path / "tma.csv")["manggarai"], got["manggarai"],
                                   check_names=False, check_freq=False)
