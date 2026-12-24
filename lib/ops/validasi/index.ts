// Hasil validasi (EL4060): uji beberapa musim, backtest Januari 2020, peta HAND, shadow mode.
// data.json dibuat oleh `python -m validasi.ekspor` (ml-service/validasi);
// jangan disunting tangan. Waktu di dalamnya WIB tanpa zona.

import { parseJakartaLocal } from '@/lib/time';
import raw from './data.json';

export interface HorizonScore {
  h: number;
  n: number;
  coverage80: number;
  width_cm: number;
  brier: number;
  brier_persistence: number;
  bss: number;
  mae_cm: number;
  mae_persistence_cm: number;
  mae_tren_cm: number;
  mae_gbm_cm: number;
  skill: number;
}

export interface FloodEvent {
  /** Pembacaan pertama di atas 750 cm. */
  onset: string;
  /** Perkiraan waktu air melewati 750 cm, interpolasi antara dua pembacaan. */
  cross_est: string;
  peak_cm: number;
  lead_min: number | null;
}

export interface AlertScore {
  p_min: number;
  events: number;
  warned: number;
  lead_min: (number | null)[];
  false_episodes: number;
  pod: number;
  far: number;
}

/** Pembanding tanpa model: peringatan begitu muka air mencapai `level_cm`. */
export interface LevelRule extends RuleScore {
  level_cm: number;
}

export interface RuleScore {
  events: number;
  warned: number;
  lead_min: (number | null)[];
  false_episodes: number;
}

/** Ketepatan khusus saat muka air yang terjadi di atas 750 cm. */
export interface HighWaterScore {
  h: number;
  n: number;
  mae_cm: number;
  mae_persistence_cm: number;
  coverage80: number;
}

export interface ReliabilityBin {
  from: number;
  to: number;
  n: number;
  mean_p: number;
  observed: number;
}

export interface ShadowHorizon {
  h: number;
  n: number;
  mae_cm: number | null;
  mae_persistence_cm: number | null;
  bias_cm: number | null;
  coverage80: number | null;
}

export interface ShadowRun {
  start: string;
  end: string;
  issued: number;
  forecasts: number;
  verified: number;
  model_version: string;
  chain_ok: boolean;
  max_p: number;
  max_obs_cm: number;
  per_horizon: ShadowHorizon[];
  obs: [string, number][];
  h3: [string, number, number, number][];
}

export interface HandClass {
  id: string;
  label: string;
  color: string;
  /** Bagian luas DKI Jakarta daratan, 0..1. */
  area_share: number | null;
  /** Bagian wilayah kelas ini yang tercatat tergenang, 0..1. */
  flooded_share: number | null;
}

export interface HandResult {
  image: string;
  /** [[selatan, barat], [utara, timur]] */
  bounds: [[number, number], [number, number]];
  classes: HandClass[];
  notes: string[];
  validation: { label: string; value: string; detail: string }[];
}

/** Hitungan alarm: `useful` = peringatan yang menyala tanpa putus minimal 60 menit sebelum Siaga 3. */
export interface AlarmCount {
  events: number;
  warned: number;
  useful: number;
  median_lead_min: number | null;
  false: number;
}

export interface CurvePoint {
  /** Batas yang dipakai: peluang, tinggi muka air (cm), atau jam tren. */
  at: number;
  useful: number;
  false: number;
}

/** Uji akhir beberapa musim: model dilatih sampai Juni 2023, diuji pada data sesudahnya. */
export interface SeasonTest {
  kind: string;
  alert_p: number;
  rule_cm: number;
  train_from: string;
  from: string;
  to: string;
  model: AlarmCount;
  rule: AlarmCount;
  seasons: { year: number; events: number; useful: number; false: number; rule_useful: number; rule_false: number }[];
  horizons: {
    h: number;
    n: number;
    mae_cm: number;
    mae_persistence_cm: number;
    coverage80: number;
    n_high: number;
    mae_high_cm: number;
    mae_persistence_high_cm: number;
    coverage80_high: number;
  }[];
  curve: { model: CurvePoint[]; rule: CurvePoint[]; trend: CurvePoint[] };
  /** Musim 2017/18-2022/23, tempat model dan batasnya dipilih. */
  selection: { model: AlarmCount; rule: AlarmCount };
  first_model: AlarmCount & {
    alert_p: number;
    /** Model pertama pada batas yang alarm palsunya kira-kira sama jarangnya dengan model akhir di 20%. */
    strict: AlarmCount & { at: number };
    horizons: { h: number; mae_cm: number; mae_high_cm: number }[];
  };
}

/** Prakiraan untuk jam replay, dari model yang hanya dilatih pada data sebelum banjirnya. */
export interface ReplayRun {
  alert_p: number;
  trained_until: string;
  /** [dibuat, muka air, [[jam, prakiraan, bawah, atas, peluang Siaga 3], ...]] */
  rows: [string, number, [number, number, number, number, number][]][];
}

