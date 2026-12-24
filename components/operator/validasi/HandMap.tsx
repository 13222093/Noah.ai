'use client';

// Peta kerentanan genangan HAND di atas basemap operator. Client-only
// (Leaflet); dimuat dengan next/dynamic dan ssr: false.

import { useCallback, useState } from 'react';
import { ImageOverlay as _ImageOverlay } from 'react-leaflet';
import OperatorMap from '@/components/operator/map/OperatorMap';
import { MAP_OVERLAY_CARD } from '@/components/operator/map/MapControls';
import type { HandResult } from '@/lib/ops/validasi';
import { pct } from '@/lib/ops/validasi';
import { cn } from '@/lib/utils';

// react-leaflet's typings clash with this project's React types (see OperatorMap).
const ImageOverlay = _ImageOverlay as any;

export default function HandMap({ hand }: { hand: HandResult }) {
  const [isFullscreen, setIsFullscreen] = useState(false);
  const toggle = useCallback(() => setIsFullscreen((f) => !f), []);
  return (
    <OperatorMap
      isFullscreen={isFullscreen}
      onFullscreenToggle={toggle}
      className="h-full w-full rounded-none"
      center={[-6.223, 106.83]}
      zoom={11}
      overlay={
        <div className={cn(MAP_OVERLAY_CARD, 'absolute bottom-4 left-3 z-[1000] w-[196px] px-2.5 py-2')}>
          <p className="mb-1.5 text-[10px] font-semibold text-op-fg">Tinggi di atas sungai terdekat</p>
          <ul className="space-y-1">
            {hand.classes.map((c) => (
              <li key={c.id} className="flex items-center gap-2 text-[10px] text-op-fg-2">
                <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ backgroundColor: c.color }} aria-hidden />
                <span className="flex-1">{c.label}</span>
                <span className="font-mono tabular-nums text-op-fg-3">{pct(c.area_share)}</span>
              </li>
            ))}
          </ul>
        </div>
      }
    >
      <ImageOverlay url={hand.image} bounds={hand.bounds} opacity={0.72} className="[image-rendering:pixelated]" />
    </OperatorMap>
  );
}
