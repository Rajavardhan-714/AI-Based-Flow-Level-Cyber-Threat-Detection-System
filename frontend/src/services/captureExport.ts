/**
 * Native browser CSV export download helper (Phase 17 — UI-01).
 * Uses fetch + Blob + <a download> with zero third-party dependencies.
 */

import { getOperatorHeaders } from './api';

function parseDownloadFilename(disposition: string | null): string {
  if (disposition) {
    const match = /filename="([^"]+)"/i.exec(disposition);
    if (match && match[1]) {
      return match[1];
    }
  }
  return 'sentinel_captured_v1.csv';
}

export async function downloadTrainingCsv(baseUrl = ''): Promise<string> {
  const response = await fetch(`${baseUrl}/capture/export.csv`, {
    method: 'GET',
    headers: { Accept: 'text/csv', ...getOperatorHeaders() },
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status}: ${response.statusText}`;
    try {
      const body = await response.json();
      if (body && typeof body === 'object' && typeof body.detail === 'string') {
        detail = body.detail;
      }
    } catch {
      // Ignore non-JSON error body
    }
    throw new Error(detail);
  }

  const csvText = await response.text();
  const filename = parseDownloadFilename(response.headers.get('content-disposition'));
  const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8' });
  const objectUrl = URL.createObjectURL(blob);

  try {
    const anchor = document.createElement('a');
    anchor.href = objectUrl;
    anchor.download = filename;
    anchor.style.display = 'none';
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
  } finally {
    URL.revokeObjectURL(objectUrl);
  }

  return filename;
}
