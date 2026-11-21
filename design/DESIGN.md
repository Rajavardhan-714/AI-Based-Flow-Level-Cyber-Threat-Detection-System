 ---
name: Sentinel Mist & Plum
version: 2.0
description: Calm, plain-language security dashboard for non-experts. Soft mist surfaces, one plum accent, status colors reserved for meaning, severity readable without color.
colors:
  background: '#EEF2F4'
  surface: '#FFFFFF'
  surface-glass: 'rgba(255, 255, 255, 0.85)'
  surface-sunken: '#E4EAED'
  ink: '#1D2330'
  ink-muted: '#566074'
  hairline: 'rgba(29, 35, 48, 0.10)'
  hairline-strong: 'rgba(29, 35, 48, 0.18)'
  scrim: 'rgba(29, 35, 48, 0.30)'
  accent: '#6E2E63'
  accent-hover: '#5A234F'
  accent-pressed: '#4A1D41'
  accent-soft: '#F3E8F1'
  on-accent: '#FFFFFF'
  focus-ring: '#6E2E63'
  disabled-fill: '#DDE3E7'
  disabled-ink: '#6B7587'
  safe: '#1F7A5A'
  safe-text: '#1A6B4E'
  safe-fill: '#E3F3EC'
  safe-stroke: '#BFE3D2'
  suspicious: '#9A5B00'
  suspicious-text: '#8A5200'
  suspicious-fill: '#FFF1D6'
  suspicious-stroke: '#F2D79B'
  threat: '#C4281C'
  threat-solid: '#B3221A'
  threat-text: '#B3221A'
  threat-fill: '#FDE7E4'
  threat-stroke: '#F4B9B3'
  chart-primary: '#6E2E63'
  chart-baseline: '#8A93A3'
  chart-grid: 'rgba(29, 35, 48, 0.08)'
typography:
  display:
    fontFamily: Manrope
    fontSize: 44px
    fontWeight: '800'
    lineHeight: 50px
    letterSpacing: -0.03em
  display-mobile:
    fontFamily: Manrope
    fontSize: 32px
    fontWeight: '800'
    lineHeight: 38px
    letterSpacing: -0.025em
  headline-md:
    fontFamily: Manrope
    fontSize: 24px
    fontWeight: '800'
    lineHeight: 30px
    letterSpacing: -0.02em
  headline-sm:
    fontFamily: Manrope
    fontSize: 18px
    fontWeight: '700'
    lineHeight: 26px
    letterSpacing: -0.01em
  body-lg:
    fontFamily: Geist
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 24px
  body-md:
    fontFamily: Geist
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 21px
  label-md:
    fontFamily: Geist
    fontSize: 13px
    fontWeight: '500'
    lineHeight: 18px
  label-sm:
    fontFamily: Geist
    fontSize: 12px
    fontWeight: '600'
    lineHeight: 16px
    letterSpacing: 0.01em
  data:
    fontFamily: Geist Mono
    fontSize: 13px
    fontWeight: '400'
    lineHeight: 18px
rounded:
  sm: 0.5rem
  DEFAULT: 0.75rem
  lg: 1.25rem
  xl: 1.75rem
  full: 9999px
spacing:
  space-xs: 0.25rem
  space-sm: 0.5rem
  space-md: 1rem
  space-lg: 1.5rem
  space-xl: 2rem
  gutter: 1.5rem
  margin: 2rem
breakpoints:
  mobile: 375px
  tablet: 768px
  desktop: 1280px
  wide: 1440px
motion:
  spring-default: 'damping 1.0, response 0.4s'
  spring-momentum: 'damping 0.8, response 0.35s'
  duration-fast: 150ms
  duration-base: 250ms
  duration-slow: 400ms
  easing-standard: 'cubic-bezier(0.32, 0.72, 0, 1)'
  easing-exit: 'cubic-bezier(0.64, 0, 0.78, 0)'
  stagger: 40ms
---

## Brand & Style

Sentinel AI is a "calm control room for humans". It watches network traffic and tells people in plain words whether they are safe and what to do next. The audience is non-experts: a student, an office manager, a small-business owner.

The look is soft and reassuring: cool mist surfaces, frosted white cards, generous spacing, and a single plum accent. Color is never decoration. Plum means "brand and primary action". Green, amber, and red mean Safe, Suspicious, and Threat, and nothing else.

