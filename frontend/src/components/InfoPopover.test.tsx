import { describe, it, expect } from 'vitest';
import { render, fireEvent } from '@testing-library/react';
import { InfoPopover } from './InfoPopover';

describe('InfoPopover component', () => {
  it('opens on trigger click, sets aria-expanded, and closes on Escape', () => {
    const { getByRole, getByText, queryByText } = render(
      <InfoPopover
        id="test-popover"
        triggerAriaLabel="About this metric"
        title="Metric Glossary"
        content={<p>Explains this metric.</p>}
      />
    );

    const trigger = getByRole('button');
    expect(trigger.getAttribute('aria-expanded')).toBe('false');
    expect(queryByText('Explains this metric.')).toBeNull();

    // Click to open
    fireEvent.click(trigger);
    expect(trigger.getAttribute('aria-expanded')).toBe('true');
    expect(getByText('Explains this metric.')).not.toBeNull();

    // Press Escape to close
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(trigger.getAttribute('aria-expanded')).toBe('false');
    expect(queryByText('Explains this metric.')).toBeNull();
  });

  it('allows only one popover open at a time', () => {
    const { getByLabelText, getByText, queryByText } = render(
      <div>
        <InfoPopover
          id="popover-1"
          triggerAriaLabel="Trigger 1"
          title="Title 1"
          content={<p>Content 1</p>}
        />
        <InfoPopover
          id="popover-2"
          triggerAriaLabel="Trigger 2"
          title="Title 2"
          content={<p>Content 2</p>}
        />
      </div>
    );

    const btn1 = getByLabelText('Trigger 1');
    const btn2 = getByLabelText('Trigger 2');

    // Open first popover
    fireEvent.click(btn1);
    expect(getByText('Content 1')).not.toBeNull();
    expect(queryByText('Content 2')).toBeNull();

    // Open second popover -> first must close
    fireEvent.click(btn2);
    expect(queryByText('Content 1')).toBeNull();
    expect(getByText('Content 2')).not.toBeNull();
  });

  it('returns focus to trigger after Escape', () => {
    const { getByLabelText, getByText } = render(
      <InfoPopover
        id="popover-focus-return"
        triggerAriaLabel="Info button focus test"
        title="Focus Test Title"
        content={<p>Focus test content</p>}
      />
    );

    const trigger = getByLabelText('Info button focus test');
    trigger.focus();
    fireEvent.click(trigger);
    expect(getByText('Focus test content')).not.toBeNull();

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(document.activeElement).toBe(trigger);
  });

  it('moves focus into the popover panel when opened', () => {
    const { getByLabelText, getByRole } = render(
      <InfoPopover
        id="popover-focus-inward"
        triggerAriaLabel="Info button focus inward test"
        title="Focus Inward"
        content={<p>Inward content</p>}
      />
    );

    const trigger = getByLabelText('Info button focus inward test');
    trigger.focus();
    fireEvent.click(trigger);

    expect(document.activeElement).toBe(getByRole('dialog'));
  });

  it('closes on outside click', () => {
    const { getByLabelText, getByText, queryByText } = render(
      <div>
        <InfoPopover
          id="popover-outside-click"
          triggerAriaLabel="Info button outside click test"
          title="Outside Test"
          content={<p>Outside content</p>}
        />
        <div data-testid="outside-area">Outside element</div>
      </div>
    );

    const trigger = getByLabelText('Info button outside click test');
    fireEvent.click(trigger);
    expect(getByText('Outside content')).not.toBeNull();

    fireEvent.mouseDown(document.body);
    expect(queryByText('Outside content')).toBeNull();
  });

  it('renders in a portal (document.body), not inside the table', () => {
    const { getByLabelText, getByRole } = render(
      <table data-testid="test-table">
        <tbody>
          <tr>
            <td>
              <InfoPopover
                id="popover-portal-test"
                triggerAriaLabel="Table info trigger"
                title="Table Glossary"
                content={<p>Portal description</p>}
              />
            </td>
          </tr>
        </tbody>
      </table>
    );

    const trigger = getByLabelText('Table info trigger');
    fireEvent.click(trigger);

    const panel = getByRole('dialog');
    expect(panel).not.toBeNull();
    expect(panel.closest('table')).toBeNull();
    expect(document.body.contains(panel)).toBe(true);
  });
});
