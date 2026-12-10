import React, { useEffect, useState } from 'react';
import { CheckCircle2, Tag } from 'lucide-react';
import { useTelemetry } from '../context/TelemetryContext';
import {
  CANONICAL_LABEL_CATEGORIES,
  type Alert,
  type LabelCategory,
} from '../types';
import { Button } from './Button';

export interface AlertTriagePanelProps {
  alert: Alert;
}

export const AlertTriagePanel: React.FC<AlertTriagePanelProps> = ({ alert }) => {
  const { state, submitAlertVerdict } = useTelemetry();
  const existingVerdict = state.alertVerdicts?.[alert.alert_id] ?? null;

  const [category, setCategory] = useState<LabelCategory>(
    existingVerdict?.label_multiclass ?? 'Benign'
  );
  const [operatorNote, setOperatorNote] = useState<string>(
    existingVerdict?.operator_note ?? ''
  );
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // The panel can be reused across alert routes, so re-sync the form whenever the
  // selected alert (or its stored verdict) changes instead of keeping stale input.
  useEffect(() => {
    setCategory(existingVerdict?.label_multiclass ?? 'Benign');
    setOperatorNote(existingVerdict?.operator_note ?? '');
    setErrorMsg(null);
  }, [alert.alert_id, existingVerdict]);

  const flowIds = Array.from(new Set(alert.flows.map((f) => f.flow_id).filter(Boolean)));
  const hasSampleFlow = alert.flows.some((f) => f.isSample);
  const isExcludedTraffic = state.isDemoMode || state.isReplaying || hasSampleFlow;

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!submitAlertVerdict || flowIds.length === 0) return;

    setSubmitting(true);
    setErrorMsg(null);
    try {
      await submitAlertVerdict(
        alert.alert_id,
        flowIds,
        category,
        operatorNote.trim() ? operatorNote.trim() : undefined
      );
    } catch (err: unknown) {
      const detail = err instanceof Error ? err.message : 'Request failed';
      setErrorMsg(`Could not save verdict: ${detail}. No changes were saved.`);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mt-4 rounded border border-hairline bg-surface-sunken p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Tag className="w-4 h-4 text-ink-muted" strokeWidth={1.5} aria-hidden="true" />
          <span className="text-label-md font-semibold text-ink">Operator triage</span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {isExcludedTraffic && (
            <span className="rounded-full bg-surface px-2.5 py-1 text-label-sm text-ink-muted border border-hairline">
              {state.isReplaying ? 'replay · excluded from export' : 'demo · excluded from export'}
            </span>
          )}
          {existingVerdict && (
            <span
              data-testid={`labeled-badge-${alert.alert_id}`}
              className="inline-flex items-center gap-1 rounded-full border border-safe-stroke bg-safe-fill px-2.5 py-1 text-label-sm text-safe-text"
            >
              <CheckCircle2 className="w-3.5 h-3.5" strokeWidth={1.5} aria-hidden="true" />
              Labeled: {existingVerdict.label_multiclass}
            </span>
          )}
        </div>
      </div>

      <form onSubmit={handleSubmit} className="mt-3 space-y-3">
        <div className="grid grid-cols-1 gap-3 tablet:grid-cols-2">
          <div>
            <label
              htmlFor={`triage-category-${alert.alert_id}`}
              className="block text-label-sm text-ink-muted"
            >
              Verdict category
            </label>
            <select
              id={`triage-category-${alert.alert_id}`}
              value={category}
              onChange={(e) => setCategory(e.target.value as LabelCategory)}
              className="mt-1 w-full min-h-[44px] rounded border border-hairline bg-surface px-3 text-label-md text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2"
            >
              {CANONICAL_LABEL_CATEGORIES.map((cat) => (
                <option key={cat} value={cat}>
                  {cat === 'Benign' ? 'Benign (0)' : `${cat} (Attack)`}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor={`triage-note-${alert.alert_id}`}
              className="block text-label-sm text-ink-muted"
            >
              Operator note (optional)
            </label>
            <input
              id={`triage-note-${alert.alert_id}`}
              type="text"
              value={operatorNote}
              onChange={(e) => setOperatorNote(e.target.value)}
              placeholder="e.g. Verified host scan"
              maxLength={2048}
              className="mt-1 w-full min-h-[44px] rounded border border-hairline bg-surface px-3 text-label-md text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-mono text-label-sm text-ink-muted">
            {flowIds.length} contributing flow{flowIds.length === 1 ? '' : 's'}
          </span>
          <Button
            type="submit"
            variant="primary"
            disabled={submitting || !submitAlertVerdict || flowIds.length === 0}
          >
            {submitting ? 'Saving...' : 'Save verdict'}
          </Button>
        </div>

        {errorMsg && (
          <p
            role="alert"
            className="rounded border border-threat-stroke bg-threat-fill px-3 py-2 text-label-md text-threat-text"
          >
            {errorMsg}
          </p>
        )}
      </form>
    </div>
  );
};
