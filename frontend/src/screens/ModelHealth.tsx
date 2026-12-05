import React from 'react';
import { Activity, ShieldCheck } from 'lucide-react';
import { useTelemetry } from '../context/TelemetryContext';
import { useBenchmarks } from '../hooks/useBenchmarks';
import { deriveModelHealth, formatPercent } from '../services/modelHealth';
import { formatEngineStatus } from '../services/formatters';
import { formatUptime } from '../services/viewModels';
import { Card, Chart, Gauge, InfoPopover } from '../components';

function MetricCard({
  title,
  value,
  note,
  explanation,
}: {
  title: string;
  value: string;
  note: string;
  explanation: string;
}) {
  return (
    <Card as="section">
      <div className="flex items-start justify-between gap-3">
        <h3 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
          {title}
        </h3>
        <InfoPopover
          id={`health-${title.replace(/\s+/g, '-').toLowerCase()}`}
          triggerAriaLabel={`What ${title} means`}
          title="What this means"
          content={<p className="text-body-md text-ink">{explanation}</p>}
        />
      </div>
      <p className="mt-2 font-display text-display-mobile font-extrabold tracking-tight text-ink">
        {value}
      </p>
      <p className="mt-1 text-label-md text-ink-muted">{note}</p>
    </Card>
  );
}

