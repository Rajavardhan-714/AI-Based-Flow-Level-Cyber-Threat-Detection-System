import { describe, expect, it } from 'vitest';
import { parseRoute, routeHref } from './router';

describe('hash router', () => {
  it('defaults to the Live Monitor for an empty hash', () => {
    expect(parseRoute('')).toEqual({ screen: 'monitor' });
    expect(parseRoute('#')).toEqual({ screen: 'monitor' });
  });

  it('parses every top-level route', () => {
    expect(parseRoute('#/monitor')).toEqual({ screen: 'monitor' });
    expect(parseRoute('#/alerts')).toEqual({ screen: 'alerts' });
    expect(parseRoute('#/health')).toEqual({ screen: 'health' });
    expect(parseRoute('#/connect')).toEqual({ screen: 'connect' });
  });

  it('parses and decodes an alert detail id', () => {
    expect(parseRoute('#/alerts/TR-4089')).toEqual({
      screen: 'alert-detail',
      alertId: 'TR-4089',
    });
    expect(parseRoute('#/alerts/EV%208874')).toEqual({
      screen: 'alert-detail',
      alertId: 'EV 8874',
    });
  });

  it('falls back to the Live Monitor for unknown paths', () => {
    expect(parseRoute('#/does-not-exist')).toEqual({ screen: 'monitor' });
    expect(parseRoute('#/alerts/')).toEqual({ screen: 'alerts' });
  });

  it('produces hrefs that round-trip through parseRoute', () => {
    const routes = [
      { screen: 'monitor' as const },
      { screen: 'alerts' as const },
      { screen: 'alert-detail' as const, alertId: 'TR-4089' },
      { screen: 'health' as const },
      { screen: 'connect' as const },
    ];
    for (const route of routes) {
      expect(parseRoute(routeHref(route))).toEqual(route);
    }
  });
});
