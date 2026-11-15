import { describe, it, expect, vi } from 'vitest';
import { render, fireEvent } from '@testing-library/react';
import { TrafficTable } from './TrafficTable';
import type { TrafficRowData } from '../types';

const mockRows: TrafficRowData[] = [
  {
    id: 'row-1',
    time: '14:22:01',
    timeIso: '2026-11-10T14:22:01Z',
    sourceDevice: '192.168.1.100',
    destination: '10.0.0.1:443',
    protocol: 'HTTPS',
    plainMeaning: 'Secure web browsing',
    severity: 'safe',
  },
  {
    id: 'row-2',
    time: '14:22:05',
    timeIso: '2026-11-10T14:22:05Z',
    sourceDevice: '192.168.1.105',
    destination: '198.51.100.2:80',
    protocol: 'HTTP',
    plainMeaning: 'Unusual traffic detected',
    severity: 'threat',
    glossaryTitle: 'Unusual traffic',
    glossaryContent: <p>Traffic pattern shows anomalous outbound volume.</p>,
  },
];

describe('TrafficTable component', () => {
  it('renders sortable column headers as buttons with aria-sort', () => {
    const handleSort = vi.fn();
    const { getByText, container } = render(
      <TrafficTable
        rows={mockRows}
        sortColumn="status"
        sortDirection="desc"
        onSort={handleSort}
      />
    );

    const timeTh = container.querySelector('th[aria-sort="none"]');
    const statusTh = container.querySelector('th[aria-sort="descending"]');
    expect(timeTh).not.toBeNull();
    expect(statusTh).not.toBeNull();

    // Click time header button
    const timeBtn = getByText('Time');
    fireEvent.click(timeBtn);
    expect(handleSort).toHaveBeenCalledWith('time');

    // Click status header button
    const statusBtn = getByText('Status');
    fireEvent.click(statusBtn);
    expect(handleSort).toHaveBeenCalledWith('status');
  });

  it('triggers onViewRow when View button is clicked', () => {
    const handleView = vi.fn();
    const { getAllByText } = render(
      <TrafficTable
        rows={mockRows}
        sortColumn="time"
        sortDirection="desc"
        onSort={() => {}}
        onViewRow={handleView}
        viewButtonLabel="Inspect"
      />
    );

    const viewBtns = getAllByText('Inspect');
    expect(viewBtns.length).toBe(2);
    fireEvent.click(viewBtns[0]);
    expect(handleView).toHaveBeenCalledWith(mockRows[0]);
  });

  it('renders rows in Threat, then Suspicious, then Safe order when sorted by status descending', () => {
    const sortedRows: TrafficRowData[] = [
      {
        id: 'row-threat',
        time: '14:22:05',
        timeIso: '2026-11-10T14:22:05Z',
        sourceDevice: '192.168.1.105',
        destination: '198.51.100.2:80',
        protocol: 'HTTP',
        plainMeaning: 'Attack payload detected',
        severity: 'threat',
      },
      {
        id: 'row-suspicious',
        time: '14:22:03',
        timeIso: '2026-11-10T14:22:03Z',
        sourceDevice: '192.168.1.102',
        destination: '10.0.0.5:8080',
        protocol: 'TCP',
        plainMeaning: 'Port scan probing',
        severity: 'suspicious',
      },
      {
        id: 'row-safe',
        time: '14:22:01',
        timeIso: '2026-11-10T14:22:01Z',
        sourceDevice: '192.168.1.100',
        destination: '10.0.0.1:443',
        protocol: 'HTTPS',
        plainMeaning: 'Secure web browsing',
        severity: 'safe',
      },
    ];

    const { container } = render(
      <TrafficTable
        rows={sortedRows}
        sortColumn="status"
        sortDirection="desc"
        onSort={() => {}}
      />
    );

    const trElements = container.querySelectorAll('tbody tr');
    expect(trElements.length).toBe(3);
    expect(trElements[0].getAttribute('data-row-id')).toBe('row-threat');
    expect(trElements[1].getAttribute('data-row-id')).toBe('row-suspicious');
    expect(trElements[2].getAttribute('data-row-id')).toBe('row-safe');

    // Confirm text content order
    expect(trElements[0].textContent).toContain('Threat');
    expect(trElements[1].textContent).toContain('Suspicious');
    expect(trElements[2].textContent).toContain('Safe');
  });

  it('reflects active sort column and direction via aria-sort', () => {
    const { container, rerender } = render(
      <TrafficTable
        rows={mockRows}
        sortColumn="status"
        sortDirection="desc"
        onSort={() => {}}
      />
    );

    const ths = container.querySelectorAll('thead th');
    const timeTh = ths[0];
    const statusTh = ths[5];

    expect(statusTh.getAttribute('aria-sort')).toBe('descending');
    expect(timeTh.getAttribute('aria-sort')).toBe('none');

    // Rerender with time ascending
    rerender(
      <TrafficTable
        rows={mockRows}
        sortColumn="time"
        sortDirection="asc"
        onSort={() => {}}
      />
    );

    expect(timeTh.getAttribute('aria-sort')).toBe('ascending');
    expect(statusTh.getAttribute('aria-sort')).toBe('none');
  });

  it('has sort buttons only on Time and Status column headers', () => {
    const { container } = render(
      <TrafficTable
        rows={mockRows}
        sortColumn="time"
        sortDirection="desc"
        onSort={() => {}}
      />
    );

    const headerButtons = container.querySelectorAll('thead th button');
    expect(headerButtons.length).toBe(2);

    const buttonTexts = Array.from(headerButtons).map((btn) => btn.textContent?.trim());
    expect(buttonTexts).toEqual(['Time', 'Status']);

    const allThs = container.querySelectorAll('thead th');
    expect(allThs.length).toBe(7);

    // Source (1), Destination (2), Protocol (3), Plain meaning (4), Action (6) must NOT have button
    expect(allThs[1].querySelector('button')).toBeNull();
    expect(allThs[2].querySelector('button')).toBeNull();
    expect(allThs[3].querySelector('button')).toBeNull();
    expect(allThs[4].querySelector('button')).toBeNull();
    expect(allThs[6].querySelector('button')).toBeNull();
  });
});
