import React from 'react';
import { Activity, Bell, HeartPulse, Plug, Radio } from 'lucide-react';
import { useTelemetry } from '../context/TelemetryContext';
import { routeHref, type Route, type RouteScreen } from '../router';
import { formatEngineStatus, REPLAY_BADGE_TEXT } from '../services/formatters';
import { Button } from './Button';

export interface AppShellProps {
  route: Route;
  navigate: (route: Route) => void;
  children: React.ReactNode;
}

interface NavEntry {
  screen: Exclude<RouteScreen, 'alert-detail'>;
  label: string;
  icon: React.ReactNode;
}

const NAV: NavEntry[] = [
  { screen: 'monitor', label: 'Monitor', icon: <Activity className="w-5 h-5" strokeWidth={1.5} aria-hidden="true" /> },
  { screen: 'alerts', label: 'Alerts', icon: <Bell className="w-5 h-5" strokeWidth={1.5} aria-hidden="true" /> },
  { screen: 'health', label: 'Health', icon: <HeartPulse className="w-5 h-5" strokeWidth={1.5} aria-hidden="true" /> },
  { screen: 'connect', label: 'Connect', icon: <Plug className="w-5 h-5" strokeWidth={1.5} aria-hidden="true" /> },
];

function isActive(route: Route, screen: NavEntry['screen']): boolean {
  if (route.screen === screen) return true;
  return screen === 'alerts' && route.screen === 'alert-detail';
}

function bottomLinkClass(active: boolean): string {
  const state = active ? 'text-accent font-semibold' : 'text-ink-muted';
  return [
    'flex flex-col items-center justify-center gap-1 min-h-[44px] px-2 py-1 text-label-sm',
    'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2',
    state,
  ].join(' ');
}

function topLinkClass(active: boolean): string {
  const state = active
    ? 'bg-accent-soft text-accent font-semibold'
    : 'text-ink-muted hover:text-ink';
  return [
    'inline-flex items-center gap-2 min-h-[44px] px-3 rounded text-body-md',
    'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2',
    state,
  ].join(' ');
}

function sideLinkClass(active: boolean): string {
  const state = active
    ? 'bg-accent-soft text-accent font-semibold'
    : 'text-ink-muted hover:bg-surface-tray hover:text-ink';
  return [
    'inline-flex items-center gap-3 min-h-[44px] px-3 rounded text-body-md',
    'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus-ring focus-visible:ring-offset-2',
    state,
  ].join(' ');
}

export const AppShell: React.FC<AppShellProps> = ({ route, navigate, children }) => {
  const { state, toggleDemoMode } = useTelemetry();

  const engineText = formatEngineStatus(state.connection, state.disconnectedReason);
  const dotClass =
    state.connection === 'connected'
      ? 'bg-safe'
      : state.connection === 'loading'
      ? 'bg-ink-muted'
      : state.disconnectedReason === 'degraded'
      ? 'bg-suspicious'
      : 'bg-threat';

  const navLink = (entry: NavEntry, variant: 'sidebar' | 'top' | 'bottom') => {
    const active = isActive(route, entry.screen);
    const href = routeHref({ screen: entry.screen });

    if (variant === 'bottom') {
      return (
        <a
          key={entry.screen}
          href={href}
          onClick={(event) => {
            event.preventDefault();
            navigate({ screen: entry.screen });
          }}
          aria-current={active ? 'page' : undefined}
          className={bottomLinkClass(active)}
        >
          {entry.icon}
          <span>{entry.label}</span>
        </a>
      );
    }

    if (variant === 'top') {
      return (
        <a
          key={entry.screen}
          href={href}
          onClick={(event) => {
            event.preventDefault();
            navigate({ screen: entry.screen });
          }}
          aria-current={active ? 'page' : undefined}
          className={topLinkClass(active)}
        >
          {entry.icon}
          <span>{entry.label}</span>
        </a>
      );
    }

    return (
      <a
        key={entry.screen}
        href={href}
        onClick={(event) => {
          event.preventDefault();
          navigate({ screen: entry.screen });
        }}
        aria-current={active ? 'page' : undefined}
        className={sideLinkClass(active)}
      >
        {entry.icon}
        <span>{entry.label}</span>
      </a>
    );
  };

  return (
    <div className="min-h-screen bg-bg font-sans">
      <a
        href="#main-content"
        className="sr-only focus-visible:not-sr-only focus-visible:absolute focus-visible:left-2 focus-visible:top-2 focus-visible:z-50 focus-visible:rounded focus-visible:bg-surface focus-visible:px-4 focus-visible:py-2 focus-visible:text-ink focus-visible:ring-2 focus-visible:ring-focus-ring"
      >
        Skip to main content
      </a>

      <header className="sticky top-0 z-40 border-b border-hairline bg-surface-glass">
        <div className="flex items-center justify-between gap-3 px-4 py-3 tablet:px-6">
          <div className="flex items-center gap-3">
            <span className="inline-flex h-9 w-9 items-center justify-center rounded bg-accent-soft text-accent">
              <Radio className="w-5 h-5" strokeWidth={1.5} aria-hidden="true" />
            </span>
            <div className="leading-tight">
              <p className="font-display text-headline-sm font-extrabold text-ink tracking-tight">
                Sentinel AI
              </p>
              <p className="text-label-sm text-ink-muted tracking-wide">SECURITY SUITE</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="hidden tablet:inline-flex items-center gap-2 rounded-full border border-hairline bg-surface px-3 py-1.5 text-label-md text-ink-muted">
              <span className={`h-2 w-2 rounded-full ${dotClass}`} aria-hidden="true" />
              {engineText}
            </span>
            {state.isDemoMode && (
              <span className="rounded-full bg-suspicious-fill px-2.5 py-1 text-label-sm font-semibold text-suspicious-text">
                sample data
              </span>
            )}
            <Button
              variant={state.isDemoMode ? 'primary' : 'secondary'}
              onClick={() => toggleDemoMode(!state.isDemoMode)}
              className="min-h-[36px] px-3 py-1 text-label-md"
              aria-pressed={state.isDemoMode}
            >
              {state.isDemoMode ? 'Demo Mode: On' : 'Demo Mode: Off'}
            </Button>
          </div>
        </div>

        <nav className="hidden tablet:flex desktop:hidden items-center gap-2 border-t border-hairline px-4 py-1.5">
          {NAV.map((entry) => navLink(entry, 'top'))}
        </nav>

        {state.isReplaying && (
          <div className="border-t border-hairline bg-surface-sunken px-4 py-1.5 text-label-sm text-ink-muted">
            {REPLAY_BADGE_TEXT}
          </div>
        )}
      </header>

      <div className="desktop:flex desktop:items-start">
        <aside className="hidden desktop:flex w-56 shrink-0 flex-col gap-1 border-r border-hairline px-3 py-6 min-h-screen">
          <p className="px-3 pb-2 text-label-sm uppercase tracking-wide text-ink-muted">Navigate</p>
          {NAV.map((entry) => navLink(entry, 'sidebar'))}
        </aside>

        <main
          id="main-content"
          className="w-full min-w-0 flex-1 px-4 py-6 pb-24 tablet:px-6 tablet:py-8 tablet:pb-8 desktop:px-8"
        >
          {children}
        </main>
      </div>

      <nav className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-4 border-t border-hairline bg-surface-glass tablet:hidden">
        {NAV.map((entry) => navLink(entry, 'bottom'))}
      </nav>
    </div>
  );
};