Signature moment: **Status Settle**. When the network status changes, the hero's edge color morphs and the shield mark does one spring settle (damping 0.8). There are no looping or pulsing animations anywhere, so the interface stays calm even during an incident.

Structure follows the DESIGN.md convention used by public design-system collections. All values here are original to Sentinel AI.

## Colors

- **Background** `#EEF2F4`. A faint mist gradient (mist to white, 6%) may sit behind the page-top status hero ONLY.
- **Cards** `#FFFFFF` (85% on the hero). Sunken wells `#E4EAED`.
- **Text** ink `#1D2330` (13.9:1), muted `#566074` (5.6:1). Disabled text `#6B7587` on `#DDE3E7`.
- **Accent (plum)** `#6E2E63` for primary buttons, active nav, links, and focus rings. White on it is 9.4:1. Hover `#5A234F`, pressed `#4A1D41`.
- **Status colors** are for status only and never used as the accent. Chip text on its fill is at least 5.6:1.
  - Safe: icon `#1F7A5A`, chip text `#1A6B4E` on `#E3F3EC`.
  - Suspicious: icon `#9A5B00`, chip text `#8A5200` on `#FFF1D6`.
  - Threat: solid chip `#B3221A` with white text; light fill `#FDE7E4` for row tints.

### Color-blind safety (tested)
Simulated for protanopia, deuteranopia, and tritanopia. Plum stays clearly distinct from Threat red in all three. **Amber (Suspicious) and red (Threat) are nearly identical for red-green color blindness**, so color is never the carrier of severity. Severity is encoded three more ways:
1. **Shape and icon:** Safe = check-in-shield, Suspicious = triangle, Threat = octagon-with-exclamation.
2. **Fill weight:** Safe and Suspicious chips are soft tint plus 1px stroke; Threat is a solid dark fill with white text.
3. **Order:** lists sort Threat first, then Suspicious, then Safe.

## Typography

- **Headings, wordmark, big numbers:** Manrope 800, sans-serif, never a serif fallback. Tracking -0.03em at 44px, -0.02em at 24px, -0.01em at 18px.
- **Body and UI:** Geist, tracking 0, line height 1.5.
- **IPs, timestamps, IDs, code:** Geist Mono, never Courier.
- Tabular figures for all numbers. Compact large counts (34.3k).
- Sizes scale in rem. Nothing below 12px. Hierarchy comes from weight, size, and line height together.

## Layout & Spacing

- 8-pt grid. Desktop: left sidebar (224px) plus a 12-column area, 24px gutters, 32px margins. Mobile: single column, 16px margins, bottom tab bar fixed to the phone width.
- Moderate density. Separate zones by 24 to 32px. One primary action per screen.
- Navigation: Monitor, Alerts, Health, Connect. Keep its position identical on every screen.
- Page order on Monitor: status hero, then response speed and recommended actions, then the traffic table.

## Elevation & Depth

- Cards use a double bezel: an outer tray (4px padding, `surface-sunken` at 50%, hairline border) around an inner card (1px hairline, top highlight `inset 0 1px 0 rgba(255,255,255,0.9)`).
- Shadows are soft: `0 1px 2px rgba(29,35,48,0.04), 0 8px 24px rgba(29,35,48,0.06)`.
- Translucent materials (blur 20px, saturate 180%) only on the top bar and bottom sheets. Never stack translucent on translucent. Sheets sit over the `scrim`.

## Shapes

Cards and sheets 28px, controls 12px, chips and pills full radius. Inner radius equals the outer radius minus the tray padding.

## Iconography

Thin-line icons, 1.5px stroke, 20px default, drawn on one consistent grid. Icons are never decorative: each one carries a meaning that is also written in words. Icon-only buttons need a visible tooltip and an aria-label.

## Interaction States

| State | Treatment |
|---|---|
| Hover (desktop) | Primary: `accent-hover`. Secondary: `surface-sunken` background. |
| Pressed | Scale 0.97, `accent-pressed`. Respond on press, not release. |
| Focus | 3px ring `focus-ring` with 2px offset, never removed. |
| Disabled | `disabled-fill` with `disabled-ink`, plus a plain reason on hover or tap ("Available after you connect a tool"). |
| Loading | Button shows a spinner and a text change ("Testing…"), and is disabled while it runs. |

