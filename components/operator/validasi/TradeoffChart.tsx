'use client';

// Alarm palsu per tahun dibanding kejadian yang diperingatkan minimal satu jam
// sebelumnya. Tiap titik satu batas; makin ke kiri atas makin baik.

import React from 'react';
import { CartesianGrid, ReferenceDot, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from 'recharts';
import { CHART } from '@/components/operator/ops/meta';
import { num, pct, perYear, type CurvePoint, type SeasonTest } from '@/lib/ops/validasi';

const MAX_PER_YEAR = 65;

interface Dot {
  x: number;
  y: number;
  name: string;
  at: string;
}

const dots = (points: CurvePoint[], name: string, at: (v: number) => string): Dot[] =>
  points
    .map((p) => ({ x: perYear(p.false), y: p.useful, name, at: at(p.at) }))
    .filter((d) => d.x <= MAX_PER_YEAR)
    .sort((a, b) => a.x - b.x);

function Tip({ active, payload }: { active?: boolean; payload?: { payload: Dot }[] }) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div style={CHART.tooltip} className="px-2 py-1.5">
      <p style={CHART.tooltipLabel}>
        {d.name}, batas {d.at}
      </p>
      <p style={CHART.tooltipItem}>
        {d.y} kejadian diperingatkan ≥ 1 jam, {num(d.x, 0)} alarm palsu per tahun
      </p>
    </div>
  );
}

export function TradeoffChart({ test, height }: { test: SeasonTest; height: number }) {
  const model = dots(test.curve.model, 'Noah', (v) => pct(v, v < 0.1 && v !== 0.05 ? 1 : 0));
  const rule = dots(test.curve.rule, 'Aturan tinggi air', (v) => `${v} cm`);
  const trend = dots(test.curve.trend, 'Tren diteruskan', (v) => `${num(v, v % 1 ? 1 : 0)} jam`);
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ScatterChart margin={{ top: 8, right: 12, left: 0, bottom: 14 }}>
        <CartesianGrid stroke={CHART.grid} />
        <XAxis
          type="number"
          dataKey="x"
          domain={[0, MAX_PER_YEAR]}
          ticks={[0, 10, 20, 30, 40, 50, 60]}
          stroke={CHART.axis}
          fontSize={10}
          tickLine={false}
          label={{ value: 'Alarm palsu per tahun', fill: CHART.axis, fontSize: 10, position: 'insideBottom', offset: -8 }}
        />
        <YAxis
          type="number"
          dataKey="y"
          domain={[0, test.model.events]}
          ticks={[0, 20, 40, 60]}
          stroke={CHART.axis}
          fontSize={10}
          tickLine={false}
          axisLine={false}
          width={28}
        />
        <Tooltip content={<Tip />} cursor={false} />
        <Scatter data={trend} fill={CHART.axis} fillOpacity={0.6} line={{ stroke: CHART.axis, strokeOpacity: 0.6, strokeDasharray: '2 3' }} isAnimationActive={false} />
        <Scatter data={rule} fill={CHART.level} line={{ stroke: CHART.level, strokeWidth: 1.5 }} isAnimationActive={false} />
        <Scatter data={model} fill={CHART.now} line={{ stroke: CHART.now, strokeWidth: 2 }} isAnimationActive={false} />
        <ReferenceDot x={perYear(test.model.false)} y={test.model.useful} r={7} fill="none" stroke={CHART.now} strokeWidth={2} />
        <ReferenceDot x={perYear(test.rule.false)} y={test.rule.useful} r={7} fill="none" stroke={CHART.level} strokeWidth={1.5} />
      </ScatterChart>
    </ResponsiveContainer>
  );
}

export function TradeoffKey({ test }: { test: SeasonTest }) {
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[10px] text-op-fg-2">
      <li className="flex items-center gap-1.5">
        <span className="h-2 w-2 rounded-full bg-op-accent" aria-hidden /> Noah
      </li>
      <li className="flex items-center gap-1.5">
        <span className="h-2 w-2 rounded-full bg-op-fg" aria-hidden /> Alarm saat air mencapai tinggi tertentu
      </li>
      <li className="flex items-center gap-1.5">
        <span className="h-2 w-2 rounded-full bg-op-fg-3" aria-hidden /> Tren satu jam terakhir diteruskan
      </li>
      <li className="text-op-fg-3">
        Lingkaran: batas yang ditetapkan sebelum uji ({pct(test.alert_p)} dan {num(test.rule_cm, 0)} cm)
      </li>
    </ul>
  );
}
