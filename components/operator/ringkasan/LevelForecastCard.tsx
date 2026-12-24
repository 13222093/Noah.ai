'use client';

// Prakiraan muka air Manggarai pada jam replay. Berbeda dari peluang per polder
// (simulasi), angka di sini hasil model yang diuji di /operator/validasi. Untuk
// replay, model hanya dilatih pada data sebelum Juli 2019, seperti yang tersedia
// pada malam banjir itu.

import Link from 'next/link';
import { ArrowRight, BadgeCheck } from 'lucide-react';
import { usePlaybackNow } from '@/lib/ops/playback';
import { SIAGA3_CM, num, pct, replayForecastAt, validation, type ReplayForecast } from '@/lib/ops/validasi';
import { formatWibTime } from '@/lib/time';
import { cn } from '@/lib/utils';

const LIMIT = pct(validation.replay.alert_p);
const HIGH_3H = validation.musim.horizons.find((x) => x.h === 3)!;

const STATE: Record<ReplayForecast['state'], { cls: string; text: (f: ReplayForecast) => string }> = {
  quiet: {
    cls: 'border-white/5 bg-op-surface-2 text-op-fg-2',
    text: (f) => `Belum ada peringatan: peluang tertinggi ${pct(f.p_max)}, batasnya ${LIMIT}.`,
  },
  alert: {
    cls: 'border-op-siaga-3/40 bg-op-siaga-3/10 text-op-fg',
    text: (f) => `Peringatan: peluang Siaga 3 mencapai ${pct(f.p_max)} dalam 6 jam.`,
  },
  above: {
    cls: 'border-op-siaga-3/40 bg-op-siaga-3/10 text-op-fg',
    text: () =>
      `Air sudah di atas ${SIAGA3_CM} cm. Saat banjir, prakiraan 3 jam meleset rata-rata ${num(HIGH_3H.mae_high_cm, 0)} cm, dan pada banjir besar bisa jauh terlalu rendah.`,
  },
};

export function LevelForecastCard({ className }: { className?: string }) {
  const now = usePlaybackNow();
  const f = now ? replayForecastAt(Date.parse(now)) : null;

  return (
    <section className={cn('flex flex-col', className)} aria-label="Prakiraan muka air Manggarai">
      <div className="flex items-start justify-between gap-2 px-3 pb-2 pt-3">
        <div className="min-w-0">
          <h2 className="text-[11px] font-semibold uppercase tracking-wider text-op-fg">Prakiraan muka air Manggarai</h2>
          <p className="mt-0.5 text-[10px] text-op-fg-3">
            {f ? `Dibuat ${formatWibTime(f.issued)}, muka air ${f.now_cm} cm.` : 'Belum ada prakiraan pada jam ini.'}
          </p>
        </div>
        <span
          title="Model hanya belajar dari data sebelum Juli 2019, jadi belum pernah melihat banjir ini."
          className="inline-flex shrink-0 items-center gap-1 rounded bg-op-accent/15 px-1.5 py-0.5 text-[9px] font-extrabold uppercase leading-none tracking-wider text-blue-300"
        >
          <BadgeCheck className="h-2.5 w-2.5" aria-hidden />
          Hasil uji
        </span>
      </div>

      {f && (
        <div className="px-2">
          <ul className="grid grid-cols-4 gap-1">
            {f.steps.map((x) => (
              <li key={x.h} className="rounded-lg border border-white/5 bg-op-surface-2 px-1 py-1.5 text-center">
                <p className="text-[10px] text-op-fg-3">+{x.h} jam</p>
                <p className="mt-1 text-sm font-bold leading-none tabular-nums text-op-fg">{x.pred}</p>
                <p className="mt-1 whitespace-nowrap text-[9px] tabular-nums text-op-fg-3" title="Rentang 80%, dalam cm">
                  {x.lo}–{x.hi}
                </p>
                <p
                  className={cn(
                    'mt-1 text-[11px] font-semibold leading-none tabular-nums',
                    x.p >= validation.replay.alert_p ? 'text-op-siaga-3' : 'text-op-fg-2',
                  )}
                  title={`Peluang muka air mencapai ${SIAGA3_CM} cm`}
                >
                  {pct(x.p)}
                </p>
              </li>
            ))}
          </ul>
          <p className="mt-1 text-[9px] text-op-fg-3">
            Per kotak: prakiraan (cm), rentang 80%, peluang Siaga 3 ({SIAGA3_CM} cm).
          </p>
          <p className={cn('mt-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] leading-snug', STATE[f.state].cls)} role="status">
            {STATE[f.state].text(f)}
          </p>
        </div>
      )}

      <div className="px-3 pb-3 pt-2">
        <Link href="/operator/validasi" className="inline-flex items-center gap-1.5 text-xs text-blue-400 transition-colors hover:text-blue-300">
          Lihat hasil pengujian <ArrowRight className="h-3.5 w-3.5" aria-hidden />
        </Link>
      </div>
    </section>
  );
}
