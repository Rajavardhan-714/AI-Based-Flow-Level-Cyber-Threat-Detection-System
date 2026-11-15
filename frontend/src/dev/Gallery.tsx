import { useState } from 'react';
import { Button } from '../components/Button';
import { StatusChip } from '../components/StatusChip';
import { Card } from '../components/Card';
import { StatusHero } from '../components/StatusHero';
import { Gauge } from '../components/Gauge';
import { ActionRow } from '../components/ActionRow';
import { TrafficTable } from '../components/TrafficTable';
import { InfoPopover } from '../components/InfoPopover';
import { AlertSheet } from '../components/AlertSheet';
import { Chart } from '../components/Chart';
import type { TrafficRowData } from '../types';

export default function Gallery() {
  const [sheetOpen, setSheetOpen] = useState(false);
  const [sortCol, setSortCol] = useState<'time' | 'status'>('status');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');

  const sampleRows: TrafficRowData[] = [
    {
      id: 'f-1',
      time: '14:28:10',
      timeIso: '2026-11-10T14:28:10Z',
      sourceDevice: '192.168.1.105',
      destination: '198.51.100.2:80',
      protocol: 'HTTP',
      plainMeaning: 'Unusual traffic detected',
      severity: 'threat',
      glossaryTitle: 'Unusual outbound spike',
      glossaryContent: 'Rapid connection attempts to unlisted destination address.',
    },
    {
      id: 'f-2',
      time: '14:28:05',
      timeIso: '2026-11-10T14:28:05Z',
      sourceDevice: '192.168.1.50',
      destination: '203.0.113.10:8080',
      protocol: 'TCP',
      plainMeaning: 'Suspicious port probe',
      severity: 'suspicious',
    },
    {
      id: 'f-3',
      time: '14:27:58',
      timeIso: '2026-11-10T14:27:58Z',
      sourceDevice: '192.168.1.2',
      destination: '10.0.0.1:443',
      protocol: 'HTTPS',
      plainMeaning: 'Secure web browsing',
      severity: 'safe',
    },
  ];

  return (
    <div className="min-h-screen bg-bg p-8 font-sans space-y-10 max-w-6xl mx-auto">
      <header className="border-b border-hairline pb-4">
        <h1 className="font-display font-extrabold text-headline-md text-ink">
          Sentinel AI — Component Gallery [Dev Only]
        </h1>
        <p className="text-body-md text-ink-muted">
          Visual test harness for all 10 strict design system primitives.
        </p>
      </header>

      {/* 1. StatusHero */}
      <section className="space-y-4">
        <h2 className="font-display font-bold text-headline-sm text-ink">1. StatusHero States</h2>
        <div className="space-y-4">
          <StatusHero
            status="threat"
            headline="1 threat needs your attention"
            subline="Unusual traffic detected from 192.168.1.105."
            actionLabel="Review threat"
            onAction={() => setSheetOpen(true)}
          />
          <StatusHero
            status="suspicious"
            headline="2 items to review"
            subline="New device activity observed."
            actionLabel="Review items"
          />
          <StatusHero
            status="safe"
            headline="Your network looks safe"
            subline="No unusual spikes detected in the last hour."
          />
          <StatusHero
            status="disconnected"
            headline="Can't reach the detection engine"
            subline="Check your local service status and retry."
            onRetry={() => alert('Retry clicked')}
          />
        </div>
      </section>

      {/* 2. StatusChip */}
      <section className="space-y-4">
        <h2 className="font-display font-bold text-headline-sm text-ink">2. StatusChip Primitives</h2>
        <div className="flex gap-4 items-center">
          <StatusChip severity="safe" label="Safe" />
          <StatusChip severity="suspicious" label="Suspicious" />
          <StatusChip severity="threat" label="Threat" />
        </div>
      </section>

      {/* 3. Buttons */}
      <section className="space-y-4">
        <h2 className="font-display font-bold text-headline-sm text-ink">3. Button Variants & States</h2>
        <div className="flex flex-wrap gap-4 items-center">
          <Button variant="primary">Primary Action</Button>
          <Button variant="secondary">Secondary Action</Button>
          <Button variant="destructive-outline">Destructive Outline</Button>
          <Button variant="primary" loading loadingText="Connecting...">Save</Button>
          <Button variant="secondary" disabled disabledReason="Not connected to your network yet">
            Disabled Action
          </Button>
        </div>
      </section>

      {/* 4. Gauge */}
      <section className="space-y-4">
        <h2 className="font-display font-bold text-headline-sm text-ink">4. Response Speed Gauge</h2>
        <div className="flex gap-6 items-center">
          <Card>
            <Gauge valueMs={18} targetMs={50} title="Under SLA" />
          </Card>
          <Card>
            <Gauge valueMs={62} targetMs={50} overSlaText="Exceeds 50ms SLA" title="Over SLA" />
          </Card>
          <Card>
            <Gauge valueMs={null} title="Null / Disconnected" />
          </Card>
        </div>
      </section>

      {/* 5. ActionRow */}
      <section className="space-y-4">
        <h2 className="font-display font-bold text-headline-sm text-ink">5. ActionRow Primitives</h2>
        <Card>
          <ActionRow
            title="Approve new printer connection"
            description="Office printer requested local IP discovery."
            buttonLabel="Approve"
            onAction={() => alert('Approved')}
          />
          <ActionRow
            title="Isolate host 192.168.1.105"
            description="Quarantine device from sending outbound traffic."
            buttonLabel="Isolate host"
            disabled
            disabledReason="Not connected to your network yet"
            buttonVariant="destructive-outline"
            onAction={() => {}}
          />
        </Card>
      </section>

      {/* 6. InfoPopover */}
      <section className="space-y-4">
        <h2 className="font-display font-bold text-headline-sm text-ink">6. InfoPopover</h2>
        <div className="flex gap-4 items-center">
          <span className="text-body-md text-ink">What is UEBA anomaly scoring?</span>
          <InfoPopover
            id="popover-demo"
            triggerAriaLabel="About UEBA anomaly scoring"
            title="User and Entity Behavior Analytics"
            content="Isolation Forest model trained purely on normal baseline traffic to detect outliers."
          />
        </div>
      </section>

      {/* 7. TrafficTable */}
      <section className="space-y-4">
        <h2 className="font-display font-bold text-headline-sm text-ink">7. TrafficTable</h2>
        <TrafficTable
          rows={sampleRows}
          sortColumn={sortCol}
          sortDirection={sortDir}
          onSort={(col) => {
            if (sortCol === col) {
              setSortDir(sortDir === 'asc' ? 'desc' : 'asc');
            } else {
              setSortCol(col);
              setSortDir('desc');
            }
          }}
          onViewRow={(row) => {
            alert(`Inspecting flow: ${row.id}`);
            setSheetOpen(true);
          }}
        />
      </section>

      {/* 8. Chart */}
      <section className="space-y-4">
        <h2 className="font-display font-bold text-headline-sm text-ink">8. Model Health Chart</h2>
        <Chart
          title="Evasion Disguise Hardening"
          caption="Higher line = better at catching disguised attacks."
          primarySeries={[
            { x: 0, y: 99.4 },
            { x: 10, y: 98.1 },
            { x: 20, y: 97.5 },
            { x: 50, y: 94.2 },
          ]}
          baselineSeries={[
            { x: 0, y: 99.1 },
            { x: 10, y: 88.0 },
            { x: 20, y: 79.4 },
            { x: 50, y: 55.1 },
          ]}
          primaryLabel="Hardened model"
          baselineLabel="Original baseline"
          xLabel="Feature Disguise Strength"
          yLabel="Detection Rate (%)"
          xDomain={[0, 50]}
          yDomain={[50, 100]}
          endLabels={{ primary: '94.2%', baseline: '55.1%' }}
        />
      </section>

      {/* 9. AlertSheet */}
      <AlertSheet
        isOpen={sheetOpen}
        onClose={() => setSheetOpen(false)}
        title="Incident Detail: 192.168.1.105"
        footer={
          <Button variant="secondary" onClick={() => setSheetOpen(false)}>
            Close
          </Button>
        }
      >
        <p className="text-body-md text-ink">
          Flagged as a likely threat with risk score 0.88.
        </p>
      </AlertSheet>
    </div>
  );
}
