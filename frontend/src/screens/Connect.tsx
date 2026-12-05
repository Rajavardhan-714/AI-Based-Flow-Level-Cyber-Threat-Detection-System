import React, { useState } from 'react';
import { CheckCircle2, Copy, Plug, Server, WifiOff } from 'lucide-react';
import { useTelemetry } from '../context/TelemetryContext';
import { displayAlerts } from '../demo/canonical';
import { SAMPLE_ACTION_NOTE, gateReason } from '../services/actions';
import {
  buildExportPayload,
  copyText,
  type ExportFormat,
} from '../services/exportPayload';
import { formatStreamChip } from '../services/formatters';
import { alertToRowTime, formatUptime } from '../services/viewModels';
import { ActionRow, Button, Card, InfoPopover } from '../components';

type CopyState = 'idle' | 'copied' | 'unavailable';

const SCHEMAS: Array<{ key: ExportFormat; label: string; description: string }> = [
  {
    key: 'json',
    label: 'JSON',
    description:
      'JavaScript Object Notation — a digital envelope that packages alert facts into readable text.',
  },
  {
    key: 'cef',
    label: 'CEF',
    description:
      'Common Event Format — a standard layout that corporate security dashboards such as Splunk expect.',
  },
];

export const Connect: React.FC = () => {
  const { state } = useTelemetry();
  const [format, setFormat] = useState<ExportFormat>('json');
  const [copyState, setCopyState] = useState<CopyState>('idle');
  const [notice, setNotice] = useState<string | null>(null);

  const alerts = [...displayAlerts(state)].sort(
    (a, b) => b.last_seen_server_ts - a.last_seen_server_ts
  );
  const newest = alerts[0] ?? null;
  const generatedAt = newest ? alertToRowTime(newest) : 'No alert selected';
  const payload = newest ? buildExportPayload(newest, format, generatedAt) : null;
  const stream = formatStreamChip(state.health, state.connection);

  const modelsLoaded = state.health
    ? Object.values(state.health.models_loaded).filter(Boolean).length
    : null;
  const modelsTotal = state.health ? Object.keys(state.health.models_loaded).length : null;

  const handleCopy = async () => {
    if (!payload) return;
    const ok = await copyText(payload);
    setCopyState(ok ? 'copied' : 'unavailable');
  };

  const sampleAction = () => setNotice(SAMPLE_ACTION_NOTE);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-display text-headline-md font-extrabold tracking-tight text-ink">
            Connect &amp; export
          </h1>
          <p className="text-body-md text-ink-muted">
            Send alerts to your security tools and review how Sentinel AI is running.
          </p>
        </div>
        <span
          className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-label-md ${
            stream.active
              ? 'border-safe-stroke bg-safe-fill text-safe-text'
              : 'border-threat-stroke bg-threat-fill text-threat-text'
          }`}
        >
          {stream.active ? (
            <CheckCircle2 className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
          ) : (
            <WifiOff className="w-4 h-4" strokeWidth={1.5} aria-hidden="true" />
          )}
          {stream.label}
        </span>
      </div>

      <div className="grid grid-cols-1 gap-6 desktop:grid-cols-2">
        <Card as="section">
          <div className="flex items-start justify-between gap-3">
            <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
              Where Sentinel runs
            </h2>
            <Server className="w-5 h-5 text-ink-muted" strokeWidth={1.5} aria-hidden="true" />
          </div>

          <dl className="mt-3 space-y-2 text-label-md">
            <div className="flex items-center justify-between gap-3">
              <dt className="text-ink-muted">Engine status</dt>
              <dd className="text-ink">{state.health?.status ?? 'No health probe yet'}</dd>
            </div>
            <div className="flex items-center justify-between gap-3">
              <dt className="text-ink-muted">Models loaded</dt>
              <dd className="font-mono text-ink">
                {modelsLoaded === null ? '—' : `${modelsLoaded} of ${modelsTotal}`}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-3">
              <dt className="text-ink-muted">Uptime</dt>
              <dd className="font-mono text-ink">
                {formatUptime(state.health?.uptime_seconds ?? null)}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-3">
              <dt className="text-ink-muted">Model version</dt>
              <dd className="font-mono text-ink">
                {state.thresholds?.model_version ?? 'Not reported by the service'}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-3">
              <dt className="text-ink-muted">Live response speed</dt>
              <dd className="font-mono text-ink">
                {state.p95LatencyMs === null ? 'Calibrating' : `${Math.round(state.p95LatencyMs)} ms`}
              </dd>
            </div>
          </dl>

          <p className="mt-3 text-label-md text-ink-muted">
            Sentinel AI runs in your own environment. This page reports only values returned by
            the running service; it does not claim memory or version numbers the service has not
            reported.
          </p>
        </Card>

        <Card as="section">
          <div className="flex items-start justify-between gap-3">
            <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
              Send alerts to your security tools
            </h2>
            <Plug className="w-5 h-5 text-ink-muted" strokeWidth={1.5} aria-hidden="true" />
          </div>
          <p className="text-label-md text-ink-muted">
            Payloads are built from the most recent scored alert only. Copying is local; nothing
            leaves this browser.
          </p>

          <div className="mt-3 flex flex-wrap items-center gap-2" role="group" aria-label="Payload format">
            {SCHEMAS.map((schema) => {
              const active = format === schema.key;
              return (
                <span key={schema.key} className="inline-flex items-center gap-1">
                  <button
                    type="button"
                    aria-pressed={active}
                    onClick={() => {
                      setFormat(schema.key);
                      setCopyState('idle');
                    }}
                    className={`min-h-[44px] rounded-full border px-4 text-label-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2 ${
                      active
                        ? 'border-accent bg-accent-soft text-accent font-semibold'
                        : 'border-hairline bg-surface text-ink-muted hover:text-ink'
                    }`}
                  >
                    {schema.label}
                  </button>
                  <InfoPopover
                    id={`schema-${schema.key}`}
                    triggerAriaLabel={`What ${schema.label} means`}
                    title={schema.label}
                    content={<p className="text-body-md text-ink">{schema.description}</p>}
                  />
                </span>
              );
            })}
          </div>

          {payload ? (
            <>
              <div className="mt-3 flex items-center justify-between gap-3">
                <span className="text-label-md text-ink-muted">
                  Incident {newest?.alert_id} · {generatedAt}
                </span>
                <Button
                  variant="secondary"
                  onClick={() => {
                    void handleCopy();
                  }}
                  icon={<Copy className="w-4 h-4" strokeWidth={1.5} />}
                  className="min-h-[36px] px-3 py-1 text-label-md"
                >
                  Copy {format === 'json' ? 'JSON' : 'CEF'}
                </Button>
              </div>
              <pre className="mt-2 max-h-72 overflow-auto rounded border border-hairline bg-surface-sunken p-3 font-mono text-data text-ink">
                {payload}
              </pre>
              {copyState !== 'idle' && (
                <p role="status" className="mt-2 text-label-md text-ink-muted">
                  {copyState === 'copied'
                    ? 'Payload copied to your clipboard.'
                    : 'Clipboard is unavailable in this browser context.'}
                </p>
              )}
            </>
          ) : (
            <p className="mt-3 rounded bg-surface-sunken px-3 py-2 text-label-md text-ink-muted">
              No scored alert yet. Send traffic through the detection engine, then return here to
              export a real payload.
            </p>
          )}
        </Card>
      </div>

      <Card as="section">
        <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
          Delivery and endpoint
        </h2>

        <div className="mt-2 divide-y divide-hairline">
          <ActionRow
            title="Destination webhook or SIEM collector"
            description="An address for JSON or CEF incident payloads."
            buttonLabel="Configure"
            onAction={sampleAction}
            disabled={!state.isDemoMode}
            disabledReason={gateReason(state.isDemoMode)}
          />
          <ActionRow
            title="Test connection"
            description="Ping the configured collector and report the HTTP status."
            buttonLabel="Test"
            onAction={sampleAction}
            disabled={!state.isDemoMode}
            disabledReason={gateReason(state.isDemoMode)}
          />
          <ActionRow
            title="Reset API secret"
            description="Existing integrations stop working until they use the new token."
            buttonLabel="Reset"
            onAction={sampleAction}
            disabled={!state.isDemoMode}
            disabledReason={gateReason(state.isDemoMode)}
            buttonVariant="destructive-outline"
          />
        </div>

        <dl className="mt-4 grid grid-cols-1 gap-3 text-label-md tablet:grid-cols-2">
          <div>
            <dt className="text-ink-muted">Health check endpoint</dt>
            <dd className="font-mono text-ink">/health</dd>
          </div>
          <div>
            <dt className="text-ink-muted">Push stream</dt>
            <dd className="text-ink">
              Not connected. The dashboard checks engine health by polling; a push stream is
              planned for a later release.
            </dd>
          </div>
        </dl>

        {notice && (
          <p role="status" className="mt-3 rounded bg-surface-sunken px-3 py-2 text-label-md text-ink-muted">
            {notice}
          </p>
        )}
      </Card>

      <Card as="section">
        <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
          Example: if the sensor cannot be reached
        </h2>
        <div className="mt-2 flex items-start gap-3 rounded border border-threat-stroke bg-threat-fill px-3 py-3">
          <WifiOff className="w-5 h-5 text-threat shrink-0" strokeWidth={1.5} aria-hidden="true" />
          <div>
            <p className="font-display text-headline-sm font-extrabold text-ink">Connection alert</p>
            <p className="text-label-md text-ink">
              We couldn&apos;t reach your network sensor. Check that it&apos;s plugged in, then try
              again.
            </p>
          </div>
        </div>
      </Card>
    </div>
  );
};
