import React from 'react';
import { Card } from './Card';
import type { DataPoint } from '../types';

export interface ChartProps {
  title: string;
  caption: string;
  primarySeries: DataPoint[];
  baselineSeries: DataPoint[];
  primaryLabel: string;
  baselineLabel: string;
  xLabel: string;
  yLabel: string;
  xDomain: [number, number];
  yDomain: [number, number];
  xTicks?: number[];
  yTicks?: number[];
  formatX?: (val: number) => string;
  formatY?: (val: number) => string;
  endLabels?: {
    primary?: string;
    baseline?: string;
  };
  srTableSummary?: string;
  className?: string;
}

export const Chart: React.FC<ChartProps> = ({
  title,
  caption,
  primarySeries,
  baselineSeries,
  primaryLabel,
  baselineLabel,
  xLabel,
  yLabel,
  xDomain,
  yDomain,
  xTicks,
  yTicks,
  formatX = (v) => v.toString(),
  formatY = (v) => v.toString(),
  endLabels,
  srTableSummary = 'Model detection accuracy across evasion disguise strengths',
  className = '',
}) => {
  // Chart dimensions inside SVG viewBox
  const width = 560;
  const height = 260;
  const padding = { top: 24, right: 90, bottom: 44, left: 54 };

  const plotWidth = width - padding.left - padding.right;
  const plotHeight = height - padding.top - padding.bottom;

  const [xMin, xMax] = xDomain;
  const [yMin, yMax] = yDomain;

  const scaleX = (x: number) => {
    const range = xMax - xMin || 1;
    return padding.left + ((x - xMin) / range) * plotWidth;
  };

  const scaleY = (y: number) => {
    const range = yMax - yMin || 1;
    return padding.top + plotHeight - ((y - yMin) / range) * plotHeight;
  };

  const buildPathD = (points: DataPoint[]) => {
    if (points.length === 0) return '';
    return points
      .map((p, i) => `${i === 0 ? 'M' : 'L'} ${scaleX(p.x).toFixed(1)} ${scaleY(p.y).toFixed(1)}`)
      .join(' ');
  };

  const primaryPath = buildPathD(primarySeries);
  const baselinePath = buildPathD(baselineSeries);

  const defaultXTicks = xTicks || [xMin, (xMin + xMax) / 2, xMax];
  const defaultYTicks = yTicks || [yMin, (yMin + yMax) / 2, yMax];

  const lastPrimary = primarySeries[primarySeries.length - 1];
  const lastBaseline = baselineSeries[baselineSeries.length - 1];

  return (
    <Card className={className} as="section">
      <div className="space-y-3">
        {/* Header */}
        <div>
          <h3 className="font-display font-extrabold text-headline-sm text-ink tracking-tight">
            {title}
          </h3>
          <p className="font-sans text-label-md text-ink-muted">
            {caption}
          </p>
        </div>

        {/* Legend */}
        <div className="flex flex-wrap items-center gap-5 text-label-sm font-sans pt-1">
          <div className="inline-flex items-center gap-2">
            <span className="w-4 h-0.5 bg-chart-primary rounded-full inline-block" aria-hidden="true" />
            <span className="text-ink font-medium">{primaryLabel}</span>
          </div>
          <div className="inline-flex items-center gap-2">
            <span className="w-4 h-0.5 border-b-2 border-dashed border-chart-baseline inline-block" aria-hidden="true" />
            <span className="text-ink-muted font-medium">{baselineLabel}</span>
          </div>
        </div>

        {/* SVG Line Chart */}
        <div className="w-full overflow-x-auto">
          <svg
            viewBox={`0 0 ${width} ${height}`}
            className="w-full max-w-[560px] h-auto overflow-visible select-none"
            role="img"
            aria-labelledby="chart-title"
          >
            <title id="chart-title">{title}</title>

            {/* Grid lines & Y Ticks */}
            {defaultYTicks.map((tick) => {
              const y = scaleY(tick);
              return (
                <g key={`y-tick-${tick}`}>
                  <line
                    x1={padding.left}
                    y1={y}
                    x2={width - padding.right}
                    y2={y}
                    stroke="var(--color-chart-grid, rgba(29,35,48,0.08))"
                    strokeWidth="1"
                  />
                  <text
                    x={padding.left - 8}
                    y={y + 4}
                    textAnchor="end"
                    className="fill-ink-muted font-mono text-[11px]"
                  >
                    {formatY(tick)}
                  </text>
                </g>
              );
            })}

            {/* X Axis & Ticks */}
            {defaultXTicks.map((tick) => {
              const x = scaleX(tick);
              return (
                <g key={`x-tick-${tick}`}>
                  <line
                    x1={x}
                    y1={padding.top}
                    x2={x}
                    y2={padding.top + plotHeight}
                    stroke="var(--color-chart-grid, rgba(29,35,48,0.08))"
                    strokeWidth="1"
                  />
                  <text
                    x={x}
                    y={padding.top + plotHeight + 18}
                    textAnchor="middle"
                    className="fill-ink-muted font-mono text-[11px]"
                  >
                    {formatX(tick)}
                  </text>
                </g>
              );
            })}

            {/* Axis Labels */}
            <text
              x={padding.left + plotWidth / 2}
              y={height - 4}
              textAnchor="middle"
              className="fill-ink-muted font-sans text-[12px] font-medium"
            >
              {xLabel}
            </text>

            <text
              x={-padding.top - plotHeight / 2}
              y={14}
              transform="rotate(-90)"
              textAnchor="middle"
              className="fill-ink-muted font-sans text-[12px] font-medium"
            >
              {yLabel}
            </text>

            {/* Baseline Series (dashed gray) */}
            {baselinePath && (
              <path
                d={baselinePath}
                fill="none"
                stroke="var(--color-chart-baseline, #8A93A3)"
                strokeWidth="2"
                strokeDasharray="4 4"
                strokeLinecap="round"
                strokeLinejoin="round"
                data-testid="chart-baseline-path"
              />
            )}

            {/* Primary Series (solid plum) */}
            {primaryPath && (
              <path
                d={primaryPath}
                fill="none"
                stroke="var(--color-chart-primary, #6E2E63)"
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeLinejoin="round"
                data-testid="chart-primary-path"
              />
            )}

            {/* End Labels */}
            {lastPrimary && endLabels?.primary && (
              <text
                x={scaleX(lastPrimary.x) + 6}
                y={scaleY(lastPrimary.y) + 4}
                className="fill-chart-primary font-sans text-[11px] font-semibold"
              >
                {endLabels.primary}
              </text>
            )}

            {lastBaseline && endLabels?.baseline && (
              <text
                x={scaleX(lastBaseline.x) + 6}
                y={scaleY(lastBaseline.y) + 4}
                className="fill-chart-baseline font-sans text-[11px]"
              >
                {endLabels.baseline}
              </text>
            )}
          </svg>
        </div>

        {/* Visually-hidden accessible data table for screen readers */}
        <table className="sr-only">
          <caption>{srTableSummary}</caption>
          <thead>
            <tr>
              <th scope="col">{xLabel}</th>
              <th scope="col">{primaryLabel}</th>
              <th scope="col">{baselineLabel}</th>
            </tr>
          </thead>
          <tbody>
            {primarySeries.map((p, i) => {
              const b = baselineSeries[i];
              return (
                <tr key={`sr-row-${i}`}>
                  <td>{formatX(p.x)}</td>
                  <td>{formatY(p.y)}</td>
                  <td>{b ? formatY(b.y) : '—'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
};