export interface ValidationData {
  musim: SeasonTest;
  replay: ReplayRun;
  shadow_musim: ShadowRun | null;
  tma: {
    alert_p: number;
    horizons: HorizonScore[];
    events: FloodEvent[];
    alerts: AlertScore[];
    level_rule: LevelRule;
    /** Pembanding: tren satu jam terakhir diteruskan sampai mencapai 750 cm. */
    trend_rule: RuleScore;
    high_water: HighWaterScore[];
    reliability: ReliabilityBin[];
    series_h3: [string, number, number, number, number][];
  };
  shadow: ShadowRun | null;
  hand: HandResult | null;
}

export const SIAGA3_CM = 750;

export const validation = raw as unknown as ValidationData;

export interface SeriesPoint {
  t: number;
  obs: number | null;
  pred: number | null;
  band: [number, number] | null;
}

const ms = (wib: string) => parseJakartaLocal(wib).getTime();

/** Deret grafik; celah data lebih dari dua jam diberi titik kosong supaya
 *  garis tidak menyambung melewati waktu tanpa pengamatan. */
export function withGaps(points: SeriesPoint[], maxGapMs = 2 * 3_600_000): SeriesPoint[] {
  const out: SeriesPoint[] = [];
  for (const p of points) {
    const prev = out[out.length - 1];
    if (prev && p.t - prev.t > maxGapMs) out.push({ t: prev.t + 1, obs: null, pred: null, band: null });
    out.push(p);
  }
  return out;
}

export function backtestSeries(data: ValidationData = validation): SeriesPoint[] {
  return withGaps(data.tma.series_h3.map(([t, obs, pred, lo, hi]) => ({ t: ms(t), obs, pred, band: [lo, hi] })));
}

export interface ReplayForecast {
  issued: number;
  now_cm: number;
  steps: { h: number; pred: number; lo: number; hi: number; p: number }[];
  /** Peluang Siaga 3 tertinggi dalam 6 jam. */
  p_max: number;
  state: 'above' | 'alert' | 'quiet';
}

/** Prakiraan terakhir yang sudah terbit pada jam replay `atMs`; null bila
 *  belum ada atau sudah lebih dari satu jam. */
export function replayForecastAt(atMs: number, data: ValidationData = validation): ReplayForecast | null {
  let row: ReplayRun['rows'][number] | null = null;
  for (const r of data.replay.rows) {
    if (ms(r[0]) > atMs) break;
    row = r;
  }
  if (!row || atMs - ms(row[0]) > 3_600_000) return null;
  const steps = row[2].map(([h, pred, lo, hi, p]) => ({ h, pred, lo, hi, p }));
  const p_max = Math.max(...steps.map((x) => x.p));
  const state = row[1] >= SIAGA3_CM ? 'above' : p_max >= data.replay.alert_p ? 'alert' : 'quiet';
  return { issued: ms(row[0]), now_cm: row[1], steps, p_max, state };
}

/** Alarm palsu per tahun, dari jumlah selama masa uji akhir. */
export function perYear(count: number, m: SeasonTest = validation.musim): number {
  return count / ((ms(`${m.to}T00:00`) - ms(`${m.from}T00:00`)) / (365.25 * 86_400_000));
}

export const seasonLabel = (year: number) => `${year}/${String(year + 1).slice(2)}`;

export function shadowSeries(run: ShadowRun): SeriesPoint[] {
  const by = new Map<number, SeriesPoint>();
  for (const [t, v] of run.obs) by.set(ms(t), { t: ms(t), obs: v, pred: null, band: null });
  for (const [t, p, lo, hi] of run.h3) {
    const k = ms(t);
    by.set(k, { t: k, obs: by.get(k)?.obs ?? null, pred: p, band: [lo, hi] });
  }
  return [...by.values()].sort((a, b) => a.t - b.t);
}

export function alertAt(p: number, data: ValidationData = validation): AlertScore {
  const a = data.tma.alerts.find((x) => x.p_min === p);
  if (!a) throw new Error(`ambang ${p} tidak ada di data validasi`);
  return a;
}

export const leadRange = (leads: (number | null)[]): string => {
  const x = leads.filter((v): v is number => v !== null);
  return x.length ? `${Math.min(...x)}–${Math.max(...x)}` : '–';
};

export function formatLead(min: number | null): string {
  if (min === null) return 'terlewat';
  if (min < 60) return `${min} menit`;
  const h = Math.floor(min / 60);
  const m = min % 60;
  return m ? `${h} jam ${m} menit` : `${h} jam`;
}

export const pct = (x: number | null, digits = 0) =>
  x === null ? '–' : `${(x * 100).toFixed(digits).replace('.', ',')}%`;
export const num = (x: number | null, digits = 1) => (x === null ? '–' : x.toFixed(digits).replace('.', ','));
