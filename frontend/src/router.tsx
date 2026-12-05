import { useCallback, useEffect, useState } from 'react';

/**
 * Dependency-free hash router.
 *
 * Routes:
 *   #/monitor            Live Monitor (default)
 *   #/alerts             Alerts inbox
 *   #/alerts/:id         Alert detail
 *   #/health             Model health
 *   #/connect            Connect & export
 *
 * Unknown paths fall back to the Live Monitor so a stale link never dead-ends.
 */

export type RouteScreen = 'monitor' | 'alerts' | 'alert-detail' | 'health' | 'connect';

export interface Route {
  screen: RouteScreen;
  alertId?: string;
}

const DEFAULT_ROUTE: Route = { screen: 'monitor' };

export function parseRoute(hash: string): Route {
  const raw = hash
    .replace(/^#/, '')
    .replace(/^\/+/, '')
    .replace(/\/+$/, '');

  if (!raw) return { ...DEFAULT_ROUTE };

  const segments = raw.split('/');
  const head = segments[0];
  const tail = segments[1];

  switch (head) {
    case 'alerts':
      if (tail) {
        return { screen: 'alert-detail', alertId: decodeURIComponent(tail) };
      }
      return { screen: 'alerts' };
    case 'health':
      return { screen: 'health' };
    case 'connect':
      return { screen: 'connect' };
    case 'monitor':
    default:
      return { ...DEFAULT_ROUTE };
  }
}

export function routeHref(route: Route): string {
  switch (route.screen) {
    case 'alerts':
      return '#/alerts';
    case 'alert-detail':
      return `#/alerts/${encodeURIComponent(route.alertId ?? '')}`;
    case 'health':
      return '#/health';
    case 'connect':
      return '#/connect';
    case 'monitor':
    default:
      return '#/monitor';
  }
}

function readHash(): string {
  if (typeof window === 'undefined') return '';
  return window.location.hash;
}

export function useHashRoute(): [Route, (next: Route) => void] {
  const [route, setRoute] = useState<Route>(() => parseRoute(readHash()));

  useEffect(() => {
    const onHashChange = () => setRoute(parseRoute(readHash()));
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  const navigate = useCallback((next: Route) => {
    const href = routeHref(next);
    if (typeof window !== 'undefined' && window.location.hash !== href) {
      window.location.hash = href;
    }
    setRoute(next);
  }, []);

  return [route, navigate];
}
