import React, { useState } from 'react';
import { ChevronRight, ShieldCheck, WifiOff } from 'lucide-react';
import { useTelemetry } from '../context/TelemetryContext';
import { routeHref, type Route } from '../router';
import { displayAlerts, displayHero } from '../demo/canonical';
import { SAMPLE_ACTION_NOTE, gateReason } from '../services/actions';
import { alertToRowTime } from '../services/viewModels';
import type { Alert } from '../types';
import {
  AlertSheet,
  AlertTriagePanel,
  Button,
  Card,
  StatusChip,
} from '../components';

export interface AlertsProps {
  navigate: (route: Route) => void;
}

type Filter = 'all' | 'threat' | 'suspicious' | 'safe';

const FILTERS: Array<{ key: Filter; label: string }> = [
  { key: 'all', label: 'All Alerts' },
  { key: 'threat', label: 'Threat' },
  { key: 'suspicious', label: 'Suspicious' },
  { key: 'safe', label: 'Safe' },
];

export const Alerts: React.FC<AlertsProps> = ({ navigate }) => {
  const { state } = useTelemetry();
  const [filter, setFilter] = useState<Filter>('all');
  const [isolateOpen, setIsolateOpen] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const alerts = displayAlerts(state);
  const hero = displayHero(state);
  const hasSampleAlerts = state.alerts.some((alert) =>
    alert.flows.some((flow) => flow.isSample)
  );
  const showSample = state.isDemoMode || state.isReplaying || hasSampleAlerts;

  const counts: Record<Filter, number> = {
    all: alerts.length,
    threat: alerts.filter((alert) => alert.severity === 'threat').length,
    suspicious: alerts.filter((alert) => alert.severity === 'suspicious').length,
    safe: 0,
  };

  const filtered = filter === 'all' ? alerts : alerts.filter((alert) => alert.severity === filter);

  const openAlert = (alert: Alert) =>
    navigate({ screen: 'alert-detail', alertId: alert.alert_id });

  const emptyCopy =
    filtered.length === 0
      ? filter === 'all'
        ? hero.status === 'safe'
          ? 'No alerts. Your network looks safe.'
          : 'No alerts right now. The detection engine is monitoring traffic.'
        : `No ${filter} alerts right now.`
      : '';

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-headline-md font-extrabold tracking-tight text-ink">
            Alerts
          </h1>
          <p className="text-body-md text-ink-muted">
            Review, investigate, and triage suspicious traffic flagged by Sentinel AI
            {showSample ? ' (sample data).' : '.'}
          </p>
        </div>
        {showSample && (
          <span className="rounded-full bg-surface-sunken px-2.5 py-1 text-label-sm text-ink-muted">
            sample data
          </span>
        )}
      </div>

      <div className="grid grid-cols-1 gap-6 wide:grid-cols-3">
        <div className="space-y-4 wide:col-span-2">
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filter alerts by severity">
            {FILTERS.map((entry) => {
              const active = filter === entry.key;
              return (
                <button
                  key={entry.key}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setFilter(entry.key)}
                  className={`inline-flex min-h-[44px] items-center gap-2 rounded-full border px-4 text-label-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2 ${
                    active
                      ? 'border-accent bg-accent-soft text-accent font-semibold'
                      : 'border-hairline bg-surface text-ink-muted hover:text-ink'
                  }`}
                >
                  <span>{entry.label}</span>
                  <span className="font-mono text-label-sm">({counts[entry.key]})</span>
                </button>
              );
            })}
          </div>

          {filtered.length === 0 ? (
            <Card as="section">
              <div className="flex items-start gap-3">
                <ShieldCheck className="w-6 h-6 text-safe shrink-0" strokeWidth={1.5} aria-hidden="true" />
                <div>
                  <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
                    {emptyCopy}
                  </h2>
                  <p className="text-label-md text-ink-muted">
                    Sentinel AI keeps checking background traffic. Nothing to do here.
                  </p>
                </div>
              </div>
            </Card>
          ) : (
            <ul className="space-y-4">
              {filtered.map((alert) => {
                const flow = alert.flows[0];
                const target =
                  alert.destination_ips.length > 0 ? alert.destination_ips.join(', ') : 'n/a';
                return (
                  <li key={alert.alert_id}>
                    <Card as="article">
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="flex items-center gap-3">
                          <StatusChip
                            severity={alert.severity}
                            label={alert.severity === 'threat' ? 'Threat' : 'Suspicious'}
                          />
                          <span className="font-mono text-label-sm text-ink-muted">
                            {alertToRowTime(alert)}
                          </span>
                        </div>
                        <span className="font-mono text-label-sm text-ink-muted">
                          ID: {alert.alert_id}
                        </span>
                      </div>

                      <h2 className="mt-3 font-display text-headline-sm font-extrabold tracking-tight text-ink">
                        {alert.src_ip}
                      </h2>
                      <p className="text-body-md text-ink">
                        {flow?.plainMeaning || 'No plain-language summary recorded.'}
                      </p>

                      <dl className="mt-3 grid grid-cols-1 gap-2 text-label-md tablet:grid-cols-2">
                        <div>
                          <dt className="text-ink-muted">Target</dt>
                          <dd className="font-mono text-ink">{target}</dd>
                        </div>
                        <div>
                          <dt className="text-ink-muted">Flows in this alert</dt>
                          <dd className="font-mono text-ink">{alert.flow_count}</dd>
                        </div>
                      </dl>

                      <div className="mt-4 flex justify-end">
                        <Button
                          variant="secondary"
                          onClick={() => openAlert(alert)}
                          icon={<ChevronRight className="w-4 h-4" strokeWidth={1.5} />}
                          aria-label={`Investigate alert ${alert.alert_id}`}
                        >
                          Investigate
                        </Button>
                      </div>

                      <AlertTriagePanel alert={alert} />
                    </Card>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div className="space-y-4">
          <Card as="section">
            <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
              Live Perimeter State
            </h2>
            <p className="text-label-md text-ink-muted">
              {counts.threat} threat to review; {counts.suspicious} suspicious item
              {counts.suspicious === 1 ? '' : 's'} to check
            </p>

            <dl className="mt-3 space-y-2 text-label-md">
              <div className="flex items-center justify-between">
                <dt className="text-ink-muted">Threat</dt>
                <dd className="font-mono text-ink">{counts.threat}</dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-ink-muted">Suspicious</dt>
                <dd className="font-mono text-ink">{counts.suspicious}</dd>
              </div>
              <div className="flex items-center justify-between">
                <dt className="text-ink-muted">Alerts kept</dt>
                <dd className="font-mono text-ink">{alerts.length}</dd>
              </div>
            </dl>

            {state.evicted_alert_count > 0 && (
              <p className="mt-3 text-label-sm text-ink-muted">
                {state.evicted_alert_count} older alert
                {state.evicted_alert_count > 1 ? 's' : ''} not shown.
              </p>
            )}

            <div className="mt-4">
              <Button
                variant="secondary"
                onClick={() => setIsolateOpen(true)}
                disabled={!state.isDemoMode}
                disabledReason={gateReason(state.isDemoMode)}
                icon={<WifiOff className="w-4 h-4" strokeWidth={1.5} />}
              >
                Isolate Guest Gateway
              </Button>
            </div>
          </Card>

          <Card as="section">
            <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
              What to do
            </h2>
            <p className="text-label-md text-ink-muted">
              If you do not recognize a destination or a device&apos;s sudden midnight
              activity, you can isolate it without restarting your equipment. Isolation
              must be performed from your gateway; Sentinel AI does not change your network.
            </p>
          </Card>
        </div>
      </div>

      {notice && (
        <p role="status" className="rounded bg-surface-sunken px-3 py-2 text-label-md text-ink-muted">
          {notice}
        </p>
      )}

      <AlertSheet
        isOpen={isolateOpen}
        onClose={() => setIsolateOpen(false)}
        title="Isolate Guest Wi-Fi?"
        footer={
          <div className="flex justify-end gap-3">
            <Button variant="secondary" onClick={() => setIsolateOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="destructive-outline"
              onClick={() => {
                setIsolateOpen(false);
                setNotice(SAMPLE_ACTION_NOTE);
              }}
            >
              Confirm Isolation
            </Button>
          </div>
        }
      >
        <p className="text-body-md text-ink">
          {counts.threat} threat to review; {counts.suspicious} suspicious item
          {counts.suspicious === 1 ? '' : 's'} to check. You can undo isolation at any time in
          Gateway settings.
        </p>
        <p className="mt-2 text-label-md text-ink-muted">Sample data: actions shown here are examples only.</p>
      </AlertSheet>

      <p className="text-label-sm text-ink-muted">
        <a className="underline rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2" href={routeHref({ screen: 'monitor' })}>
          Back to Live Monitor
        </a>
      </p>
    </div>
  );
};
