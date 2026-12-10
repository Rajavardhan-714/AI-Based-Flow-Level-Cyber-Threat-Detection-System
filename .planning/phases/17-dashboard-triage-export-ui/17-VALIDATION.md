---
phase: "17"
slug: "dashboard-triage-export-ui"
status: draft
nyquist_compliant: false
wave_0_complete: false
created: "2026-12-08"
---

# Phase 17 — Validation Strategy

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | Vitest 2.1.4 + `@testing-library/react` 16.0.1 |
| **Quick run command** | `npm --prefix frontend test -- src/services/api.capture.test.ts src/components/AlertTriagePanel.test.tsx src/screens/screens.capture.test.tsx` |
| **Full suite command** | `npm --prefix frontend run typecheck; npm --prefix frontend run check:classes; npm --prefix frontend test; npm --prefix frontend run build` |

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 17-01-01 | 01 | 1 | UI-01, UI-02 | unit | `npm --prefix frontend test -- src/services/api.capture.test.ts` | ❌ W0 | ⬜ pending |
| 17-01-02 | 01 | 1 | UI-01, UI-03 | component | `npm --prefix frontend test -- src/screens/screens.capture.test.tsx` | ❌ W0 | ⬜ pending |
| 17-02-01 | 02 | 2 | UI-02, UI-03 | component | `npm --prefix frontend test -- src/components/AlertTriagePanel.test.tsx` | ❌ W0 | ⬜ pending |
| 17-02-02 | 02 | 2 | UI-01, UI-02, UI-03 | suite + gates | `npm --prefix frontend run typecheck; npm --prefix frontend run check:classes; npm --prefix frontend test; npm --prefix frontend run build` | ✅ | ⬜ pending |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] No watch-mode flags
- [ ] Zero new `package.json` dependencies
- [ ] `nyquist_compliant: true` set in frontmatter
