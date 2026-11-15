import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import { Gauge } from './Gauge';

describe('Gauge component', () => {
  it('renders null value as dash with meter role', () => {
    const { getByRole, getByText } = render(<Gauge valueMs={null} />);
    const meter = getByRole('meter');
    expect(meter).not.toBeNull();
    expect(meter.hasAttribute('aria-valuenow')).toBe(false);
    expect(getByText('—')).not.toBeNull();
    expect(getByText('ms')).not.toBeNull();
  });

  it('renders numeric value with aria-valuenow', () => {
    const { getByRole, getByText } = render(<Gauge valueMs={25} targetMs={50} />);
    const meter = getByRole('meter');
    expect(meter.getAttribute('aria-valuenow')).toBe('25');
    expect(getByText('25')).not.toBeNull();
  });

  it('displays text and icon indicator when value exceeds target SLA', () => {
    const { getByRole, getByText } = render(
      <Gauge
        valueMs={65}
        targetMs={50}
        overSlaText="Over 50ms SLA target"
      />
    );
    const meter = getByRole('meter');
    expect(meter.getAttribute('aria-valuenow')).toBe('65');
    expect(getByText('Over 50ms SLA target')).not.toBeNull();
  });
});
