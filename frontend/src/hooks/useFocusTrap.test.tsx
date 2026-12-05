import { useRef } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render } from '@testing-library/react';
import { useFocusTrap } from './useFocusTrap';

function Harness({ open, onClose }: { open: boolean; onClose: () => void }) {
  const trapRef = useRef<HTMLDivElement>(null);
  useFocusTrap(open, trapRef, onClose);

  return (
    <div>
      <button type="button" data-testid="launcher">
        Launcher
      </button>
      {open && (
        <div ref={trapRef} role="dialog" aria-modal="true" tabIndex={-1} data-testid="trap">
          <button type="button" data-testid="first">
            First
          </button>
          <button type="button" data-testid="last">
            Last
          </button>
        </div>
      )}
    </div>
  );
}

describe('useFocusTrap', () => {
  it('moves focus to the first focusable element when opened', () => {
    const { getByTestId } = render(<Harness open={true} onClose={() => {}} />);
    expect(document.activeElement).toBe(getByTestId('first'));
  });

  it('wraps Tab from the last element to the first', () => {
    const { getByTestId } = render(<Harness open={true} onClose={() => {}} />);
    const first = getByTestId('first');
    const last = getByTestId('last');

    last.focus();
    fireEvent.keyDown(document, { key: 'Tab' });
    expect(document.activeElement).toBe(first);
  });

  it('wraps Shift+Tab from the first element to the last', () => {
    const { getByTestId } = render(<Harness open={true} onClose={() => {}} />);
    const first = getByTestId('first');
    const last = getByTestId('last');

    first.focus();
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true });
    expect(document.activeElement).toBe(last);
  });

  it('calls the escape handler on Escape', () => {
    const onClose = vi.fn();
    render(<Harness open={true} onClose={onClose} />);

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('restores focus to the previously focused element when closed', () => {
    const { getByTestId, rerender } = render(<Harness open={false} onClose={() => {}} />);
    const launcher = getByTestId('launcher');
    launcher.focus();

    rerender(<Harness open={true} onClose={() => {}} />);
    expect(document.activeElement).toBe(getByTestId('first'));

    rerender(<Harness open={false} onClose={() => {}} />);
    expect(document.activeElement).toBe(launcher);
  });
});
