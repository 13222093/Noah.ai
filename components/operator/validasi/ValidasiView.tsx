'use client';

// Halaman Validasi: seberapa bisa dipercaya prakiraan Noah AI. Semua angka
// berasal dari lib/ops/validasi/data.json (skrip di ml-service/validasi).

import dynamic from 'next/dynamic';
import { Archive, BadgeCheck, EyeOff, FlaskConical, Map as MapIcon, Radio, ShieldCheck, type LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';
import { formatWibDateTime, parseJakartaLocal } from '@/lib/time';
import {
  alertAt,
  backtestSeries,
  formatLead,
  leadRange,
  num,
  pct,
  perYear,
  seasonLabel,
  shadowSeries,
  validation,
  type ShadowRun,
} from '@/lib/ops/validasi';
import { ChartKey, LevelForecastChart } from './LevelForecastChart';
import { TradeoffChart, TradeoffKey } from './TradeoffChart';

const HandMap = dynamic(() => import('./HandMap'), {
  ssr: false,
  loading: () => <div className="h-full w-full bg-op-surface-2" />,
});

const SIAGA3 = { value: 750, label: 'Siaga 3 · 750 cm', color: 'rgb(var(--op-siaga-3))' };
const SIAGA1 = { value: 950, label: 'Siaga 1 · 950 cm', color: 'rgb(var(--op-siaga-1))' };

const wib = (s: string) => formatWibDateTime(parseJakartaLocal(s));

function Panel({
  icon: Icon,
  title,
  chip,
  children,
  className,
  bodyClassName,
}: {
  icon: LucideIcon;
  title: string;
  chip: string;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
}) {
  return (
    <section className={cn('flex min-w-0 flex-col rounded-lg border border-white/5 bg-op-surface-1', className)}>
      <header className="flex items-center gap-2 border-b border-white/5 px-3 py-2">
        <Icon className="h-3.5 w-3.5 shrink-0 text-op-accent" aria-hidden />
        <h2 className="min-w-0 flex-1 truncate text-xs font-bold">{title}</h2>
        <span className="shrink-0 rounded bg-white/10 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider text-op-fg-2">
          {chip}
        </span>
      </header>
      <div className={cn('min-w-0 p-3', bodyClassName)}>{children}</div>
    </section>
  );
}

function Stat({ value, label, hint }: { value: string; label: string; hint: string }) {
  return (
    <div className="rounded-lg border border-white/5 bg-op-surface-2 px-3 py-2.5">
      <p className="font-mono text-xl font-bold tabular-nums leading-none">{value}</p>
      <p className="mt-1.5 text-[11px] font-medium text-op-fg">{label}</p>
      <p className="mt-0.5 text-[10px] leading-snug text-op-fg-3">{hint}</p>
    </div>
  );
}

const TH = 'px-2 py-1.5 text-left text-[10px] font-medium text-op-fg-3';
const TD = 'px-2 py-1.5 text-[11px] tabular-nums';

function TestHorizonTable() {
  return (
    <table className="w-full">
      <thead>
        <tr>
          <th className={TH} />
          <th className={cn(TH, 'pb-0 text-center')} colSpan={2}>
            Semua waktu
          </th>
          <th className={cn(TH, 'pb-0 text-center')} colSpan={2}>
            Saat air di atas 750 cm
          </th>
        </tr>
        <tr className="border-b border-white/5">
          <th className={TH}>Jarak prakiraan</th>
          <th className={cn(TH, 'text-right')}>Noah</th>
          <th className={cn(TH, 'text-right')}>Tanpa model</th>
          <th className={cn(TH, 'text-right')}>Noah</th>
          <th className={cn(TH, 'text-right')}>Tanpa model</th>
        </tr>
      </thead>
      <tbody>
        {validation.musim.horizons.map((h) => (
          <tr key={h.h} className="border-b border-white/5 last:border-0">
            <td className={TD}>{h.h} jam</td>
            <td className={cn(TD, 'text-right font-semibold')}>{num(h.mae_cm)}</td>
            <td className={cn(TD, 'text-right text-op-fg-2')}>{num(h.mae_persistence_cm)}</td>
            <td className={cn(TD, 'text-right font-semibold')}>{num(h.mae_high_cm)}</td>
            <td className={cn(TD, 'text-right text-op-fg-2')}>{num(h.mae_persistence_high_cm)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function SeasonTable() {
  const { seasons } = validation.musim;
  return (
    <table className="w-full">
      <thead>
        <tr>
          <th className={TH} colSpan={2} />
          <th className={cn(TH, 'pb-0 text-center')} colSpan={2}>
            Diperingatkan ≥ 1 jam
          </th>
          <th className={cn(TH, 'pb-0 text-center')} colSpan={2}>
            Alarm palsu
          </th>
        </tr>
        <tr className="border-b border-white/5">
          <th className={TH}>Musim</th>
          <th className={cn(TH, 'text-right')}>Siaga 3</th>
          <th className={cn(TH, 'text-right')}>Noah</th>
          <th className={cn(TH, 'text-right')}>700 cm</th>
          <th className={cn(TH, 'text-right')}>Noah</th>
          <th className={cn(TH, 'text-right')}>700 cm</th>
        </tr>
      </thead>
      <tbody>
        {seasons.map((x, i) => (
          <tr key={x.year} className="border-b border-white/5 last:border-0">
            <td className={TD}>
              {seasonLabel(x.year)}
              {i === seasons.length - 1 && <span className="text-op-fg-3"> (berjalan)</span>}
            </td>
            <td className={cn(TD, 'text-right text-op-fg-2')}>{x.events}</td>
            <td className={cn(TD, 'text-right font-semibold')}>{x.useful}</td>
            <td className={cn(TD, 'text-right text-op-fg-2')}>{x.rule_useful}</td>
            <td className={cn(TD, 'text-right font-semibold')}>{x.false}</td>
            <td className={cn(TD, 'text-right text-op-fg-2')}>{x.rule_false}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function EventTable() {
  return (
    <table className="w-full">
      <thead>
        <tr className="border-b border-white/5">
          <th className={TH}>Terbaca Siaga 3</th>
          <th className={cn(TH, 'text-right')}>Perkiraan lewat 750 cm</th>
          <th className={cn(TH, 'text-right')}>Puncak</th>
          <th className={cn(TH, 'text-right')}>Peringatan lebih awal</th>
        </tr>
      </thead>
      <tbody>
        {validation.tma.events.map((e) => (
          <tr key={e.onset} className="border-b border-white/5 last:border-0">
            <td className={TD}>{wib(e.onset)}</td>
            <td className={cn(TD, 'text-right text-op-fg-2')}>{e.cross_est.slice(11).replace(':', '.')}</td>
            <td className={cn(TD, 'text-right whitespace-nowrap')}>{num(e.peak_cm, 0)} cm</td>
            <td className={cn(TD, 'text-right font-semibold')}>{formatLead(e.lead_min)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function HorizonTable() {
  return (
    <table className="w-full">
      <thead>
        <tr className="border-b border-white/5">
          <th className={TH}>Jarak prakiraan</th>
          <th className={cn(TH, 'text-right')}>Noah</th>
          <th className={cn(TH, 'text-right')}>Tanpa model</th>
          <th className={cn(TH, 'text-right')}>Masuk rentang 80%</th>
        </tr>
      </thead>
      <tbody>
        {validation.tma.horizons.map((h) => (
          <tr key={h.h} className="border-b border-white/5 last:border-0">
            <td className={TD}>{h.h} jam</td>
            <td className={cn(TD, 'text-right font-semibold')}>{num(h.mae_cm)} cm</td>
            <td className={cn(TD, 'text-right text-op-fg-2')}>{num(h.mae_persistence_cm)} cm</td>
            <td className={cn(TD, 'text-right text-op-fg-2')}>{pct(h.coverage80)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ShadowTable({ run }: { run: ShadowRun }) {
  if (run.per_horizon.length === 0) return null;
  return (
    <table className="mt-2 w-full">
      <thead>
        <tr className="border-b border-white/5">
          <th className={TH}>Jarak</th>
          <th className={cn(TH, 'text-right')}>Dicocokkan</th>
          <th className={cn(TH, 'text-right')}>Noah</th>
          <th className={cn(TH, 'text-right')}>Tanpa model</th>
          <th className={cn(TH, 'text-right')}>Bias</th>
        </tr>
      </thead>
      <tbody>
        {run.per_horizon.map((r) => (
          <tr key={r.h} className="border-b border-white/5 last:border-0">
            <td className={TD}>{r.h} jam</td>
            <td className={cn(TD, 'text-right text-op-fg-2')}>{r.n}</td>
            <td className={cn(TD, 'text-right font-semibold')}>{num(r.mae_cm)} cm</td>
            <td className={cn(TD, 'text-right text-op-fg-2')}>{num(r.mae_persistence_cm)} cm</td>
            <td className={cn(TD, 'text-right text-op-fg-2')}>
              {r.bias_cm !== null && r.bias_cm > 0 ? '+' : ''}
              {num(r.bias_cm)} cm
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ShadowRunView({ run, title }: { run: ShadowRun; title: string }) {
  const values = [...run.obs.map((o) => o[1]), ...run.h3.flatMap((r) => [r[2], r[3]])];
  const lo = Math.floor((Math.min(...values) - 10) / 20) * 20;
  const hi = Math.ceil((Math.max(...values) + 10) / 20) * 20;
  return (
    <div className="min-w-0">
      <h3 className="text-[11px] font-semibold">{title}</h3>
      <p className="mb-2 mt-0.5 text-[10px] text-op-fg-3">
        Mulai {wib(run.start)}. {run.forecasts} prakiraan tercatat, {run.verified} sudah bisa dicocokkan. Peluang Siaga 3
        tertinggi {pct(run.max_p, 1)}.
      </p>
      <LevelForecastChart data={shadowSeries(run)} thresholds={[]} height={170} mode="hours" domain={[lo, hi]} />
      <ShadowTable run={run} />
      <p className="mt-2 flex items-center gap-1.5 text-[10px] text-op-fg-3">
        <ShieldCheck className="h-3 w-3 shrink-0" aria-hidden />
        <span className="min-w-0 truncate">
          Log {run.chain_ok ? 'utuh, tidak ada baris yang diubah' : 'TIDAK utuh'} · {run.model_version}
        </span>
      </p>
    </div>
  );
}

export function ValidasiView() {
  const { musim, tma, shadow, shadow_musim, hand } = validation;
  const alert = alertAt(tma.alert_p);
  const h3 = musim.horizons.find((h) => h.h === 3)!;
  const first3 = musim.first_model.horizons.find((h) => h.h === 3)!;
  const quiet = musim.curve.model.find((c) => c.at === 0.2)!;
  const quietRule = musim.curve.rule.find((c) => c.at === 730)!;
  const quietTrend = musim.curve.trend.find((c) => c.at === 1)!;
  const rule = tma.level_rule;
  const year = (n: number) => num(perYear(n), 0);

  return (
    <div className="min-h-full bg-op-page px-3 pb-4 pt-3 text-op-fg sm:px-4">
      <div className="mx-auto max-w-[1500px]">
        <div className="mb-3">
          <div className="flex items-center gap-2">
            <BadgeCheck className="h-3.5 w-3.5 text-op-accent" aria-hidden />
            <h1 className="text-sm font-bold">Validasi</h1>
          </div>
          <p className="mt-0.5 max-w-3xl text-[11px] leading-relaxed text-op-fg-2">
            Seberapa bisa dipercaya prakiraan tinggi muka air Manggarai. Model belajar dari data Januari 2015 sampai Juni
            2023, lalu diuji satu kali pada data Juli 2023 sampai Desember 2026 yang belum pernah dilihatnya.
          </p>
        </div>

        <div className="mb-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat
            value={`${musim.model.useful}/${musim.model.events}`}
            label="Siaga 3 yang diperingatkan minimal 1 jam sebelumnya"
            hint={`Alarm "air sudah ${num(musim.rule_cm, 0)} cm": ${musim.rule.useful}/${musim.rule.events}`}
          />
          <Stat
            value={formatLead(musim.model.median_lead_min)}
            label="Nilai tengah peringatan lebih awal"
            hint={`Alarm "air sudah ${num(musim.rule_cm, 0)} cm": ${formatLead(musim.rule.median_lead_min)}`}
          />
          <Stat
            value={`${year(musim.model.false)}/tahun`}
            label="Alarm palsu, air tidak sampai Siaga 3"
            hint={`Alarm "air sudah ${num(musim.rule_cm, 0)} cm": ${year(musim.rule.false)}/tahun`}
          />
          <Stat
            value={`${num(h3.mae_cm)} cm`}
            label="Rata-rata meleset, 3 jam ke depan"
            hint={`Tanpa model, air dianggap tetap: ${num(h3.mae_persistence_cm)} cm`}
          />
        </div>

        <div className="grid grid-cols-1 gap-3 xl:grid-cols-12">
          <div className="flex min-w-0 flex-col gap-3 xl:col-span-8">
            <Panel icon={FlaskConical} title="Uji akhir Manggarai, Juli 2023–Desember 2026" chip="Data baru bagi model">
              <div className="grid gap-4 md:grid-cols-2">
                <div className="min-w-0">
                  <h3 className="mb-1 text-[11px] font-semibold">Berapa cm prakiraannya meleset</h3>
                  <TestHorizonTable />
                  <h3 className="mb-1 mt-3 text-[11px] font-semibold">Hasil per musim hujan</h3>
                  <SeasonTable />
                </div>
                <div className="min-w-0">
                  <h3 className="mb-1 text-[11px] font-semibold">
                    Kejadian yang diperingatkan minimal 1 jam sebelumnya, dari {musim.model.events}
                  </h3>
                  <TradeoffKey test={musim} />
                  <div className="mt-2">
                    <TradeoffChart test={musim} height={250} />
                  </div>
                </div>
              </div>
              <div className="mt-3 grid gap-x-4 gap-y-2 border-t border-white/5 pt-3 text-[11px] leading-relaxed text-op-fg-2 md:grid-cols-2">
                <p>
                  <span className="font-semibold text-op-fg">Pada batas yang ditetapkan sebelum uji</span> (peluang{' '}
                  {pct(musim.alert_p)}), Noah hampir sama dengan alarm {num(musim.rule_cm, 0)} cm: {musim.model.useful}{' '}
                  berbanding {musim.rule.useful} kejadian, dengan {musim.model.false} berbanding {musim.rule.false} alarm
                  palsu.
                </p>
                <p>
                  <span className="font-semibold text-op-fg">Kalau alarm palsu ingin ditekan</span> ke sekitar{' '}
                  {year(quiet.false)} per tahun, Noah masih memperingatkan {quiet.useful} kejadian. Alarm tinggi air{' '}
                  {quietRule.at} cm memperingatkan {quietRule.useful}, dan tren yang diteruskan 1 jam {quietTrend.useful}.
                  Batas ini baru dibandingkan setelah uji, dan model pertama sama baiknya ({musim.first_model.strict.useful}{' '}
                  kejadian).
                </p>
              </div>
              <p className="mt-2 text-[10px] leading-relaxed text-op-fg-3">
                Alarm palsu adalah peringatan yang tidak diikuti Siaga 3 sampai 6 jam setelah peringatannya padam. Sumber:
                riwayat tinggi muka air Posko Banjir DSDA DKI Jakarta. Model dan batas 5% dipilih dari{' '}
                {musim.selection.model.events} kejadian pada musim 2017/18 sampai 2022/23. Siaga 3 adalah
                tinggi air di pintu air, jadi belum tentu ada jalan atau rumah yang terendam.
              </p>
            </Panel>

            <Panel icon={Archive} title="Percobaan pertama, Januari 2020" chip="Satu bulan data">
              <p className="mb-2 text-[11px] leading-relaxed text-op-fg-2">
                Model pertama hanya punya data satu bulan. Bulan itu dibagi lima, dan tiap bagian diprakirakan oleh model yang
                tidak belajar dari bagian tersebut.
              </p>
              <ChartKey />
              <div className="mt-2">
                <LevelForecastChart
                  data={backtestSeries()}
                  thresholds={[SIAGA3, SIAGA1]}
                  height={260}
                  mode="days"
                  brush
                  domain={[450, 1000]}
                />
              </div>
              <div className="mt-3 grid gap-4 md:grid-cols-2">
                <EventTable />
                <HorizonTable />
              </div>
              <p className="mt-3 border-t border-white/5 pt-3 text-[11px] leading-relaxed text-op-fg-2">
                Peringatan muncul sebelum {alert.warned} dari {alert.events} kejadian, dengan {alert.false_episodes} alarm
                palsu. Alarm {num(rule.level_cm, 0)} cm juga menangkap {rule.warned} dari {rule.events} dengan{' '}
                {rule.false_episodes} alarm palsu, jadi sebulan data belum cukup untuk membedakan keduanya. Saat dicoba pada
                masa uji akhir, model ini meleset {num(first3.mae_cm)} cm untuk 3 jam ke depan, lebih buruk daripada
                menganggap air tetap ({num(h3.mae_persistence_cm)} cm).
              </p>
              <p className="mt-2 text-[10px] leading-relaxed text-op-fg-3">
                Sumber: arsip tinggi muka air DSDA DKI Jakarta, dibaca kira-kira setiap 30 menit, sehingga waktu lewat batas
                diperkirakan dengan interpolasi. Data kosong dari 3 Januari 05.30 sampai 6 Januari 14.40.
              </p>
            </Panel>
          </div>

          <div className="flex min-w-0 flex-col gap-3 xl:col-span-4">
            {hand && (
              <Panel icon={MapIcon} title="Peta kerentanan genangan (HAND)" chip="Peta statis" bodyClassName="p-0">
                <div className="h-[460px]">
                  <HandMap hand={hand} />
                </div>
                <div className="space-y-1.5 p-3">
                  {hand.validation.map((v) => (
                    <p key={v.label} className="text-[11px] leading-snug text-op-fg-2">
                      <span className="font-semibold tabular-nums text-op-fg">{v.value}</span> {v.label}.{' '}
                      <span className="text-op-fg-3">{v.detail}</span>
                    </p>
                  ))}
                  {hand.notes.map((n) => (
                    <p key={n} className="text-[10px] leading-relaxed text-op-fg-3">
                      {n}
                    </p>
                  ))}
                </div>
              </Panel>
            )}

            <Panel icon={EyeOff} title="Shadow mode" chip="Uji live">
              {shadow || shadow_musim ? (
                <>
                  <p className="mb-2 text-[11px] leading-relaxed text-op-fg-2">
                    Prakiraan dibuat dari data live Posko Banjir DSDA dan disimpan sebelum hasilnya diketahui. Tidak ada
                    peringatan yang dikirim ke publik atau operator.
                  </p>
                  <ChartKey />
                  <div className="mt-3 grid gap-x-6 gap-y-5 md:grid-cols-2 xl:grid-cols-1">
                    {shadow_musim && <ShadowRunView run={shadow_musim} title="Model uji akhir" />}
                    {shadow && <ShadowRunView run={shadow} title="Model pertama (belajar dari Januari 2020 saja)" />}
                  </div>
                </>
              ) : (
                <p className="flex items-center gap-2 text-[11px] text-op-fg-2">
                  <Radio className="h-3.5 w-3.5" aria-hidden /> Uji live belum dijalankan.
                </p>
              )}
            </Panel>
          </div>
        </div>
      </div>
    </div>
  );
}
