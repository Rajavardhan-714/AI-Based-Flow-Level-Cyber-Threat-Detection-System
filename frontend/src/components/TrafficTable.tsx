import React from 'react';
import { ArrowUpDown, ArrowUp, ArrowDown } from 'lucide-react';
import { StatusChip } from './StatusChip';
import { InfoPopover } from './InfoPopover';
import { Button } from './Button';
import type { TrafficRowData } from '../types';

export interface TrafficTableHeaders {
  time: string;
  source: string;
  destination: string;
  protocol: string;
  plainMeaning: string;
  status: string;
  action: string;
}

export interface TrafficTableProps {
  rows: TrafficRowData[];
  sortColumn: 'time' | 'status';
  sortDirection: 'asc' | 'desc';
  onSort: (column: 'time' | 'status') => void;
  onViewRow?: (row: TrafficRowData) => void;
  viewButtonLabel?: string;
  emptyText?: string;
  headers?: TrafficTableHeaders;
  className?: string;
}

export const TrafficTable: React.FC<TrafficTableProps> = ({
  rows,
  sortColumn,
  sortDirection,
  onSort,
  onViewRow,
  viewButtonLabel = 'View',
  emptyText = 'No traffic recorded.',
  headers = {
    time: 'Time',
    source: 'Source device',
    destination: 'Destination',
    protocol: 'Protocol',
    plainMeaning: 'Plain meaning',
    status: 'Status',
    action: 'Action',
  },
  className = '',
}) => {
  const renderSortIcon = (column: 'time' | 'status') => {
    if (sortColumn !== column) {
      return <ArrowUpDown className="w-3.5 h-3.5 text-ink-muted opacity-60" strokeWidth={1.5} aria-hidden="true" />;
    }
    return sortDirection === 'asc' ? (
      <ArrowUp className="w-3.5 h-3.5 text-ink" strokeWidth={1.5} aria-hidden="true" />
    ) : (
      <ArrowDown className="w-3.5 h-3.5 text-ink" strokeWidth={1.5} aria-hidden="true" />
    );
  };

  const getAriaSort = (column: 'time' | 'status') => {
    if (sortColumn !== column) return 'none';
    return sortDirection === 'asc' ? 'ascending' : 'descending';
  };

  return (
    <div className={`w-full overflow-x-auto rounded border border-hairline bg-surface ${className}`}>
      <table className="w-full min-w-[720px] text-left border-collapse font-sans text-body-md">
        <thead>
          <tr className="border-b border-hairline bg-surface-tray text-label-sm font-semibold text-ink-muted">
            {/* Time (sortable) */}
            <th scope="col" aria-sort={getAriaSort('time')} className="py-3 px-4">
              <button
                type="button"
                onClick={() => onSort('time')}
                className="inline-flex items-center gap-1.5 min-h-[36px] py-1 text-left text-ink hover:text-accent font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring rounded select-none"
              >
                <span>{headers.time}</span>
                {renderSortIcon('time')}
              </button>
            </th>

            {/* Source device */}
            <th scope="col" className="py-3 px-4 text-ink-muted font-semibold">
              {headers.source}
            </th>

            {/* Destination */}
            <th scope="col" className="py-3 px-4 text-ink-muted font-semibold">
              {headers.destination}
            </th>

            {/* Protocol */}
            <th scope="col" className="py-3 px-4 text-ink-muted font-semibold">
              {headers.protocol}
            </th>

            {/* Plain meaning */}
            <th scope="col" className="py-3 px-4 text-ink-muted font-semibold">
              {headers.plainMeaning}
            </th>

            {/* Status (sortable) */}
            <th scope="col" aria-sort={getAriaSort('status')} className="py-3 px-4">
              <button
                type="button"
                onClick={() => onSort('status')}
                className="inline-flex items-center gap-1.5 min-h-[36px] py-1 text-left text-ink hover:text-accent font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring rounded select-none"
              >
                <span>{headers.status}</span>
                {renderSortIcon('status')}
              </button>
            </th>

            {/* Action */}
            <th scope="col" className="py-3 px-4 text-right text-ink-muted font-semibold">
              <span className="sr-only">{headers.action}</span>
            </th>
          </tr>
        </thead>

        <tbody className="divide-y divide-hairline">
          {rows.length === 0 ? (
            <tr>
              <td colSpan={7} className="py-8 px-4 text-center text-ink-muted">
                {emptyText}
              </td>
            </tr>
          ) : (
            rows.map((row) => {
              const isThreat = row.severity === 'threat';
              return (
                <tr
                  key={row.id}
                  className={`transition-colors duration-fast ${
                    isThreat ? 'bg-threat-row-tint hover:bg-threat-fill' : 'hover:bg-surface-tray'
                  }`}
                  data-row-id={row.id}
                >
                  {/* Time */}
                  <td className="py-3.5 px-4 font-mono text-data text-ink whitespace-nowrap">
                    {row.time}
                  </td>

                  {/* Source */}
                  <td className="py-3.5 px-4 font-mono text-data text-ink whitespace-nowrap">
                    {row.sourceDevice}
                  </td>

                  {/* Destination */}
                  <td className="py-3.5 px-4 font-mono text-data text-ink whitespace-nowrap">
                    {row.destination}
                  </td>

                  {/* Protocol */}
                  <td className="py-3.5 px-4 whitespace-nowrap">
                    <span className="inline-block px-2 py-0.5 rounded bg-surface-sunken font-mono text-label-sm text-ink-muted">
                      {row.protocol}
                    </span>
                  </td>

                  {/* Plain meaning & optional InfoPopover */}
                  <td className="py-3.5 px-4 text-body-md text-ink">
                    <div className="inline-flex items-center gap-1.5">
                      <span>{row.plainMeaning}</span>
                      {row.glossaryContent && (
                        <InfoPopover
                          id={`glossary-${row.id}`}
                          triggerAriaLabel={`Glossary for ${row.plainMeaning}`}
                          title={row.glossaryTitle || row.plainMeaning}
                          content={row.glossaryContent}
                        />
                      )}
                    </div>
                  </td>

                  {/* Status */}
                  <td className="py-3.5 px-4 whitespace-nowrap">
                    <StatusChip
                      severity={row.severity}
                      label={
                        row.severity === 'safe'
                          ? 'Safe'
                          : row.severity === 'suspicious'
                          ? 'Suspicious'
                          : 'Threat'
                      }
                    />
                  </td>

                  {/* Row View Action */}
                  <td className="py-3.5 px-4 text-right whitespace-nowrap">
                    {onViewRow && (
                      <Button
                        variant="secondary"
                        onClick={() => onViewRow(row)}
                        className="py-1 px-3 text-label-md min-h-[36px]"
                        aria-label={`${viewButtonLabel} flow ${row.id}`}
                      >
                        {viewButtonLabel}
                      </Button>
                    )}
                  </td>
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
};
