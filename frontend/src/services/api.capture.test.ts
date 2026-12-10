import { afterEach, describe, expect, it, vi } from 'vitest';
import { fetchCaptureStats, postAlertLabels, setOperatorToken } from './api';
import { downloadTrainingCsv } from './captureExport';

afterEach(() => {
  setOperatorToken(null);
  vi.restoreAllMocks();
});

describe('capture & label API client', () => {
  it('fetchCaptureStats parses GET /capture/stats JSON', async () => {
    const payload = {
      captured: 10,
      labeled: 4,
      unlabeled: 6,
      eligible: 8,
      eligible_labeled: 3,
      per_category: {
        Benign: 1,
        DoS_DDoS: 2,
        Recon_Probe: 0,
        Brute_Force: 0,
        Exploit_Infiltration: 0,
        Botnet: 0,
        Web_Attack: 0,
        Other_Attack: 0,
      },
      excluded: { demo: 1, replay: 1 },
    };
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response(JSON.stringify(payload), { status: 200 }))
    );

    const res = await fetchCaptureStats();
    expect(res).toEqual(payload);
    expect(fetch).toHaveBeenCalledWith('/capture/stats', expect.objectContaining({ method: 'GET' }));
  });

  it('postAlertLabels submits verdict payload and surfaces FastAPI detail on error', async () => {
    const okBody = {
      applied: 2,
      applied_flow_ids: ['f-1', 'f-2'],
      unknown_flow_ids: [],
      label: {
        label_binary: 1,
        label_multiclass: 'DoS_DDoS',
        label_raw: 'DoS_DDoS',
        labeled_at: '2026-12-08T10:00:00.000000Z',
        label_source: 'operator',
        operator_note: 'burst',
      },
    };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify(okBody), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: 'Capture store is not enabled.' }), { status: 503 })
      );
    vi.stubGlobal('fetch', fetchMock);

    const ok = await postAlertLabels({
      flow_ids: ['f-1', 'f-2'],
      label_binary: 1,
      label_multiclass: 'DoS_DDoS',
      operator_note: 'burst',
    });
    expect(ok.applied).toBe(2);

    await expect(
      postAlertLabels({
        flow_ids: ['f-1'],
        label_binary: 0,
        label_multiclass: 'Benign',
      })
    ).rejects.toThrow('Capture store is not enabled.');
  });

  it('downloadTrainingCsv sends the operator token and throws detail on 409', async () => {
    setOperatorToken('export-token-1');
    const csvResp = new Response('label_raw,label_binary\nBenign,0\n', {
      status: 200,
      headers: {
        'Content-Type': 'text/csv; charset=utf-8',
        'Content-Disposition': 'attachment; filename="sentinel_captured_v1_test.csv"',
      },
    });
    const conflictResp = new Response(
      JSON.stringify({ detail: 'No confirmed operator-labeled live flows are available for export.' }),
      { status: 409 }
    );
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(csvResp).mockResolvedValueOnce(conflictResp));

    const createObjectURL = vi.fn(() => 'blob:mock');
    const revokeObjectURL = vi.fn();
    Object.defineProperty(URL, 'createObjectURL', { value: createObjectURL, configurable: true, writable: true });
    Object.defineProperty(URL, 'revokeObjectURL', { value: revokeObjectURL, configurable: true, writable: true });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});

    const filename = await downloadTrainingCsv();
    expect(filename).toBe('sentinel_captured_v1_test.csv');
    const [exportUrl, exportInit] = vi.mocked(fetch).mock.calls[0];
    expect(exportUrl).toBe('/capture/export.csv');
    expect((exportInit?.headers as Record<string, string>)['X-Operator-Token']).toBe(
      'export-token-1'
    );
    expect(createObjectURL).toHaveBeenCalledTimes(1);
    expect(clickSpy).toHaveBeenCalledTimes(1);
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:mock');

    await expect(downloadTrainingCsv()).rejects.toThrow(
      'No confirmed operator-labeled live flows are available for export.'
    );
  });
});
