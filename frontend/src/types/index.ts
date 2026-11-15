import type React from 'react';

/**
 * Three-tier severity level across Sentinel AI.
 * Order: threat > suspicious > safe.
 */
export type Severity = 'safe' | 'suspicious' | 'threat';

/**
 * Status hero state follows the worst active alert or telemetry connection state.
 */
export type HeroStatus = 'safe' | 'suspicious' | 'threat' | 'disconnected' | 'loading';

/**
 * Button visual variants matching DESIGN.md.
 */
export type ButtonVariant = 'primary' | 'secondary' | 'destructive-outline';

/**
 * Data model for a single row in the TrafficTable.
 */
export interface TrafficRowData {
  id: string;
  time: string;
  timeIso: string;
  sourceDevice: string;
  destination: string;
  protocol: string;
  plainMeaning: string;
  severity: Severity;
  glossaryTitle?: string;
  glossaryContent?: React.ReactNode;
}

/**
 * Generic 2D coordinate for SVG chart series.
 */
export interface DataPoint {
  x: number;
  y: number;
}

