/** @type {import('tailwindcss').Config} */
export default {
  content: [
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    // Replace Tailwind's default screens with DESIGN.md breakpoints
    screens: {
      mobile: '375px',
      tablet: '768px',
      desktop: '1280px',
      wide: '1440px',
    },
    extend: {
      colors: {
        // Surface & Background
        bg: 'var(--color-bg, #EEF2F4)',
        surface: 'var(--color-surface, #FFFFFF)',
        'surface-glass': 'var(--color-surface-glass, rgba(255,255,255,0.85))',
        'surface-sunken': 'var(--color-surface-sunken, #E4EAED)',
        'surface-tray': 'var(--color-surface-tray, rgba(228,234,237,0.50))',
        'surface-sheet': 'var(--color-surface-sheet, rgba(255,255,255,0.95))',
        'threat-row-tint': 'var(--color-threat-row-tint, rgba(253,231,228,0.30))',
        // Ink
        ink: 'var(--color-ink, #1D2330)',
        'ink-muted': 'var(--color-ink-muted, #566074)',
        hairline: 'var(--color-hairline, rgba(29,35,48,0.10))',
        'hairline-strong': 'var(--color-hairline-strong, rgba(29,35,48,0.18))',
        scrim: 'var(--color-scrim, rgba(29,35,48,0.30))',
        // Accent (Cobalt — instrument-panel status blue)
        accent: 'var(--color-accent, #1D6FA4)',
        'accent-hover': 'var(--color-accent-hover, #165E8E)',
        'accent-pressed': 'var(--color-accent-pressed, #114E78)',
        'accent-soft': 'var(--color-accent-soft, #E6F2FA)',
        'on-accent': 'var(--color-on-accent, #FFFFFF)',
        'focus-ring': 'var(--color-focus-ring, #1D6FA4)',
        // Disabled
        'disabled-fill': 'var(--color-disabled-fill, #DDE3E7)',
        'disabled-ink': 'var(--color-disabled-ink, #6B7587)',
        // Status: Safe
        safe: 'var(--color-safe, #1F7A5A)',
        'safe-text': 'var(--color-safe-text, #1A6B4E)',
        'safe-fill': 'var(--color-safe-fill, #E3F3EC)',
        'safe-stroke': 'var(--color-safe-stroke, #BFE3D2)',
        // Status: Suspicious
        suspicious: 'var(--color-suspicious, #9A5B00)',
        'suspicious-text': 'var(--color-suspicious-text, #8A5200)',
        'suspicious-fill': 'var(--color-suspicious-fill, #FFF1D6)',
        'suspicious-stroke': 'var(--color-suspicious-stroke, #F2D79B)',
        // Status: Threat
        threat: 'var(--color-threat, #C4281C)',
        'threat-solid': 'var(--color-threat-solid, #B3221A)',
        'threat-text': 'var(--color-threat-text, #B3221A)',
        'threat-fill': 'var(--color-threat-fill, #FDE7E4)',
        'threat-stroke': 'var(--color-threat-stroke, #F4B9B3)',
        // Chart
        'chart-primary': 'var(--color-chart-primary, #1D6FA4)',
        'chart-baseline': 'var(--color-chart-baseline, #8A93A3)',
        'chart-grid': 'var(--color-chart-grid, rgba(29,35,48,0.08))',
      },
      fontFamily: {
        display: ['"Manrope Variable"', 'Manrope', 'sans-serif'],
        sans: ['"Geist Variable"', 'Geist', 'sans-serif'],
        mono: ['"Geist Mono Variable"', '"Geist Mono"', 'monospace'],
      },
      fontSize: {
        'display': ['44px', { lineHeight: '50px', letterSpacing: '-0.03em', fontWeight: '700' }],
        'display-mobile': ['32px', { lineHeight: '38px', letterSpacing: '-0.025em', fontWeight: '700' }],
        'headline-md': ['24px', { lineHeight: '30px', letterSpacing: '-0.02em', fontWeight: '600' }],
        'headline-sm': ['18px', { lineHeight: '26px', letterSpacing: '-0.01em', fontWeight: '500' }],
        'body-lg': ['16px', { lineHeight: '24px', fontWeight: '400' }],
        'body-md': ['14px', { lineHeight: '21px', fontWeight: '400' }],
        'label-md': ['13px', { lineHeight: '18px', fontWeight: '500' }],
        'label-sm': ['12px', { lineHeight: '16px', letterSpacing: '0.01em', fontWeight: '600' }],
        'data': ['13px', { lineHeight: '18px', fontWeight: '400' }],
      },
      borderRadius: {
        sm: '0.5rem',    // 8px
        DEFAULT: '0.75rem', // 12px — controls
        lg: '1.25rem',   // 20px — cards/sheets
        xl: '1.75rem',   // 28px — large cards (outer radius)
        full: '9999px',  // chips / pills
      },
      spacing: {
        'space-xs': '0.25rem',  // 4px
        'space-sm': '0.5rem',   // 8px
        'space-md': '1rem',     // 16px
        'space-lg': '1.5rem',   // 24px
        'space-xl': '2rem',     // 32px
        gutter: '1.5rem',       // 24px
        margin: '2rem',         // 32px
      },
      transitionDuration: {
        fast: '150ms',
        base: '250ms',
        slow: '400ms',
      },
      transitionTimingFunction: {
        standard: 'cubic-bezier(0.32, 0.72, 0, 1)',
        exit: 'cubic-bezier(0.64, 0, 0.78, 0)',
      },
      boxShadow: {
        // Double-bezel card shadow from DESIGN.md
        card: '0 1px 2px rgba(29,35,48,0.04), 0 8px 24px rgba(29,35,48,0.06)',
      },
    },
  },
  plugins: [],
  // Forbid: @tailwindcss/forms, @tailwindcss/container-queries
};

