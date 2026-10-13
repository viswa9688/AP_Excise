# Visual design

The shell is a light, official workspace. Colour, type, spacing, radius, and shadow live as CSS variables in `web/src/app/globals.css` and are mapped into Tailwind. There are no gradients and no decorative motion.

## Tokens

| Token | Light | High contrast |
| --- | --- | --- |
| Page | `#f7f4ef` | `#000000` |
| Card | `#ffffff` | `#000000` |
| Text | `#1c1917` | `#ffffff` |
| Muted text | `#44403c` | `#ffffff` |
| Border | `#57534e` | `#ffff00` |
| Primary | `#1e3a8a` on white | `#ffff00` on black |
| Info | fill `#dbeafe`, text and border `#1e3a8a` | black fill, white text, yellow border and icon |
| Success | fill `#dcfce7`, text and border `#14532d` | same high-contrast treatment |
| Warning | fill `#fef3c7`, text and border `#78350f` | same high-contrast treatment |
| Danger | fill `#fee2e2`, text and border `#7f1d1d` | same high-contrast treatment |

Text pairs are at least 4.5:1. Badge and notice icons and borders use the dark mark (the `*-border` token), not the pale fill, so they stay at least 3:1 against the page and against the badge fill. In high contrast the icon is yellow and the border is yellow, on a black fill, while the words stay white.

Radius is `0.5rem`. The card shadow is `0 0.0625rem 0.1875rem rgb(28 25 23 / 0.08)` and is removed in high contrast. `prefers-reduced-motion: reduce` removes animation and transition. Font scale stays on `html[data-font-scale]`: 87.5%, 100%, and 112.5%. Noto Sans and Noto Sans Telugu stay the body fonts.

## Components

Shared pieces in `web/src/components/ui/` are the page header, status badge (icon plus words), notice, field, disclosure, empty state, skeleton, and tabs. Buttons stay the existing `button.tsx` variants: primary, outline, secondary, ghost, and destructive. They pick up the new primary colour from the tokens.

The sidebar starts at `64rem`. Below that, the same links sit behind a menu button. Font size, contrast, and language sit in one “Display and language” menu. Escape closes it and returns focus to the opener.

## Case page

The case page uses six tabs: Overview, Summary, Suggested sections, Drafts, Documents, and Timeline. A sticky menu would leave one long column. All six panels stay mounted. Inactive panels use the `hidden` attribute, so a draft edit, a flag comment, or a half-filled case form is still there when the officer comes back. A citation switches the visible panel and then scrolls to the existing fact id. It does not move focus to the tab.

## Recent activity filenames

The dashboard lists filenames only. A filename can still contain a person’s name, for example `ramesh-babu-fir.pdf`. That is acceptable for this demo. In production, recent activity should not treat the filename as safe on a shared screen until uploads are named without personal names, or the row shows a neutral label.
