import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import { Card } from './Card';

describe('Card component', () => {
  it('renders double bezel structure without backdrop blur', () => {
    const { getByTestId, getByText } = render(
      <Card>
        <p>Card Content</p>
      </Card>
    );

    const outer = getByTestId('card-outer-tray');
    const inner = getByTestId('card-inner-card');

    expect(outer).not.toBeNull();
    expect(inner).not.toBeNull();
    expect(getByText('Card Content')).not.toBeNull();

    // Verify outer tray styling
    expect(outer.className).toContain('bg-surface-tray');
    expect(outer.className).toContain('rounded-xl');

    // Verify inner card styling
    expect(inner.className).toContain('bg-surface');
    expect(inner.className).toContain('rounded-lg');

    // Verify NO backdrop blur on standard card
    expect(outer.className).not.toContain('backdrop-blur');
    expect(inner.className).not.toContain('backdrop-blur');
  });
});
