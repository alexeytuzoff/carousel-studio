# SVG charts and inline illustrations

## Data charts (`chart`)
- **bar**: up to six nonnegative quantities with comparable units and a common zero; data rows have label/value, chart can set unit.
- **comparison**: up to four paired observations; rows have left/right, chart can set left_label/right_label. Use matched criteria and name both columns.
- **timeline**: three to five dated milestones; rows have when/label. Source temporal relationships rather than implying causation.
- **kpi_grid**: two to four metrics; rows have label/value and optional unit. Include a denominator or baseline where material.

## Freeform vector schematics (`svg_inline`)
- Use `svg_inline` (≤ 32 KB UTF-8) for technical diagrams, architectural flows, callouts, and custom vector icons when structured `chart` templates do not fit.
- Root `<svg>` must declare a positive `viewBox` (e.g. `viewBox="0 0 840 420"`). Prefer theme CSS variables (`var(--fg)`, `var(--accent)`, `var(--muted)`, `var(--panel)`, `var(--rule)`) so illustrations adapt to dark/light themes.
- Strict allowlist sanitization rejects `<script>`, `<style>`, `<foreignObject>`, `<image>`, `<animate*>`, `on*` handlers, `<!DOCTYPE`/`<!ENTITY`, and external URLs; only local `#id` gradient/clip/marker references are allowed.
- Do not combine `svg_inline` with `chart` or with `framed`/`split_top` images on the same slide (`cover_bg` background is permitted).

Do not replace missing numbers with zero, combine unlike units, or present ordinal comparisons as quantities. Prefer a short evidence-backed caption and useful alt text to decoration.
