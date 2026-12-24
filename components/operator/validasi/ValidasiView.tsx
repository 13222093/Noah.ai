'use client';

// Halaman Validasi: seberapa bisa dipercaya prakiraan Noah AI. Semua angka
// berasal dari lib/ops/validasi/data.json (skrip di ml-service/validasi).

import dynamic from 'next/dynamic';
import { Archive, BadgeCheck, EyeOff, Map as MapIcon, Radio, ShieldCheck, type LucideIcon } from 'lucide-react';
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
  shadowSeries,
  validation,
  type ShadowRun,
} from '@/lib/ops/validasi';
import { ChartKey, LevelForecastChart } from './LevelForecastChart';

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

function ShadowPanel({ run }: { run: ShadowRun }) {
  const values = [...run.obs.map((o) => o[1]), ...run.h3.flatMap((r) => [r[2], r[3]])];
  const lo = Math.floor((Math.min(...values) - 10) / 20) * 20;
  const hi = Math.ceil((Math.max(...values) + 10) / 20) * 20;
  return (
    <>
      <p className="mb-2 text-[11px] leading-relaxed text-op-fg-2">
        Prakiraan dibuat dari data live Posko Banjir DSDA dan disimpan sebelum hasilnya diketahui. Tidak ada peringatan
        yang dikirim ke publik atau operator.
      </p>
      <ChartKey />
      <LevelForecastChart data={shadowSeries(run)} thresholds={[]} height={170} mode="hours" domain={[lo, hi]} />
      <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1.5 text-[11px] sm:grid-cols-4">
        {[
          ['Mulai', wib(run.start)],
          ['Prakiraan tercatat', `${run.forecasts}`],
          ['Sudah dicocokkan', `${run.verified}`],
          ['Peluang Siaga 3 tertinggi', pct(run.max_p, 1)],
        ].map(([k, v]) => (
          <div key={k}>
            <dt className="text-[10px] text-op-fg-3">{k}</dt>
            <dd className="font-semibold tabular-nums">{v}</dd>
          </div>
        ))}
      </dl>
      {run.per_horizon.length > 0 && (
        <table className="mt-2 w-full">
          <thead>
            <tr className="border-b border-white/5">
              <th className={TH}>Jarak</th>
              <th className={cn(TH, 'text-right')}>Jumlah</th>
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
      )}
      <p className="mt-2 flex items-center gap-1.5 text-[10px] text-op-fg-3">
        <ShieldCheck className="h-3 w-3 shrink-0" aria-hidden />
        <span className="min-w-0 truncate">
          Log {run.chain_ok ? 'utuh, tidak ada baris yang diubah' : 'TIDAK utuh'} · model {run.model_version}
        </span>
      </p>
    </>
  );
}

export function ValidasiView() {
  const { tma, shadow, hand } = validation;
  const alert = alertAt(tma.alert_p);
  const h3 = tma.horizons.find((h) => h.h === 3)!;
  const high = tma.high_water.find((h) => h.h === 3)!;
  const rule = tma.level_rule;

  return (
    <div className="min-h-full bg-op-page px-3 pb-4 pt-3 text-op-fg sm:px-4">
      <div className="mx-auto max-w-[1500px]">
        <div className="mb-3">
          <div className="flex items-center gap-2">
            <BadgeCheck className="h-3.5 w-3.5 text-op-accent" aria-hidden />
            <h1 className="text-sm font-bold">Validasi</h1>
          </div>
          <p className="mt-0.5 max-w-3xl text-[11px] leading-relaxed text-op-fg-2">
            Seberapa bisa dipercaya prakiraan tinggi muka air Manggarai. Model diuji pada banjir Januari 2020 yang tidak
            ikut dilatih, lalu dijalankan diam-diam di samping data live.
          </p>
        </div>

        <div className="mb-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat
            value={`${alert.warned}/${alert.events}`}
            label="Kejadian Siaga 3 yang didahului peringatan"
            hint={`Peringatan muncul bila peluangnya ≥ ${pct(tma.alert_p)}`}
          />
          <Stat
            value={`${leadRange(tma.events.map((e) => e.lead_min))} mnt`}
            label="Peringatan lebih awal"
            hint="Dari peringatan pertama sampai pembacaan pertama di atas 750 cm"
          />
          <Stat
            value={`${alert.false_episodes}`}
            label="Alarm palsu dalam sebulan"
            hint={`Dari ${alert.false_episodes + alert.warned} peringatan. Air tidak sampai Siaga 3`}
          />
          <Stat
            value={`${num(h3.mae_cm)} cm`}
            label="Rata-rata meleset, 3 jam ke depan"
            hint={`Tanpa model: ${num(h3.mae_persistence_cm)} cm`}
          />
        </div>

        <div className="grid grid-cols-1 gap-3 xl:grid-cols-12">
          <Panel icon={Archive} title="Backtest Manggarai, Januari 2020" chip="Arsip historis" className="xl:col-span-8">
            <ChartKey />
            <div className="mt-2">
              <LevelForecastChart
                data={backtestSeries()}
                thresholds={[SIAGA3, SIAGA1]}
                height={280}
                mode="days"
                brush
                domain={[450, 1000]}
              />
            </div>
            <div className="mt-3 grid gap-4 md:grid-cols-2">
              <EventTable />
              <HorizonTable />
            </div>
            <div className="mt-3 grid gap-x-4 gap-y-2 border-t border-white/5 pt-3 text-[11px] leading-relaxed text-op-fg-2 md:grid-cols-2">
              <p>
                <span className="font-semibold text-op-fg">Dibanding aturan sederhana.</span> Alarm yang menyala begitu
                muka air mencapai {num(rule.level_cm, 0)} cm menangkap {rule.warned} dari {rule.events} kejadian,{' '}
                {leadRange(rule.lead_min)} menit lebih awal, dengan {rule.false_episodes} alarm palsu. Sebagai alarm, model
                ini belum terbukti lebih baik.
              </p>
              <p>
                <span className="font-semibold text-op-fg">Saat air di atas 750 cm.</span> Prakiraan 3 jam meleset
                rata-rata {num(high.mae_cm)} cm (tanpa model {num(high.mae_persistence_cm)} cm), dan rentang 80% hanya
                memuat {pct(high.coverage80)} pengamatan. Banjir 1–2 Januari lebih tinggi daripada semua data latihnya.
              </p>
            </div>
            <p className="mt-2 text-[10px] leading-relaxed text-op-fg-3">
              Sumber: arsip tinggi muka air DSDA DKI Jakarta, dibaca kira-kira setiap 30 menit, sehingga waktu lewat batas
              diperkirakan dengan interpolasi. Data kosong dari 3 Januari 05.30 sampai 6 Januari 14.40. Empat kejadian
              terlalu sedikit untuk menyimpulkan keandalan operasional.
            </p>
          </Panel>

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
          </div>

          <Panel icon={EyeOff} title="Shadow mode" chip="Uji live" className="xl:col-span-12">
            {shadow ? (
              <ShadowPanel run={shadow} />
            ) : (
              <p className="flex items-center gap-2 text-[11px] text-op-fg-2">
                <Radio className="h-3.5 w-3.5" aria-hidden /> Uji live belum dijalankan.
              </p>
            )}
          </Panel>
        </div>
      </div>
    </div>
  );
}
