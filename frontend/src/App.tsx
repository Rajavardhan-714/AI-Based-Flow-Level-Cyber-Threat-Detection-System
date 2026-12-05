import { Suspense, lazy } from 'react';
import { TelemetryProvider } from './context/TelemetryContext';
import { AppShell } from './components/AppShell';
import { useHashRoute, type Route } from './router';
import { Alerts, AlertDetail, Connect, LiveMonitor, ModelHealth } from './screens';

// Dev-only gallery dynamically imported and gated strictly behind DEV mode
const DevGallery = import.meta.env.DEV
  ? lazy(() => import('./dev/Gallery'))
  : null;

interface ScreenProps {
  route: Route;
  navigate: (route: Route) => void;
}

function CurrentScreen({ route, navigate }: ScreenProps) {
  switch (route.screen) {
    case 'alerts':
      return <Alerts navigate={navigate} />;
    case 'alert-detail':
      return <AlertDetail alertId={route.alertId} navigate={navigate} />;
    case 'health':
      return <ModelHealth />;
    case 'connect':
      return <Connect />;
    case 'monitor':
    default:
      return <LiveMonitor navigate={navigate} />;
  }
}

function Shell() {
  const [route, navigate] = useHashRoute();
  return (
    <AppShell route={route} navigate={navigate}>
      <CurrentScreen route={route} navigate={navigate} />
    </AppShell>
  );
}

export default function App() {
  const isGallery =
    import.meta.env.DEV &&
    typeof window !== 'undefined' &&
    new URLSearchParams(window.location.search).has('gallery');

  if (isGallery && DevGallery) {
    return (
      <Suspense fallback={<div className="p-8 font-sans text-ink-muted">Loading component gallery...</div>}>
        <DevGallery />
      </Suspense>
    );
  }

  return (
    <TelemetryProvider>
      <Shell />
    </TelemetryProvider>
  );
}
