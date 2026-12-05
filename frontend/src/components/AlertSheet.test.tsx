import { describe, it, expect, vi } from 'vitest';
import { render, fireEvent } from '@testing-library/react';
import { AlertSheet } from './AlertSheet';

describe('AlertSheet component', () => {
  it('renders nothing when closed', () => {
    const { queryByRole } = render(
      <AlertSheet isOpen={false} onClose={() => {}} title="Threat Detail">
        <p>Detail content</p>
      </AlertSheet>
    );
    expect(queryByRole('dialog')).toBeNull();
  });

  it('renders dialog with aria-modal and title when open', () => {
    const { getByRole, getByText } = render(
      <AlertSheet isOpen={true} onClose={() => {}} title="Threat Detail">
        <p>Detail content</p>
      </AlertSheet>
    );

    const dialog = getByRole('dialog');
    expect(dialog).not.toBeNull();
    expect(dialog.getAttribute('aria-modal')).toBe('true');
    expect(getByText('Threat Detail')).not.toBeNull();
    expect(getByText('Detail content')).not.toBeNull();
  });

  it('closes on Escape key press and on scrim click', () => {
    const handleClose = vi.fn();
    const { getByTestId } = render(
      <AlertSheet isOpen={true} onClose={handleClose} title="Threat Detail">
        <p>Detail content</p>
      </AlertSheet>
    );

    // Escape key
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(handleClose).toHaveBeenCalledTimes(1);

    // Scrim click
    const scrim = getByTestId('alert-sheet-scrim');
    fireEvent.click(scrim);
    expect(handleClose).toHaveBeenCalledTimes(2);
  });

  it('moves focus into the dialog when opened', () => {
    const { getByRole } = render(
      <AlertSheet isOpen={true} onClose={() => {}} title="Focus Inward Test">
        <button type="button">Inside Action Button</button>
      </AlertSheet>
    );

    const dialog = getByRole('dialog');
    expect(dialog).not.toBeNull();
    expect(dialog.contains(document.activeElement)).toBe(true);
  });

  it('traps Tab inside the dialog', () => {
    const { getByLabelText, getByText } = render(
      <AlertSheet
        isOpen={true}
        onClose={() => {}}
        title="Focus Trap Test"
        footer={<button type="button">Footer Action</button>}
      >
        <button type="button">Body Action</button>
      </AlertSheet>
    );

    const footerAction = getByText('Footer Action');
    footerAction.focus();
    fireEvent.keyDown(document, { key: 'Tab' });

    expect(document.activeElement).toBe(getByLabelText('Close alert sheet'));
  });

  it('restores focus to previously focused element when closed', () => {
    const { rerender, getByTestId } = render(
      <div>
        <button type="button" data-testid="outside-launcher">
          Launch Sheet
        </button>
        <AlertSheet isOpen={false} onClose={() => {}} title="Restore Focus Test">
          <button type="button">Inside Button</button>
        </AlertSheet>
      </div>
    );

    const launcher = getByTestId('outside-launcher');
    launcher.focus();
    expect(document.activeElement).toBe(launcher);

    // Open sheet
    rerender(
      <div>
        <button type="button" data-testid="outside-launcher">
          Launch Sheet
        </button>
        <AlertSheet isOpen={true} onClose={() => {}} title="Restore Focus Test">
          <button type="button">Inside Button</button>
        </AlertSheet>
      </div>
    );

    // Close sheet
    rerender(
      <div>
        <button type="button" data-testid="outside-launcher">
          Launch Sheet
        </button>
        <AlertSheet isOpen={false} onClose={() => {}} title="Restore Focus Test">
          <button type="button">Inside Button</button>
        </AlertSheet>
      </div>
    );

    expect(document.activeElement).toBe(launcher);
  });

  it('locks document.body scroll while open and releases after close', () => {
    const originalOverflow = document.body.style.overflow;

    const { rerender } = render(
      <AlertSheet isOpen={true} onClose={() => {}} title="Scroll Lock Test">
        <p>Sheet body</p>
      </AlertSheet>
    );

    expect(document.body.style.overflow).toBe('hidden');

    rerender(
      <AlertSheet isOpen={false} onClose={() => {}} title="Scroll Lock Test">
        <p>Sheet body</p>
      </AlertSheet>
    );

    expect(document.body.style.overflow).toBe(originalOverflow);
  });
});
