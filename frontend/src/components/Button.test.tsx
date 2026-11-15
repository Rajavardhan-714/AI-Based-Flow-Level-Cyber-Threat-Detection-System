import { describe, it, expect, vi } from 'vitest';
import { render, fireEvent } from '@testing-library/react';
import { Button } from './Button';

describe('Button component', () => {
  it('renders with children and fires click handler when enabled', () => {
    const handleClick = vi.fn();
    const { getByRole } = render(<Button onClick={handleClick}>Click Me</Button>);
    const button = getByRole('button');
    expect(button.textContent).toContain('Click Me');
    expect(button.className).toContain('min-h-[44px]');
    fireEvent.click(button);
    expect(handleClick).toHaveBeenCalledTimes(1);
  });

  it('prevents click and renders disabled reason when disabled', () => {
    const handleClick = vi.fn();
    const { getByRole, getByText } = render(
      <Button disabled disabledReason="Not connected yet" onClick={handleClick}>
        Action
      </Button>
    );
    const button = getByRole('button');
    expect(button.hasAttribute('disabled')).toBe(true);
    expect(getByText('Not connected yet')).not.toBeNull();
    fireEvent.click(button);
    expect(handleClick).toHaveBeenCalledTimes(0);
  });

  it('renders loading state with spinner and loadingText', () => {
    const { getByRole } = render(
      <Button loading loadingText="Saving...">
        Save
      </Button>
    );
    const button = getByRole('button');
    expect(button.getAttribute('aria-busy')).toBe('true');
    expect(button.textContent).toContain('Saving...');
    expect(button.hasAttribute('disabled')).toBe(true);
  });
});
