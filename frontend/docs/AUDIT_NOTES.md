# Accessibility & Dark Mode Audit Notes

## Accessibility (a11y)

### Semantic HTML & ARIA

- All interactive components use semantic HTML elements (`<button>`, `<dialog>`, `<nav>`, `<main>`, `<form>`, `<label>`)
- ARIA attributes are managed by Radix UI / Base UI primitives (dialogs, popovers, dropdowns, tooltips)
- Custom components extend primitive behaviors rather than re-implementing ARIA patterns
- Form inputs are associated with visible labels via `<label htmlFor>` or `aria-label` where appropriate
- Status badges use `role="status"` or `aria-live="polite"` for dynamic content

### Focus Management

- Modal dialogs trap focus within themselves (handled by Base UI `<Dialog>`)
- Popovers and dropdowns return focus to trigger on close
- Skip-to-content link available in the root layout
- Focus indicators use visible `:focus-visible` outlines via Tailwind ring utilities

### Keyboard Navigation

- All interactive elements reachable via Tab
- Dialogs dismiss with Escape
- Dropdowns and menus support arrow-key navigation (Radix/Base UI)
- Data tables support keyboard row focus and action shortcuts
- Composer supports Enter to send, Shift+Enter for newline

### Color Contrast

- Design tokens use oklch color space with lightness values tuned for WCAG AA contrast
- Dark mode tokens independently verified for minimum 4.5:1 text contrast ratio
- Status colors (success/warning/error) meet contrast requirements in both themes
- Focus rings use high-contrast border colors distinct from background

### Remaining Manual Steps

> Full WCAG 2.1 AA conformance requires manual verification:
>
> - Run Lighthouse accessibility audit on all routes (target: ≥ 95)
> - Run `axe-core` browser extension — verify zero critical/serious violations
> - Manual screen reader walkthrough (NVDA + Firefox, VoiceOver + Safari)
> - Verify all images/icons have appropriate alt text or are marked decorative
> - Test with 200% zoom and reduced motion preferences

## Dark Mode

### Implementation

- Theme managed by `next-themes` with `ThemeProvider` wrapping the app
- CSS variables switch between light and dark token sets on `[data-theme]` or `.dark`
- All color references use design tokens (`bg-background`, `text-foreground`, etc.) — no hardcoded colors
- Images and illustrations use `dark:` variant or CSS filter where applicable

### QA Status

All major pages have been built with dark mode in mind. Full visual QA requires:

- Screenshot comparison tool (e.g., Chromatic, Percy) or manual review
- Verify no white flashes on route transitions
- Verify correct theme persistence across sessions
- Check third-party embeds (Monaco editor, Stripe Elements) respect the theme

## Empty, Loading, and Error States

### Convention

Every data list and mutation point follows this pattern:

1. **Loading**: Skeleton loaders or spinner with `aria-busy="true"`
2. **Empty**: Illustrated empty state with descriptive message and optional CTA
3. **Error**: Error card/banner with retry button, reported to Sentry

### Verified Locations

- Conversation list, message list
- User table, roles list
- Knowledge base document table, chunk viewer
- Prompt list, version sidebar
- Analytics charts (per-chart empty states)
- Notification tray and full page
- Log table
- Billing invoices table
- System health grid (admin)

## Observability

- **Sentry** (`lib/observability/sentry.ts`): Client + server error tracking, conditional init
- **PostHog** (`lib/observability/posthog.ts`): Product analytics, opt-out in development
- Both are no-ops when env vars are not configured — will not break the build
