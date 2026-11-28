# Brand notes (Arbio look)

Ticketanic is built for Arbio's challenge, so the UI follows Arbio's public site. We do not use Arbio's logo. The header says "Ticketanic for Arbio".

Sources (read 2026-11-28): https://arbio.com/en (copy), https://arbio.com/dist/assets/main-BEICXDXW.css (tokens).

| Token | Arbio value | Ticketanic |
|---|---|---|
| Brand | `--color-brand: #ddf299` (lime, used as highlight background) | `--brand`, always with dark text |
| Ink | `--color-dark-100: #121212` | `--ink`, primary buttons |
| Surfaces | `#fff` page, `--color-light-80: #f3f3f3` cards, `--color-light-60: #e2e2e2` secondary buttons | same |
| Muted text | `--color-light-20: #939393` | `#6b6b6b`, because #939393 on white is 3.1:1 (fails WCAG AA) |
| Divider | `rgba(18,18,18,.1)` | `--line` |
| Dark mode | `.dark`: `#161616` page, `#212121` cards | used for `prefers-color-scheme: dark` |
| Radius | `--radius-card: 1.25rem`, buttons `--radius-lg: .5rem` | same |

Type: Arbio uses Neue Haas Grotesk Display (headings), Inter Variable (body), Monument Grotesk Mono (buttons, labels). The first and last are paid fonts, so we use Inter Tight, Inter and Geist Mono from Google Fonts via `next/font`.

Buttons: 40px high, 8px radius, mono uppercase 14px, hover is an inset 10% tint. Primary is ink on white, secondary is light grey.

Layout: light, white, a lot of space, flat (no shadows), grey cards with no border. Icons are text arrows (→, ↗).

Copy: short pairs of plain sentences ("Less effort. More transparency.", "AI in the background. People in the foreground.").

Severity colours are ours (Arbio has none): soft tint with dark text, all ≥ 4.8:1.
