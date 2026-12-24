'use client';

// TMA teramati, prakiraan 3 jam sebelumnya, dan interval 80%-nya.

import React from 'react';
import {
  Area,
  Brush,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CHART } from '@/components/operator/ops/meta';
import { formatWibDateTime, formatWibTime, getWibParts } from '@/lib/time';
import type { SeriesPoint } from '@/lib/ops/validasi';

const DAY = 86_400_000;
const WIB = 7 * 3_600_000;

function dayTicks(from: number, to: number, everyDays: number): number[] {
  const out: number[] = [];
  for (let t = Math.ceil((from + WIB) / DAY) * DAY - WIB; t <= to; t += everyDays * DAY) out.push(t);
  return out;
}

export function LevelForecastChart({
  data,
  thresholds,
  height,
  mode,
  brush = false,
  domain,
}: {
  data: SeriesPoint[];
  thresholds: { value: number; label: string; color: string }[];
  height: number | string;
  mode: 'days' | 'hours';
  brush?: boolean;
  domain: [number, number];
}) {
  if (data.length === 0) return null;
  const from = data[0].t;
  const to = data[data.length - 1].t;
  return (
    <ResponsiveContainer width="100%" height={height as number}>
      <ComposedChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid stroke={CHART.grid} vertical={false} />
        <XAxis
          dataKey="t"
          type="number"
          scale="time"
          domain={['dataMin', 'dataMax']}
          ticks={mode === 'days' ? dayTicks(from, to, 5) : undefined}
          tickFormatter={(t: number) =>
            mode === 'days' ? `${getWibParts(t).day} Jan` : formatWibTime(t).replace(' WIB', '')
          }
          stroke={CHART.axis}
          fontSize={10}
          tickLine={false}
        />
        <YAxis
          domain={domain}
          allowDataOverflow
          stroke={CHART.axis}
          fontSize={10}
          tickLine={false}
          axisLine={false}
          width={34}
        />
        <Tooltip
          contentStyle={CHART.tooltip}
          labelStyle={CHART.tooltipLabel}
          itemStyle={CHART.tooltipItem}
          labelFormatter={(t: number) => formatWibDateTime(t)}
          formatter={(value: number | [number, number], name: string) => [
            Array.isArray(value) ? `${Math.round(value[0])}–${Math.round(value[1])} cm` : `${Math.round(value)} cm`,
            name,
          ]}
        />
        <Area
          dataKey="band"
          name="Interval 80%"
          stroke="none"
          fill={CHART.now}
          fillOpacity={0.2}
          isAnimationActive={false}
          connectNulls={mode === 'hours'}
        />
        {thresholds.map((th) => (
          <ReferenceLine
            key={th.label}
            y={th.value}
            stroke={th.color}
            strokeDasharray="4 3"
            label={{ value: th.label, fill: th.color, fontSize: 10, position: 'insideTopRight' }}
          />
        ))}
        <Line
          dataKey="pred"
          name="Prakiraan 3 jam sebelumnya"
          stroke={CHART.now}
          strokeWidth={1.5}
          dot={mode === 'hours' ? { r: 2 } : false}
          isAnimationActive={false}
          connectNulls={mode === 'hours'}
        />
        <Line
          dataKey="obs"
          name="Teramati (DSDA)"
          stroke={CHART.level}
          strokeWidth={1.75}
          dot={false}
          isAnimationActive={false}
          connectNulls={mode === 'hours'}
        />
        {brush && (
          <Brush
            dataKey="t"
            height={18}
            travellerWidth={8}
            stroke={CHART.axis}
            fill="rgb(var(--op-surface-2))"
            tickFormatter={(t: number) => `${getWibParts(t).day} Jan`}
          />
        )}
      </ComposedChart>
    </ResponsiveContainer>
  );
}

export function ChartKey() {
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[10px] text-op-fg-2">
      <li className="flex items-center gap-1.5">
        <span className="h-0.5 w-4 rounded bg-op-fg" aria-hidden /> Teramati (DSDA)
      </li>
      <li className="flex items-center gap-1.5">
        <span className="h-0.5 w-4 rounded bg-op-accent" aria-hidden /> Prakiraan 3 jam sebelumnya
      </li>
      <li className="flex items-center gap-1.5">
        <span className="h-2.5 w-4 rounded-sm bg-op-accent/25" aria-hidden /> Interval 80%
      </li>
      <li className="text-op-fg-3">Tinggi muka air dalam cm</li>
    </ul>
  );
}
