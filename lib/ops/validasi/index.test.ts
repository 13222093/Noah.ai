import { describe, expect, it } from 'vitest';
import { alertAt, backtestSeries, formatLead, leadRange, num, pct, perYear, replayForecastAt, seasonLabel, shadowSeries, validation, withGaps } from './index';

describe('data validasi', () => {
  it('setiap ambang memuat satu lead time per kejadian', () => {
    for (const a of validation.tma.alerts) {
      expect(a.lead_min).toHaveLength(a.events);
      expect(a.lead_min.filter((x) => x !== null)).toHaveLength(a.warned);
    }
    expect(alertAt(validation.tma.alert_p).events).toBe(validation.tma.events.length);
    expect(() => alertAt(0.99)).toThrow();
  });

  it('kejadian memang mencapai Siaga 3', () => {
    for (const e of validation.tma.events) {
      expect(e.peak_cm).toBeGreaterThanOrEqual(750);
      expect(e.cross_est <= e.onset).toBe(true);
    }
  });

  it('memuat pembanding sederhana dan ketepatan saat air tinggi', () => {
    const { level_rule, high_water, horizons } = validation.tma;
    expect(level_rule.lead_min).toHaveLength(level_rule.events);
    expect(high_water.map((x) => x.h)).toEqual(horizons.map((x) => x.h));
    for (const x of high_water) expect(x.n).toBeLessThan(horizons.find((y) => y.h === x.h)!.n);
  });

  it('shadow mode tidak mengklaim lebih banyak hasil daripada prakiraan', () => {
    for (const s of [validation.shadow, validation.shadow_musim]) {
      if (!s) continue;
      expect(s.verified).toBeLessThanOrEqual(s.forecasts);
      expect(s.chain_ok).toBe(true);
      expect(shadowSeries(s).every((p, i, a) => i === 0 || p.t > a[i - 1].t)).toBe(true);
    }
  });
});

describe('uji beberapa musim', () => {
  const { musim } = validation;

  it('jumlah per musim sama dengan totalnya', () => {
    const sum = (k: 'events' | 'useful' | 'false' | 'rule_useful' | 'rule_false') => musim.seasons.reduce((a, x) => a + x[k], 0);
    expect(sum('events')).toBe(musim.model.events);
    expect([sum('useful'), sum('false')]).toEqual([musim.model.useful, musim.model.false]);
    expect([sum('rule_useful'), sum('rule_false')]).toEqual([musim.rule.useful, musim.rule.false]);
  });

  it('batas yang dipilih sebelum uji memang titik yang dilaporkan', () => {
    expect(musim.curve.model.find((c) => c.at === musim.alert_p)?.useful).toBe(musim.model.useful);
    expect(musim.curve.rule.find((c) => c.at === musim.rule_cm)?.false).toBe(musim.rule.false);
    expect(musim.model.events).toBe(musim.rule.events);
  });

  it('alarm palsu dihitung per tahun', () => {
    expect(perYear(348)).toBeCloseTo(100, 0);
    expect(seasonLabel(2023)).toBe('2023/24');
  });
});

describe('deret grafik', () => {
  it('memutus garis di celah data', () => {
    const p = (t: number) => ({ t, obs: 1, pred: 1, band: [0, 2] as [number, number] });
    const out = withGaps([p(0), p(3_600_000), p(20 * 3_600_000)]);
    expect(out).toHaveLength(4);
    expect(out[2].obs).toBeNull();
  });

  it('berurutan menurut waktu', () => {
    const s = backtestSeries();
    expect(s.length).toBeGreaterThan(1000);
    expect(s.every((x, i) => i === 0 || x.t > s[i - 1].t)).toBe(true);
  });
});

describe('prakiraan pada jam replay', () => {
  const at = (hhmm: string, day = '2020-01-01') => replayForecastAt(Date.parse(`${day}T${hhmm}:00+07:00`));

  it('hanya memakai prakiraan yang sudah terbit', () => {
    const f = at('01:20')!;
    expect(f.issued).toBe(Date.parse('2020-01-01T01:00:00+07:00'));
    expect(f.steps.map((x) => x.h)).toEqual([1, 2, 3, 6]);
    for (const x of f.steps) expect(x.lo <= x.pred && x.pred <= x.hi).toBe(true);
  });

  it('peringatan menyala dari 00.30 tanpa putus sampai air melewati 750 cm', () => {
    expect([at('00:00'), at('00:30'), at('01:00'), at('01:30'), at('02:00'), at('02:30')].map((f) => f?.state)).toEqual([
      'quiet', 'alert', 'alert', 'alert', 'alert', 'above',
    ]);
  });

  it('modelnya hanya belajar dari data sebelum banjirnya', () => {
    expect(validation.replay.trained_until < '2020-01-01').toBe(true);
    expect(validation.replay.alert_p).toBe(validation.musim.alert_p);
  });

  it('kosong di luar rentang replay', () => {
    expect(at('12:00', '2019-12-20')).toBeNull();
    expect(at('20:00', '2020-01-02')).toBeNull();
  });
});

describe('format', () => {
  it('memakai satuan dan koma Indonesia', () => {
    expect(formatLead(40)).toBe('40 menit');
    expect(formatLead(60)).toBe('1 jam');
    expect(formatLead(100)).toBe('1 jam 40 menit');
    expect(formatLead(null)).toBe('terlewat');
    expect(leadRange([100, null, 10])).toBe('10–100');
    expect(leadRange([null])).toBe('–');
    expect(pct(0.0096, 1)).toBe('1,0%');
    expect(num(16.1)).toBe('16,1');
  });
});