## Components

- **Status chip:** icon plus word, 28px, pill. Shapes and fill weights as in Color-blind safety.
- **Primary button:** plum fill, white text, 12px radius, 44px minimum height. Destructive buttons are red outline and open a confirm popover ("Block this device? You can undo this.").
- **Status hero:** its state follows the WORST active alert.
  - Any Threat: "N threat(s) need your attention", red edge, primary button "Review threat".
  - Only Suspicious: "N item(s) to review", amber edge.
  - None (Safe): "Your network looks safe", green edge. Strictly allowed ONLY when engine is healthy AND at least one non-simulated flow (`isSample !== true`) was scored within the last M minutes (default: 5m) AND zero Suspicious/Threat alerts exist; otherwise idle. Flows from dev replay or Demo Mode (`isSample === true`) NEVER produce "safe".
  - Idle: "Ready and waiting for traffic", neutral hairline edge (`border-hairline`), Activity icon (1.5px stroke, `text-ink-muted`), no shield icon.
    - If no live traffic has been received: "The detection engine is running. No live traffic has been sent to it yet."
    - If live traffic was previously seen: "The detection engine is running. No live traffic seen in the last {N} minutes."
    - If only simulated traffic was scored and all alerts have ended: "Ready and waiting for traffic", subline: "Replay finished: simulated data only." (Plain-language rule: states factually that replay has ended; never claims the network is safe).
    - Note: Until a live traffic feed exists, the Live Monitor cannot say "Your network looks safe".
  - Connect Screen Stream Chip: Formatted as "Engine reachable" (active) / "Engine unreachable" (inactive). Since the WebSocket `/stream` client is deferred to Milestone 14, this reflects HTTP `/health` polling reachability, never an active push stream.
  - One "What this means" sentence, 18 words or fewer. Status changes are announced to screen readers via a dedicated visually-hidden sibling live region (`<div class="sr-only" aria-live="…">`) immediately following the hero card, while the visible hero card itself carries no `aria-live` attribute. The sibling element is the sole live region (`aria-live="polite"` by default; escalate to `aria-live="assertive"` for threat or disconnected); its text updates only when the `(heroStatus, disconnectedReason)` pair changes, and never re-announces on idle-minute counter ticks.
  - Disconnected: `heroStatus = "disconnected"` is shared by three distinct failure modes, distinguished by a `disconnectedReason` field. Each reason maps to a fixed headline and subline (see table below). The top bar text is derived independently from the reason (not from `heroStatus`). The `Retry` button always aborts any in-flight poll before starting a new one; for `thresholds_unavailable` it also re-invokes threshold loading.

    | `disconnectedReason`      | Hero headline                           | Hero subline                                                                                              | Top bar text        | Retry action                             |
    |---------------------------|-----------------------------------------|-----------------------------------------------------------------------------------------------------------|---------------------|------------------------------------------|
    | `unreachable`             | "Can't reach the detection engine"      | "Check that the service is running, then try again."                                                      | "Engine: Disconnected" | Abort in-flight, re-poll `/health`    |
    | `degraded`                | "Detection engine degraded"             | "The engine is reachable but ML models are not ready to score traffic."                                    | "Engine: Degraded"  | Abort in-flight, re-poll `/health`       |
    | `thresholds_unavailable`  | "Classification thresholds unavailable" | "Threshold calibration data is missing or corrupted. Ingestion paused until configuration is restored."   | "Engine: Connected" | Abort in-flight, reload thresholds + re-poll `/health` |

    When `disconnectedReason` is `thresholds_unavailable` the engine is reachable; the top bar shows "Engine: Connected" because the connection is live — the hero explains the classification problem. All disconnected variants use a red hairline edge and `aria-live="assertive"`. The visually-hidden announcement region (`<div class="sr-only" aria-live="…">`) is a sibling of the hero card and fires once per status transition; it does not re-announce on idle-minute counter ticks.
- **Gauge:** a semicircle where fill equals value divided by 50 ms. The number is centered inside the arc with "ms" below.
- **Alert sheet:** drag handle, plain summary, detection confidence bar, top 3 signals with neutral plum influence bars, route row, and a single-row footer (Mark as safe, Send to security tools, Block source).
- **Traffic table:** Time, Source device, Destination, Protocol, Plain meaning, Status. "What's this?" opens a glossary popover. Provide sorting on Time and Status.

