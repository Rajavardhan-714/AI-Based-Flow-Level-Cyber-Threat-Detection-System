import React, { useEffect, useState } from 'react';
import { CheckCircle2, Copy, Download, Plug, RefreshCw, Server, WifiOff } from 'lucide-react';
import { useTelemetry } from '../context/TelemetryContext';
import { displayAlerts } from '../demo/canonical';
import { SAMPLE_ACTION_NOTE, gateReason } from '../services/actions';
import {
  configureCollector,
  getOperatorToken,
  rotateCollectorSecret,
  setOperatorToken,
  testCollectorConnection,
} from '../services/api';
import { downloadTrainingCsv } from '../services/captureExport';
import {
  buildExportPayload,
  copyText,
  type ExportFormat,
} from '../services/exportPayload';
import { formatStreamChip } from '../services/formatters';
import { alertToRowTime, formatUptime } from '../services/viewModels';
import { CANONICAL_LABEL_CATEGORIES } from '../types';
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
  const { state, refreshCaptureStatus } = useTelemetry();
  const [format, setFormat] = useState<ExportFormat>('json');
  const [copyState, setCopyState] = useState<CopyState>('idle');
  const [notice, setNotice] = useState<string | null>(null);
  const [actionPending, setActionPending] = useState(false);
  const [showCollectorForm, setShowCollectorForm] = useState(false);
  const [collectorUrl, setCollectorUrl] = useState('');
  const [collectorFormat, setCollectorFormat] = useState<'json' | 'cef'>('json');
  const [operatorToken, setOperatorTokenInput] = useState(() => getOperatorToken() ?? '');
  const [downloadingCsv, setDownloadingCsv] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const [exportSuccess, setExportSuccess] = useState<string | null>(null);

  const canRunLiveAction = state.connection === 'connected' && !state.isDemoMode;
  const actionEnabled = state.isDemoMode || canRunLiveAction;

  useEffect(() => {
    if (refreshCaptureStatus) {
      void refreshCaptureStatus();
    }
  }, [refreshCaptureStatus]);

  const captureStatus = state.captureStatus ?? null;
  const captureStatusError = state.captureStatusError ?? null;
  const isSimulatedSession = state.isDemoMode || state.isReplaying;
  const exportDisabledReason = isSimulatedSession
    ? 'Demo and replay traffic cannot be exported as training data. Switch to a live capture session with confirmed labels.'
    : !captureStatus
      ? captureStatusError
        ? `Capture status unavailable: ${captureStatusError} If the service requires an operator token, enter it below.`
        : 'Capture status unavailable. Connect to the Sentinel service to check export readiness.'
      : captureStatus.eligible_labeled === 0
        ? 'No confirmed live labels yet. Triage at least one live alert before exporting training data.'
        : undefined;
  const canExportCsv = !exportDisabledReason && !downloadingCsv;

  const handleDownloadCsv = async () => {
    setDownloadingCsv(true);
    setExportError(null);
    setExportSuccess(null);
    try {
      const filename = await downloadTrainingCsv();
      setExportSuccess(`Downloaded ${filename}`);
    } catch (err: unknown) {
      const detail = err instanceof Error ? err.message : 'Download failed';
      setExportError(
        `Could not download training CSV: ${detail}. Check that confirmed live labels exist and retry.`
      );
    } finally {
      setDownloadingCsv(false);
    }
  };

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

  const handleConfigureAction = () => {
    if (state.isDemoMode) {
      sampleAction();
      return;
    }
    setShowCollectorForm((prev) => !prev);
  };

  const handleCollectorSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!canRunLiveAction) return;
    setActionPending(true);
    try {
      const result = await configureCollector({
        destination_url: collectorUrl.trim(),
        format: collectorFormat,
      });
      setNotice(
        `Collector configured (${result.format.toUpperCase()}): ${result.destination_url}.`
      );
      setShowCollectorForm(false);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Failed to configure collector.');
    } finally {
      setActionPending(false);
    }
  };

  const handleTestConnection = async () => {
    if (state.isDemoMode) {
      sampleAction();
      return;
    }
    if (!canRunLiveAction) return;
    setActionPending(true);
    try {
      const result = await testCollectorConnection();
      setNotice(
        result.ok
          ? `Collector test succeeded (${result.status_code ?? 'OK'}): ${result.detail ?? ''}`
          : `Collector test failed: ${result.detail ?? result.status}`
      );
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Collector test failed.');
    } finally {
      setActionPending(false);
    }
  };

  const handleResetSecret = async () => {
    if (state.isDemoMode) {
      sampleAction();
      return;
    }
    if (!canRunLiveAction) return;
    setActionPending(true);
    try {
      const result = await rotateCollectorSecret();
      setNotice(
        `API secret rotated (${result.secret_preview}) by ${result.operator_id}.`
      );
    } catch (err) {
      setNotice(err instanceof Error ? err.message : 'Failed to rotate API secret.');
    } finally {
      setActionPending(false);
    }
  };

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
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
              Training capture &amp; export
            </h2>
            <p className="text-label-md text-ink-muted">
              Confirmed operator-labeled live captures ready for canonical CSV training export.
            </p>
          </div>
          {isSimulatedSession && (
            <span className="rounded-full border border-hairline bg-surface-sunken px-2.5 py-1 text-label-sm text-ink-muted">
              {state.isReplaying ? 'replay · excluded from export' : 'demo · excluded from export'}
            </span>
          )}
        </div>

        {captureStatus ? (
          <>
            <dl className="mt-4 grid grid-cols-2 gap-3 text-label-md tablet:grid-cols-5">
              <div>
                <dt className="text-ink-muted">Captured</dt>
                <dd className="font-mono text-ink">{captureStatus.captured}</dd>
              </div>
              <div>
                <dt className="text-ink-muted">Labeled</dt>
                <dd className="font-mono text-ink">{captureStatus.labeled}</dd>
              </div>
              <div>
                <dt className="text-ink-muted">Unlabeled</dt>
                <dd className="font-mono text-ink">{captureStatus.unlabeled}</dd>
              </div>
              <div>
                <dt className="text-ink-muted">Eligible labeled</dt>
                <dd className="font-mono text-ink font-semibold">{captureStatus.eligible_labeled}</dd>
              </div>
              <div>
                <dt className="text-ink-muted">Excluded (demo / replay)</dt>
                <dd className="font-mono text-ink">
                  {captureStatus.excluded.demo} / {captureStatus.excluded.replay}
                </dd>
              </div>
            </dl>

            <div className="mt-4 grid grid-cols-2 gap-2 rounded bg-surface-sunken p-3 text-label-sm tablet:grid-cols-4">
              {CANONICAL_LABEL_CATEGORIES.map((cat) => (
                <div key={cat} className="flex items-center justify-between gap-2">
                  <span className="text-ink-muted">{cat}</span>
                  <span className="font-mono text-ink">{captureStatus.per_category[cat] ?? 0}</span>
                </div>
              ))}
            </div>
          </>
        ) : (
          <p className="mt-3 rounded bg-surface-sunken px-3 py-2 font-mono text-label-md text-ink-muted">
            0 captured · 0 labeled · 0 eligible for export
          </p>
        )}

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button
            variant="primary"
            disabled={!canExportCsv}
            disabledReason={exportDisabledReason}
            onClick={() => {
              void handleDownloadCsv();
            }}
            icon={<Download className="w-4 h-4" strokeWidth={1.5} />}
          >
            {downloadingCsv ? 'Exporting...' : 'Training export (CSV)'}
          </Button>
          {refreshCaptureStatus && (
            <Button
              variant="secondary"
              onClick={() => {
                void refreshCaptureStatus();
              }}
              icon={<RefreshCw className="w-4 h-4" strokeWidth={1.5} />}
            >
              Refresh counts
            </Button>
          )}
        </div>

        <div className="mt-4 rounded border border-hairline bg-surface-sunken p-3">
          <label
            htmlFor="operator-token-input"
            className="block text-label-md font-medium text-ink"
          >
            Operator access token
          </label>
          <input
            id="operator-token-input"
            type="password"
            autoComplete="off"
            placeholder="X-Operator-Token"
            value={operatorToken}
            onChange={(e) => {
              setOperatorTokenInput(e.target.value);
              setOperatorToken(e.target.value);
            }}
            className="mt-1 w-full min-h-[44px] rounded border border-hairline bg-surface px-3 text-body-md text-ink"
          />
          <p className="mt-1 text-label-sm text-ink-muted">
            Required when the service sets OPERATOR_API_TOKENS. Stored for this browser session and
            sent with capture, label, export, and action requests.
          </p>
        </div>

        {exportDisabledReason && (
          <p className="mt-2 text-label-md text-ink-muted" data-testid="export-disabled-reason">
            {exportDisabledReason}
          </p>
        )}
        {exportSuccess && (
          <p role="status" className="mt-2 text-label-md text-safe-text">
            {exportSuccess}
          </p>
        )}
        {exportError && (
          <p
            role="alert"
            className="mt-2 rounded border border-threat-stroke bg-threat-fill px-3 py-2 text-label-md text-threat-text"
          >
            {exportError}
          </p>
        )}
      </Card>

      <Card as="section">
        <h2 className="font-display text-headline-sm font-extrabold tracking-tight text-ink">
          Delivery and endpoint
        </h2>

        <div className="mt-2 divide-y divide-hairline">
          <ActionRow
            title="Destination webhook or SIEM collector"
            description="An address for JSON or CEF incident payloads."
            buttonLabel="Configure"
            onAction={handleConfigureAction}
            disabled={!actionEnabled || actionPending}
            disabledReason={gateReason(actionEnabled)}
          />
          <ActionRow
            title="Test connection"
            description="Ping the configured collector and report the HTTP status."
            buttonLabel="Test"
            onAction={() => {
              void handleTestConnection();
            }}
            disabled={!actionEnabled || actionPending}
            disabledReason={gateReason(actionEnabled)}
          />
          <ActionRow
            title="Reset API secret"
            description="Existing integrations stop working until they use the new token."
            buttonLabel="Reset"
            onAction={() => {
              void handleResetSecret();
            }}
            disabled={!actionEnabled || actionPending}
            disabledReason={gateReason(actionEnabled)}
            buttonVariant="destructive-outline"
          />
        </div>

        {showCollectorForm && canRunLiveAction && (
          <form
            onSubmit={(e) => {
              void handleCollectorSubmit(e);
            }}
            className="mt-3 flex flex-col gap-3 rounded bg-surface-sunken p-3"
          >
            <div className="flex flex-col gap-1">
              <label htmlFor="collector-url-input" className="text-label-md font-medium text-ink">
                Collector URL
              </label>
              <input
                id="collector-url-input"
                type="url"
                required
                placeholder="https://siem.example.internal/ingest"
                value={collectorUrl}
                onChange={(e) => setCollectorUrl(e.target.value)}
                className="rounded border border-hairline bg-surface px-3 py-1.5 text-body-md text-ink"
              />
            </div>

            <div className="flex flex-wrap items-end gap-3">
              <div className="flex flex-col gap-1">
                <label htmlFor="collector-format-select" className="text-label-md font-medium text-ink">
                  Payload format
                </label>
                <select
                  id="collector-format-select"
                  value={collectorFormat}
                  onChange={(e) => setCollectorFormat(e.target.value as 'json' | 'cef')}
                  className="rounded border border-hairline bg-surface px-3 py-1.5 text-body-md text-ink"
                >
                  <option value="json">JSON</option>
                  <option value="cef">CEF</option>
                </select>
              </div>

              <Button type="submit" variant="primary" disabled={actionPending || !collectorUrl.trim()}>
                Save collector
              </Button>
            </div>
          </form>
        )}

        <dl className="mt-4 grid grid-cols-1 gap-3 text-label-md tablet:grid-cols-2">
          <div>
            <dt className="text-ink-muted">Health check endpoint</dt>
            <dd className="font-mono text-ink">/health</dd>
          </div>
          <div>
            <dt className="text-ink-muted">Push stream</dt>
            <dd className="text-ink">
              {state.connection === 'connected' && !state.isDemoMode
                ? 'Active via WebSocket /stream (with automatic health-polling fallback).'
                : 'Not connected. Using engine health polling until connected to the live service.'}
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
