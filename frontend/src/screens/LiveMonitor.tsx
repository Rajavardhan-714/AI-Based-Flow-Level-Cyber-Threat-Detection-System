import React, { useState } from 'react';
import { Info } from 'lucide-react';
import { useTelemetry } from '../context/TelemetryContext';
import type { Route } from '../router';
import { displayAlerts, displayHero, displayLatency, displayRows } from '../demo/canonical';
import { SAMPLE_ACTION_NOTE, gateReason } from '../services/actions';
import { compareSeverity } from '../utils/severitySort';
import type { TrafficRowData } from '../types';
import {
  ActionRow,
  Card,
  Gauge,
  InfoPopover,
  StatusHero,
  TrafficTable,
} from '../components';

export interface LiveMonitorProps {
  navigate: (route: Route) => void;
}

function SampleChip({ show }: { show: boolean }) {
  if (!show) return null;
  return (
    <span className="rounded-full bg-surface-sunken px-2.5 py-1 text-label-sm text-ink-muted">
      sample data
    </span>
  );
}

export const LiveMonitor: React.FC<LiveMonitorProps> = ({ navigate }) => {
  const { state, retryConnection, triggerDevReplay } = useTelemetry();
  const [sortColumn, setSortColumn] = useState<'time' | 'status'>('status');
  const [sortDirection, setSortDirection] = useState<'asc' | 'desc'>('desc');
  const [notice, setNotice] = useState<string | null>(null);

  const alerts = displayAlerts(state);
  const hero = displayHero(state);
  const rows = displayRows(state);
  const latency = displayLatency(state);
  const showSample = state.isDemoMode || state.isReplaying;

  const worstThreat = alerts.find(
    (alert) => alert.status === 'Ongoing' && alert.severity === 'threat'
  );

  const reviewWorst = () => {
    if (worstThreat) {
      navigate({ screen: 'alert-detail', alertId: worstThreat.alert_id });
    } else {
      navigate({ screen: 'alerts' });
    }
  };

  const handleSort = (column: 'time' | 'status') => {
    if (column === sortColumn) {
      setSortDirection((current) => (current === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortColumn(column);
      setSortDirection(column === 'status' ? 'desc' : 'desc');
    }
  };

  const sortedRows = [...rows].sort((a, b) => {
    if (sortColumn === 'status') {
      return compareSeverity(a.severity, b.severity, sortDirection);
    }
    return sortDirection === 'asc'
      ? a.timeIso.localeCompare(b.timeIso)
      : b.timeIso.localeCompare(a.timeIso);
  });

  const handleViewRow = (row: TrafficRowData) => {
    const owner = alerts.find(
      (alert) =>
        alert.alert_id === row.id || alert.flows.some((flow) => flow.flow_id === row.id)
    );
    if (owner) {
      navigate({ screen: 'alert-detail', alertId: owner.alert_id });
    } else {
      navigate({ screen: 'alerts' });
    }
  };

  const sampleAction = () => setNotice(SAMPLE_ACTION_NOTE);

  const emptyText = state.isDemoMode
    ? 'No traffic recorded.'
    : hero.status === 'disconnected'
    ? 'Traffic cannot be scored until the detection engine is reachable.'
    : 'No live traffic has been sent to the detection engine yet.';

  const heroActionLabel =
    hero.status === 'threat'
      ? 'Review threat'
      : hero.status === 'suspicious'
      ? 'Review alerts'
      : undefined;

  return (
    <div className="space-y-6">
      <StatusHero
        status={hero.status}
        headline={hero.headline}
        subline={hero.subline}
        disconnectedReason={hero.disconnectedReason}
        actionLabel={heroActionLabel}
        onAction={reviewWorst}
        onRetry={retryConnection}
      />

      <div className="grid grid-cols-1 gap-6 tablet:grid-cols-2">
        <Card as="section">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
                Response speed
              </h2>
              <p className="text-label-md text-ink-muted">
                {latency === null
                  ? 'Calibrating — waiting for scored flows'
                  : `Latency: ${Math.round(latency)} ms`}
              </p>
            </div>
            <InfoPopover
              id="live-response-speed"
              triggerAriaLabel="What response speed means"
              title="What this means"
              content={
                <p className="text-body-md text-ink">
                  AI inspects data in real time without slowing your connection down.
                </p>
              }
            />
          </div>

          <Gauge valueMs={latency} targetMs={50} title="Response speed" />
          <p className="text-center text-label-md text-ink-muted">
            Target: under 50 ms. Measured inside the detection engine.
          </p>
        </Card>

        <Card as="section">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
                Recommended Actions
              </h2>
              <p className="text-label-md text-ink-muted">Prioritized for you</p>
            </div>
            <span className="inline-flex items-center gap-1 text-label-sm text-ink-muted">
              <Info className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />
              One action at a time
            </span>
          </div>

          <div className="mt-2">
            <ActionRow
              title="Review the active threat"
              description="Open the alert to see the plain-language summary and contributing signals."
              buttonLabel="Inspect"
              onAction={reviewWorst}
            />
            <ActionRow
              title="Approve new printer connection"
              description="A printer on the local subnet is requesting credentials."
              buttonLabel="Approve"
              onAction={sampleAction}
              disabled={!state.isDemoMode}
              disabledReason={gateReason(state.isDemoMode)}
            />
            <ActionRow
              title="Automatic nightly backup"
              description="Local database snapshot and encrypted cloud store sync."
              buttonLabel="Schedule"
              onAction={sampleAction}
              disabled={!state.isDemoMode}
              disabledReason={gateReason(state.isDemoMode)}
            />
            {import.meta.env.DEV && state.isDemoMode && (
              <ActionRow
                title="Replay the research fixture"
                description="Send the approved sample flows through POST /predict and score them for real."
                buttonLabel="Replay"
                onAction={() => {
                  setNotice(null);
                  void triggerDevReplay();
                }}
              />
            )}
          </div>

          {notice && (
            <p role="status" className="mt-3 rounded bg-surface-sunken px-3 py-2 text-label-md text-ink-muted">
              {notice}
            </p>
          )}
        </Card>
      </div>

      <Card as="section">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
              Live Flow of Recent Traffic
            </h2>
            <p className="text-label-md text-ink-muted">
              Incoming and outgoing flows inspected by the detection engine.
            </p>
          </div>
          <SampleChip show={showSample} />
        </div>

        <div className="mt-4">
          <TrafficTable
            rows={sortedRows}
            sortColumn={sortColumn}
            sortDirection={sortDirection}
            onSort={handleSort}
            onViewRow={handleViewRow}
            emptyText={emptyText}
          />
        </div>
      </Card>
    </div>
  );
};
