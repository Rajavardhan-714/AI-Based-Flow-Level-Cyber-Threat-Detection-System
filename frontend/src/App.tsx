import { Suspense, lazy } from 'react';

// Dev-only gallery dynamically imported and gated strictly behind DEV mode
const DevGallery = import.meta.env.DEV
  ? lazy(() => import('./dev/Gallery'))
  : null;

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
    <main className="min-h-screen bg-bg flex items-center justify-center font-sans">
      <div className="text-center">
        <p className="text-body-md text-ink-muted">
          Sentinel AI — initializing&hellip;
        </p>
        {import.meta.env.DEV && (
          <p className="text-label-sm text-ink-muted mt-2 opacity-50">
            Add <code>?gallery</code> to the URL to view the component gallery.
          </p>
        )}
      </div>
    </main>
  );
}
