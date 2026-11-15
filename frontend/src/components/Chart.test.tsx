import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import { Chart } from './Chart';

describe('Chart component', () => {
  const primaryData = [
    { x: 0, y: 99.4 },
    { x: 10, y: 98.1 },
    { x: 20, y: 97.5 },
    { x: 50, y: 94.2 },
  ];

  const baselineData = [
    { x: 0, y: 99.1 },
    { x: 10, y: 88.0 },
    { x: 20, y: 79.4 },
    { x: 50, y: 55.1 },
  ];

  it('renders SVG paths, end labels, and caption', () => {
    const { getByTestId, getByText, getAllByText } = render(
      <Chart
        title="Evasion Robustness"
        caption="Higher line = better at catching disguised attacks."
        primarySeries={primaryData}
        baselineSeries={baselineData}
        primaryLabel="Hardened model"
        baselineLabel="Original baseline"
        xLabel="Feature Disguise Strength"
        yLabel="Detection Rate (%)"
        xDomain={[0, 50]}
        yDomain={[50, 100]}
        endLabels={{ primary: '94.2%', baseline: '55.1%' }}
      />
    );

    expect(getAllByText('Evasion Robustness').length).toBeGreaterThan(0);
    expect(getByText('Higher line = better at catching disguised attacks.')).not.toBeNull();
    expect(getByTestId('chart-primary-path')).not.toBeNull();
    expect(getByTestId('chart-baseline-path')).not.toBeNull();
    expect(getByText('94.2%')).not.toBeNull();
    expect(getByText('55.1%')).not.toBeNull();
  });

  it('provides accessible visually-hidden data table', () => {
    const { container } = render(
      <Chart
        title="Evasion Robustness"
        caption="Accuracy curve"
        primarySeries={primaryData}
        baselineSeries={baselineData}
        primaryLabel="Hardened model"
        baselineLabel="Original baseline"
        xLabel="Disguise"
        yLabel="Accuracy"
        xDomain={[0, 50]}
        yDomain={[50, 100]}
      />
    );

    const srTable = container.querySelector('table.sr-only');
    expect(srTable).not.toBeNull();
    const rows = srTable?.querySelectorAll('tbody tr');
    expect(rows?.length).toBe(primaryData.length);
  });

  it('renders custom xDomain/yDomain and tick values as tick labels in the SVG', () => {
    const { container } = render(
      <Chart
        title="Custom Ticks Chart"
        caption="Verification of custom ticks and domains"
        primarySeries={[
          { x: 10, y: 20 },
          { x: 50, y: 80 },
        ]}
        baselineSeries={[
          { x: 10, y: 15 },
          { x: 50, y: 60 },
        ]}
        primaryLabel="Model"
        baselineLabel="Base"
        xLabel="Feature Perturbation"
        yLabel="Accuracy Rate"
        xDomain={[10, 50]}
        yDomain={[0, 100]}
        xTicks={[10, 30, 50]}
        yTicks={[0, 50, 100]}
        formatX={(val) => `X-${val}`}
        formatY={(val) => `Y-${val}`}
      />
    );

    const svgTickTexts = Array.from(container.querySelectorAll('svg text')).map((el) => el.textContent?.trim());

    // Verify rendered X tick labels in SVG
    expect(svgTickTexts).toContain('X-10');
    expect(svgTickTexts).toContain('X-30');
    expect(svgTickTexts).toContain('X-50');

    // Verify rendered Y tick labels in SVG
    expect(svgTickTexts).toContain('Y-0');
    expect(svgTickTexts).toContain('Y-50');
    expect(svgTickTexts).toContain('Y-100');
  });
});