## Data Visualization

- Primary series in plum `#6E2E63`; baseline series in neutral gray `#8A93A3`, dashed. Do not use status colors for chart series.
- Grid lines at 8% ink. Label end points directly. Axis ticks are numeric and never cramped; label units.
- One-line caption under every chart in plain words ("Higher line = better at catching disguised attacks.").
- Provide a table alternative and a one-sentence text summary for screen readers.
- Chart motion respects reduced motion: show the final state immediately.

## Empty, Loading, and Error States

- **Empty:** a friendly sentence and a next step. Example: "No alerts. Your network looks safe."
- **Loading:** skeleton shapes matching the final layout. Never show an empty axis frame.
- **Error:** say what happened and what to do, with a retry button. Example: "We couldn't reach your network sensor. Check that it's plugged in, then try again."

## Motion

Intent for developers (Stitch renders static frames). Use the tokens in the front matter.
- Default springs are critically damped. Bounce only for flick or drag release. No linear or ease-in-out.
- Sheets are draggable 1:1, interruptible, and dismiss along the path they entered.
- New events slide in once, staggered 40ms. Chart lines draw on load. Animate transform and opacity only.
- `prefers-reduced-motion`: cross-fade only. `prefers-reduced-transparency`: solid surfaces. `prefers-contrast: more`: near-solid surfaces with strong borders.

## Accessibility

- Contrast: 4.5:1 for text, 3:1 for large text and data lines.
- Full keyboard use, with tab order matching visual order, a "Skip to main content" link, and one h1 per screen.
- Touch targets at least 44px with 8px spacing. Text scales with the user's text-size setting.
- Never rely on color alone (see Color-blind safety).

## Voice & Microcopy

Plain, calm, specific. Say what happened, how serious it is, and what to do.
- Do: "An unknown laptop sent 450 MB overseas at 3:14 AM." Don't: "Anomalous egress detected."
- Do: "Isolate this device?" Don't: "Execute containment?"
- Name things by their contents ("Alerts", "Health"), never "Home" or "Dashboard".
- No alarmist language (no "CRITICAL!!!"). No guarantees ("zero breaches").

## Plain-Language Rules

Show the plain label first. Put the technical term in small secondary text or a "What's this?" popover.

| Technical | Say |
|---|---|
| F1 score | Detection accuracy |
| Evasion attack | Disguised attacks |
| Domain shift | Works on new networks |
| UEBA | Unusual behavior check |
| DANN | Never-seen-before pattern |
| SIEM export | Send alerts to your security tools |
| Latency | Response speed |

## Canonical Content (use identically on every screen)

- Threat TR-4089, Today 03:14 AM: Unregistered Laptop (10.0.4.88) on Guest Wi-Fi sent 450 MB to 194.26.29.112 (Bucharest, RO). Plain meaning: "Unusually large upload to an unknown overseas server." Detection confidence 94%.
- Suspicious: Finance Server, 3 login attempts outside office hours, Today 02:45 AM.
- Numbers: response speed 18 ms (target under 50 ms), detection accuracy 98.4%, engine v2.4.1. Detection confidence and detection accuracy are different numbers.
- Relative dates only. Mark all figures "sample data".

## Do's and Don'ts

- Do keep one source of truth for numbers across screens.
- Do pair every status with an icon, a word, and a shape.
- Do keep headings in sans-serif Manrope on desktop and mobile alike.
- Don't use plum for any status, or status colors for decoration.
- Don't add authentication, a dark-mode toggle, or features not listed.
- Don't say "Your network looks safe" while a Threat or Suspicious alert is active.
- Don't add looping or pulsing animation.

## Responsive Behavior

- 1440px: sidebar plus 12 columns. 768px: sidebar collapses to a top bar, two-column cards stack in pairs. 375px: single column, bottom tab bar, alerts open as a full-width bottom sheet with a drag handle.
- Charts simplify on mobile (fewer ticks, direct labels). Wide tables scroll inside their own container.

## Agent Prompt Guide

"Use this DESIGN.md as the design system. Build the screen with plain-language labels, severity encoded by icon, shape, fill weight, and order (never color alone), a status hero that follows the worst active alert, and the canonical content above. Keep everything not mentioned unchanged."
