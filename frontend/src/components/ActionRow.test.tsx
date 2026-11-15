import { describe, it, expect, vi } from 'vitest';
import { render, fireEvent } from '@testing-library/react';
import { ActionRow } from './ActionRow';

describe('ActionRow component', () => {
  it('renders title, description, and button action', () => {
    const handleAction = vi.fn();
    const { getByText, getByRole } = render(
      <ActionRow
        title="Approve printer connection"
        description="IP 192.168.1.50 sent discovery packets."
        buttonLabel="Approve"
        onAction={handleAction}
      />
    );

    expect(getByText('Approve printer connection')).not.toBeNull();
    expect(getByText('IP 192.168.1.50 sent discovery packets.')).not.toBeNull();
    const btn = getByRole('button');
    expect(btn.textContent).toContain('Approve');
    fireEvent.click(btn);
    expect(handleAction).toHaveBeenCalledTimes(1);
  });

  it('renders disabled button with plain reason', () => {
    const handleAction = vi.fn();
    const { getByRole, getByText } = render(
      <ActionRow
        title="Block device"
        description="Requires network integration."
        buttonLabel="Block"
        disabled
        disabledReason="Not connected to your network yet"
        onAction={handleAction}
      />
    );

    const btn = getByRole('button');
    expect(btn.hasAttribute('disabled')).toBe(true);
    expect(getByText('Not connected to your network yet')).not.toBeNull();
    fireEvent.click(btn);
    expect(handleAction).toHaveBeenCalledTimes(0);
  });
});
