import React, { useState } from 'react';
import { Copy, Route as RouteIcon, ShieldCheck, WifiOff } from 'lucide-react';
import { useTelemetry } from '../context/TelemetryContext';
import type { Route } from '../router';
import { displayAlerts } from '../demo/canonical';
import { SAMPLE_ACTION_NOTE, gateReason } from '../services/actions';
import { blockSourceIp } from '../services/api';
import { buildCefExport, copyText } from '../services/exportPayload';
import { formatEncryptionChip } from '../services/formatters';
import { alertToRowTime, confidencePercent } from '../services/viewModels';
import {
  AlertTriagePanel,
  Button,
  Card,
  InfoPopover,
  StatusChip,
} from '../components';

export interface AlertDetailProps {
  alertId?: string;
  navigate: (route: Route) => void;
}

type CopyState = 'idle' | 'copied' | 'unavailable';

function clampRatio(value: number): number {
  if (!Number.isFinite(value)) return 0;
  return Math.max(0, Math.min(1, value));
}

export const AlertDetail: React.FC<AlertDetailProps> = ({ alertId, navigate }) => {
  const { state } = useTelemetry();
  const [notice, setNotice] = useState<string | null>(null);
  const [blocking, setBlocking] = useState(false);
  const [copyState, setCopyState] = useState<CopyState>('idle');

  const canRunLiveAction = state.connection === 'connected' && !state.isDemoMode;
  const actionEnabled = state.isDemoMode || canRunLiveAction;

  const alerts = displayAlerts(state);
  const alert = alertId ? alerts.find((entry) => entry.alert_id === alertId) : undefined;

  if (!alert) {
    return (
      <Card as="section">
        <h1 className="font-display text-headline-md font-extrabold tracking-tight text-ink">
          Alert not found
        </h1>
        <p className="mt-1 text-body-md text-ink-muted">
          This alert is no longer in the bounded 100-alert window. Open Alerts to review the
          current list.
        </p>
        <div className="mt-4">
          <Button variant="primary" onClick={() => navigate({ screen: 'alerts' })}>
            Back to Alerts
          </Button>
        </div>
      </Card>
    );
  }

  const flow = alert.flows[0];
  const confidence = confidencePercent(alert);
  const generatedAt = alertToRowTime(alert);
  const payload = buildCefExport(alert, generatedAt);
  const encryptionChip = flow ? formatEncryptionChip(flow.dst_port, flow.isSample) : null;
  const target = alert.destination_ips.length > 0 ? alert.destination_ips.join(', ') : 'n/a';

  const signals = flow
    ? [
        {
          label: 'Pattern match (XGBoost)',
          note: 'How closely this flow matches attack patterns seen during training.',
          value: flow.xgb_prob,
        },
        {
          label: 'Unusual behavior check (UEBA)',
          note: 'How far this flow deviates from the learned normal baseline.',
          value: flow.ueba_risk,
        },
        {
          label: 'Combined risk',
          note: 'The fused score used for the final classification.',
          value: alert.peak_fused_risk,
        },
      ]
    : [];

  const handleCopy = async () => {
    const ok = await copyText(payload);
    setCopyState(ok ? 'copied' : 'unavailable');
  };

  const sampleAction = () => setNotice(SAMPLE_ACTION_NOTE);

  const handleBlockSource = async () => {
    if (state.isDemoMode) {
      sampleAction();
      return;
    }
    if (!canRunLiveAction) return;
    setBlocking(true);
    try {
      const result = await blockSourceIp({
        source_ip: alert.src_ip,
        alert_id: alert.alert_id,
        reason: `${alert.status} incident`,
      });
      setNotice(
        `Block recorded for ${result.source_ip} (${result.blocked_count} active rule${
          result.blocked_count === 1 ? '' : 's'
        }).`
      );
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Failed to block source.');
    } finally {
      setBlocking(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-headline-md font-extrabold tracking-tight text-ink">
            Alert detail
          </h1>
          <p className="text-body-md text-ink-muted">
            {alert.status} incident from {alertToRowTime(alert)}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <StatusChip
            severity={alert.severity}
            label={alert.severity === 'threat' ? 'Threat' : 'Suspicious'}
          />
          <span className="font-mono text-label-sm text-ink-muted">ID: {alert.alert_id}</span>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 desktop:grid-cols-3">
        <div className="space-y-6 desktop:col-span-2">
          <Card as="section">
            <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
              Why this was flagged
            </h2>
            <p className="mt-2 text-body-lg text-ink">
              {flow?.plainMeaning || 'No plain-language summary recorded for this alert.'}
            </p>
            <p className="mt-2 text-label-md text-ink-muted">
              Source {alert.src_ip} — target {target}. Plain meaning describes the observed
              traffic, not a confirmed attack.
            </p>

            <dl className="mt-4 grid grid-cols-1 gap-3 text-label-md tablet:grid-cols-3">
              <div>
                <dt className="text-ink-muted">Detection confidence</dt>
                <dd className="font-display text-headline-sm text-ink">{confidence}%</dd>
              </div>
              <div>
                <dt className="text-ink-muted">Flows in alert</dt>
                <dd className="font-mono text-ink">{alert.flow_count}</dd>
              </div>
              <div>
                <dt className="text-ink-muted">Destination count</dt>
                <dd className="font-mono text-ink">{alert.destination_count}</dd>
              </div>
            </dl>
          </Card>

          <Card as="section">
            <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
              Detection signals
            </h2>
            <p className="text-label-md text-ink-muted">
              Only scores returned by the scoring endpoint are shown. Each bar is a 0–100%
              model score.
            </p>

            <ul className="mt-4 space-y-4">
              {signals.map((signal) => (
                <li key={signal.label}>
                  <div className="flex items-center justify-between gap-3">
                    <span className="inline-flex items-center gap-1.5 text-body-md text-ink">
                      {signal.label}
                      <InfoPopover
                        id={`signal-${alert.alert_id}-${signal.label}`}
                        triggerAriaLabel={`What ${signal.label} means`}
                        title="What this means"
                        content={<p className="text-body-md text-ink">{signal.note}</p>}
                      />
                    </span>
                    <span className="font-mono text-label-md text-ink">
                      {Math.round(clampRatio(signal.value) * 100)}%
                    </span>
                  </div>
                  <div className="mt-1.5 h-2 w-full rounded-full bg-surface-sunken" aria-hidden="true">
                    <div
                      className="h-2 rounded-full bg-accent"
                      style={{ width: `${Math.round(clampRatio(signal.value) * 100)}%` }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          </Card>

          <Card as="section">
            <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
              Route
            </h2>
            <p className="mt-2 flex flex-wrap items-center gap-2 font-mono text-data text-ink">
              <RouteIcon className="w-4 h-4 text-ink-muted" strokeWidth={1.5} aria-hidden="true" />
              {alert.src_ip} → {target}
            </p>
            {encryptionChip && (
              <p className="mt-2 inline-flex rounded-full bg-surface-sunken px-2.5 py-1 text-label-sm text-ink-muted">
                {encryptionChip}
              </p>
            )}
            {alert.destination_ips.length > 0 && (
              <div className="mt-3">
                <h3 className="text-label-sm uppercase tracking-wide text-ink-muted">
                  Destinations seen
                </h3>
                <ul className="mt-1 space-y-1 font-mono text-data text-ink">
                  {alert.destination_ips.map((destination) => (
                    <li key={destination}>{destination}</li>
                  ))}
                </ul>
              </div>
            )}
          </Card>
        </div>

        <div className="space-y-6">
          <Card as="section">
            <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
              Actions
            </h2>
            <p className="text-label-md text-ink-muted">
              Marking safe and blocking require a live network connector.
            </p>

            <div className="mt-4 flex flex-col gap-3">
              <Button
                variant="secondary"
                onClick={sampleAction}
                disabled={!state.isDemoMode}
                disabledReason={gateReason(state.isDemoMode)}
                icon={<ShieldCheck className="w-4 h-4" strokeWidth={1.5} />}
              >
                Mark as safe
              </Button>

              <Button
                variant="primary"
                onClick={() => {
                  void handleCopy();
                }}
                disabled={!flow}
                disabledReason={!flow ? 'Available after a flow is scored.' : undefined}
                icon={<Copy className="w-4 h-4" strokeWidth={1.5} />}
              >
                Send to security tools
              </Button>

              <Button
                variant="destructive-outline"
                onClick={() => {
                  void handleBlockSource();
                }}
                disabled={!actionEnabled || blocking}
                disabledReason={gateReason(actionEnabled)}
                icon={<WifiOff className="w-4 h-4" strokeWidth={1.5} />}
              >
                Block source
              </Button>
            </div>

            {copyState !== 'idle' && (
              <p role="status" className="mt-3 text-label-md text-ink-muted">
                {copyState === 'copied'
                  ? 'CEF export copied to your clipboard.'
                  : 'Clipboard is unavailable in this browser context.'}
              </p>
            )}

            {notice && (
              <p role="status" className="mt-3 rounded bg-surface-sunken px-3 py-2 text-label-md text-ink-muted">
                {notice}
              </p>
            )}

            <AlertTriagePanel alert={alert} />
          </Card>

          <Card as="section">
            <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
              Incident facts
            </h2>
            <dl className="mt-2 space-y-2 text-label-md">
              <div className="flex items-center justify-between gap-3">
                <dt className="text-ink-muted">Status</dt>
                <dd className="text-ink">{alert.status}</dd>
              </div>
              <div className="flex items-center justify-between gap-3">
                <dt className="text-ink-muted">Peak risk</dt>
                <dd className="font-mono text-ink">{alert.peak_fused_risk.toFixed(3)}</dd>
              </div>
              <div className="flex items-center justify-between gap-3">
                <dt className="text-ink-muted">First seen</dt>
                <dd className="font-mono text-ink">{alertToRowTime(alert)}</dd>
              </div>
            </dl>
          </Card>
        </div>
      </div>

      <p className="text-label-sm text-ink-muted">
        <a className="underline rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2" href="#/alerts">
          Back to Alerts
        </a>
      </p>
    </div>
  );
};
