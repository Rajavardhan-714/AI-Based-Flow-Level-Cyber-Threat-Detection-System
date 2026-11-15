import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import { StatusChip } from './StatusChip';

describe('StatusChip component', () => {
  it('renders Safe chip with border and text', () => {
    const { container, getByText } = render(<StatusChip severity="safe" label="Safe" />);
    expect(getByText('Safe')).not.toBeNull();
    const chip = container.querySelector('[data-severity="safe"]');
    expect(chip).not.toBeNull();
    expect(chip?.className).toContain('bg-safe-fill');
    expect(chip?.className).toContain('text-safe-text');
  });

  it('renders Suspicious chip with amber styling', () => {
    const { container, getByText } = render(<StatusChip severity="suspicious" label="Suspicious" />);
    expect(getByText('Suspicious')).not.toBeNull();
    const chip = container.querySelector('[data-severity="suspicious"]');
    expect(chip).not.toBeNull();
    expect(chip?.className).toContain('bg-suspicious-fill');
    expect(chip?.className).toContain('text-suspicious-text');
  });

  it('renders Threat chip with SOLID dark fill and white text', () => {
    const { container, getByText } = render(<StatusChip severity="threat" label="Threat" />);
    expect(getByText('Threat')).not.toBeNull();
    const chip = container.querySelector('[data-severity="threat"]');
    expect(chip).not.toBeNull();
    expect(chip?.className).toContain('bg-threat-solid');
    expect(chip?.className).toContain('text-on-accent');
  });
});
