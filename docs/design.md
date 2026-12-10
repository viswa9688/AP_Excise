# Visual design

The workspace is a light, official interface with a navy sidebar and a saffron accent. Colour, type, spacing, radius, and shadow live as CSS variables in `web/src/app/globals.css` and are mapped into Tailwind. Gradients and glows are decorative only (the dashboard banner, login panel, and header strips). They are hidden in high contrast. Motion is limited to hover lifts, menu and tab-panel fades, and loading shimmer, and `prefers-reduced-motion: reduce` removes all of it. Page content never fades in, so a throttled animation cannot leave a page half-visible.

## Tokens

| Token | Light | High contrast |
| --- | --- | --- |
| Page | `#f3f5f9` | `#000000` |
| Card | `#ffffff` | `#000000` |
| Raised inset | `#f8fafc` | `#000000` |
| Text | `#0f172a` | `#ffffff` |
| Muted text | `#475569` | `#ffffff` |
| Border (decorative card edge) | `#e1e6ee` | `#ffff00` |
| Input edge | `#7b879b` | `#ffff00` |
| Focus ring | `#2563eb` | `#ffffff` |
| Primary | `#1d3a8f` on white | `#ffff00` on black |
| Brand accent | `#f59e0b` (decoration and sidebar marks only, never body text on white) | `#ffff00` |
| Sidebar | `#0b1838`, text `#e2e8f0`, muted `#94a3c4` | black, white text, yellow marks |
| Info | fill `#e8f0fe`, text `#1e3a8a`, mark `#1d4ed8`, edge `#bfd3fb` | black fill, white text, yellow mark and edge |
| Success | fill `#e6f6ec`, text `#14532d`, mark `#15803d`, edge `#b7e4c7` | same high-contrast treatment |
| Warning | fill `#fdf3e1`, text `#78350f`, mark `#b45309`, edge `#f6d8a8` | same high-contrast treatment |
| Danger | fill `#fdecec`, text `#7f1d1d`, mark `#b91c1c`, edge `#f5c2c2` | same high-contrast treatment |

Text pairs are at least 4.5:1. `--border` is a soft edge for cards and dividers and is not relied on to find a control. Form controls use `--input`, which is at least 3:1 against the card. Badge and notice icons use the `*-border` mark colour. Badge and notice outlines use the softer `*-edge` colour.

Radius is `0.75rem`. Cards use a two-layer shadow (`--shadow`), and hover and popovers use `--shadow-lg`. Both are removed in high contrast. Font scale stays on `html[data-font-scale]`: 87.5%, 100%, and 112.5%. Noto Sans and Noto Sans Telugu stay the body fonts.

## Components

Shared CSS classes in `globals.css`:

- `.surface` is a card.
- `.surface-inset` is a nested panel.
- `.surface-link` lifts on hover.
- `.field` is a 44px form control with a custom select chevron.
- `.eyebrow`, `.section-title`, and `.icon-tile` handle small labels, section headings, and icon tiles.

Plain links inside `main` and data tables get a shared style from the base layer.

Shared pieces in `web/src/components/ui/` are the page header (optional icon and description), status badge (pill with icon plus words), notice (left accent bar), field, disclosure (chevron), empty state (icon), skeleton (shimmer), and tabs (segmented control). Buttons keep the existing `button.tsx` variants: primary, outline, secondary, ghost, and destructive. The default size is 44px tall.

The sidebar starts at `64rem` and is sticky. Below that, the same links sit behind a menu button. The header is sticky with a blurred background. Font size, contrast, and language sit in one “Display and language” menu. Escape closes it and returns focus to the opener.

## Case page

The case page uses six tabs: Overview, Summary, Suggested sections, Drafts, Documents, and Timeline. A sticky menu would leave one long column. All six panels stay mounted. Inactive panels use the `hidden` attribute, so a draft edit, a flag comment, or a half-filled case form is still there when the officer comes back. A citation switches the visible panel and then scrolls to the existing fact id. It does not move focus to the tab.

## Recent activity filenames

The dashboard lists filenames only. A filename can still contain a person’s name, for example `ramesh-babu-fir.pdf`. That is acceptable for this demo. In production, recent activity should not treat the filename as safe on a shared screen until uploads are named without personal names, or the row shows a neutral label.