export const ModelHealth: React.FC = () => {
  const { state } = useTelemetry();
  const { benchmarks, loading, error } = useBenchmarks();
  const facts = deriveModelHealth(
    benchmarks.evasion,
    benchmarks.latency,
    benchmarks.matrix,
    benchmarks.calibration
  );

  const liveLatency = state.p95LatencyMs ?? facts.responseSpeedMs;
  const targetMs = facts.targetMs ?? 50;

  const modelsLoaded = state.health
    ? Object.values(state.health.models_loaded).filter(Boolean).length
    : null;
  const modelsTotal = state.health ? Object.keys(state.health.models_loaded).length : null;

  const hasChart =
    facts.primarySeries.length >= 2 && facts.baselineSeries.length >= 2;
  const lastPrimary = facts.primarySeries[facts.primarySeries.length - 1];
  const lastBaseline = facts.baselineSeries[facts.baselineSeries.length - 1];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-headline-md font-extrabold tracking-tight text-ink">
            Engine health
          </h1>
          <p className="text-body-md text-ink-muted">
            Live engine status plus detection quality from the approved research benchmarks.
          </p>
        </div>
        <span className="rounded-full bg-surface-sunken px-2.5 py-1 text-label-sm text-ink-muted">
          benchmark data
        </span>
      </div>

      <Card as="section">
        <div className="grid grid-cols-1 gap-4 tablet:grid-cols-3">
          <div className="flex items-start gap-3">
            <Activity className="w-5 h-5 text-ink-muted shrink-0" strokeWidth={1.5} aria-hidden="true" />
            <div>
              <p className="text-label-md text-ink-muted">Engine status</p>
              <p className="font-display text-headline-sm font-extrabold text-ink">
                {formatEngineStatus(state.connection, state.disconnectedReason)}
              </p>
              <p className="text-label-sm text-ink-muted">
                {state.health?.status ?? 'No health probe received yet'}
              </p>
            </div>
          </div>

          <div className="flex items-start gap-3">
            <ShieldCheck className="w-5 h-5 text-ink-muted shrink-0" strokeWidth={1.5} aria-hidden="true" />
            <div>
              <p className="text-label-md text-ink-muted">Models loaded</p>
              <p className="font-display text-headline-sm font-extrabold text-ink">
                {modelsLoaded === null ? '—' : `${modelsLoaded} of ${modelsTotal}`}
              </p>
              <p className="text-label-sm text-ink-muted">
                Uptime: {formatUptime(state.health?.uptime_seconds ?? null)}
              </p>
            </div>
          </div>

          <div>
            <p className="text-label-md text-ink-muted">Last verified benchmark</p>
            <p className="font-mono text-data text-ink">
              {facts.verifiedAt ?? (loading ? 'Loading…' : 'Unavailable')}
            </p>
            <p className="text-label-sm text-ink-muted">
              Figures come from files under public/data/, not live capture.
            </p>
          </div>
        </div>
      </Card>

      {error && !loading && (
        <Card as="section">
          <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
            Benchmark data unavailable
          </h2>
          <p className="mt-1 text-body-md text-ink-muted">
            The approved benchmark files could not be loaded. No values are shown rather than
            guessing.
          </p>
        </Card>
      )}

      <div className="grid grid-cols-1 gap-6 tablet:grid-cols-3">
        <MetricCard
          title="Detection accuracy"
          value={loading && facts.detectionAccuracyPct === null ? '…' : formatPercent(facts.detectionAccuracyPct)}
          note={
            facts.detectionF1 === null
              ? 'No approved F1 measurement loaded.'
              : `F1 score: ${facts.detectionF1.toFixed(3)} on the hardened model.`
          }
          explanation="Out of 1,000 attacks, this is how many the AI catches without missing threats."
        />
        <MetricCard
          title="Disguised attacks caught"
          value={
            loading && facts.disguisedAccuracyPct === null
              ? '…'
              : formatPercent(facts.disguisedAccuracyPct)
          }
          note={
            facts.baselineDisguisedPct === null
              ? 'No baseline comparison loaded.'
              : `Typical model without hardening: ${formatPercent(facts.baselineDisguisedPct)} at the same disguise strength.`
          }
          explanation="When attackers camouflage their traffic to look innocent, the AI still spots disguised attacks."
        />
        <Card as="section">
          <div className="flex items-start justify-between gap-3">
            <h3 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
              Response speed
            </h3>
            <InfoPopover
              id="health-response-speed"
              triggerAriaLabel="What response speed means"
              title="What this means"
              content={
                <p className="text-body-md text-ink">
                  Decisions happen inside your local service before data reaches private
                  computers.
                </p>
              }
            />
          </div>
          <Gauge valueMs={liveLatency} targetMs={targetMs} title="Response speed" />
          <p className="text-center text-label-md text-ink-muted">
            {state.p95LatencyMs !== null
              ? 'Live p95 from scored flows.'
              : 'Benchmark p95; no live flows scored yet.'}
          </p>
        </Card>
      </div>

      {hasChart && (
        <Chart
          title="Detection accuracy vs. disguised-attack strength"
          caption="Higher line = better at catching disguised attacks."
          primarySeries={facts.primarySeries}
          baselineSeries={facts.baselineSeries}
          primaryLabel="Sentinel AI (hybrid)"
          baselineLabel="Typical model without hardening"
          xLabel="Disguised-attack strength (%)"
          yLabel="Detection accuracy (%)"
          xDomain={[0, 50]}
          yDomain={[0, 100]}
          xTicks={[0, 10, 20, 30, 50]}
          yTicks={[0, 25, 50, 75, 100]}
          formatX={(value) => `${value}%`}
          formatY={(value) => `${value}%`}
          endLabels={{
            primary: lastPrimary ? `${lastPrimary.y.toFixed(1)}%` : undefined,
            baseline: lastBaseline ? `${lastBaseline.y.toFixed(1)}%` : undefined,
          }}
          srTableSummary="Model detection accuracy across disguised-attack strengths"
        />
      )}

      <Card as="section">
        <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
          Works on new networks
        </h2>
        <p className="text-label-md text-ink-muted">
          Aligned zero-shot F1 measured across the approved cross-dataset matrix.
        </p>

        {facts.datasets.length === 0 ? (
          <p className="mt-3 text-body-md text-ink-muted">
            No benchmark matrix loaded.
          </p>
        ) : (
          <div className="mt-3 w-full overflow-x-auto rounded border border-hairline">
            <table className="w-full min-w-[640px] border-collapse text-left font-sans text-body-md">
              <thead>
                <tr className="border-b border-hairline bg-surface-tray text-label-sm text-ink-muted">
                  <th scope="col" className="py-3 px-4">Benchmark</th>
                  <th scope="col" className="py-3 px-4">Method</th>
                  <th scope="col" className="py-3 px-4">Supervision</th>
                  <th scope="col" className="py-3 px-4 text-right">Detection accuracy (F1)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {facts.datasets.map((row) => (
                  <tr key={row.dataset}>
                    <td className="py-3 px-4 font-mono text-data text-ink">{row.dataset}</td>
                    <td className="py-3 px-4 text-ink-muted">{row.method}</td>
                    <td className="py-3 px-4 text-ink-muted">{row.supervision}</td>
                    <td className="py-3 px-4 text-right font-mono text-data text-ink">
                      {row.f1Pct.toFixed(1)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
};
