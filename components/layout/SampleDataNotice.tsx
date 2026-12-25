'use client';

import React from 'react';
import { ExternalLink, FlaskConical } from 'lucide-react';
import { useLanguage } from '@/src/context/LanguageContext';
import { cn } from '@/lib/utils';

export const POSKO_BANJIR_URL = 'https://poskobanjir.dsdadki.web.id/';

// Pages of the original app whose figures, alerts or headlines are written into
// the code or drawn at random (lib/mock-data.ts, FLOOD_MOCK_ALERTS, and so on).
const SAMPLE_PAGES = [
  '/dashboard', '/alerts', '/sensor-data', '/statistics',
  '/evacuation', '/cctv-simulation', '/flood-predict', '/flood-map',
];

export function hasSampleData(pathname: string): boolean {
  return SAMPLE_PAGES.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

/**
 * One-line bar. Its height is shared with tiling.css as --sample-notice-h.
 * It is raised and opaque because the map on /flood-map is fixed over the page.
 */
export function SampleDataNotice() {
  const { t } = useLanguage();
  return (
    <div
      role="note"
      className="relative z-10 flex h-[28px] shrink-0 items-center justify-center gap-2 border-b border-amber-500/20 bg-[#1c160b] px-3 text-[11px] text-amber-300"
    >
      <FlaskConical size={12} className="shrink-0" aria-hidden />
      <span className="truncate">
        <strong className="font-bold">{t('sampleData.label')}</strong>
        <span className="hidden sm:inline">. {t('sampleData.detail')}</span>
      </span>
      <a
        href={POSKO_BANJIR_URL}
        target="_blank"
        rel="noopener noreferrer"
        className="flex shrink-0 items-center gap-1 underline underline-offset-2 hover:text-amber-200"
      >
        {t('sampleData.link')}
        <ExternalLink size={10} aria-hidden />
      </a>
    </div>
  );
}

/** Takes the place of the LIVE chips on panels that are filled with sample data. */
export function SampleDataChip({ className }: { className?: string }) {
  const { t } = useLanguage();
  return (
    <span className={cn('flex items-center gap-1 whitespace-nowrap text-[9px] font-medium uppercase text-amber-400', className)}>
      <span className="h-1.5 w-1.5 rounded-full bg-amber-500" aria-hidden />
      {t('sampleData.label')}
    </span>
  );
}
