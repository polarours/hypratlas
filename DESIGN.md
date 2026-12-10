# HyprAtlas design rules

The site is an **arcade cabinet survey**, not a dashboard and not a newspaper. These rules
exist so later edits do not drift back into generic dark-SaaS or AI-slop territory.

## Identity

- Warm CRT black `#17110d`, amber P3 `#f2b84b`, mint P1 `#7cffb2`, cream `#f5e9d6`.
- One accent per element. No gradient mesh, no glassmorphism, no rounded card grid.
- Hard edges, 1px hairlines, scanline overlay, pixel labels. If a choice looks "webby"
  (soft shadows, 12px radii, purple-blue gradients), it is wrong.

## Type

- Display: Space Grotesk. Pixel: Press Start 2P. Mono: JetBrains Mono. Body: Inter.
- Pixel type only for brand, eyebrows, HUD labels, stage codes, buttons, section indices.
  Never for Chinese body copy (no CJK coverage) or long metadata.
- Chinese headings use Noto Sans CJK bold; do not force pixel Latin next to them unless the
  line is short and label-like.

## Motion

Rules adapted from Emil Kowalski's public design-engineering standards
(<https://github.com/emilkowalski/skills>, MIT); CSS is ours.

- UI motion stays under 300ms. Hover/press: 100–160ms.
- Enter/exit uses `ease-out`; movement uses `ease-in-out`; hover/color uses `ease`.
  Never `ease-in` on UI.
- Custom curve: `cubic-bezier(0.23, 1, 0.32, 1)` as `--ease-out`.
- Pressable elements get a subtle `scale(0.97)` on `:active`.
- Never animate from `scale(0)`. Opacity + slight scale/translate only.
- Prefer CSS transitions over keyframes for anything interruptible.
- Only animate `transform` and `opacity`; never layout properties.
- `prefers-reduced-motion` disables transitions and smooth scroll.
- On `hover: none` devices, remove hover lifts; no sticky hover state.
- Don't animate content that is meant to be read. The scanlines are static; no flicker,
  no blinking cursor, no ambient loops.

## Content

- Every entry carries a source URL and a date. Status is taken from the source.
- Bilingual: Chinese and English written separately, same facts.
- Generated tiles are decoration; captions are real HTML, never baked into the image.
- One primary filled amber action per screen. The second action is outline or text.

## Change discipline

When you make a visual correction, append the rule and its reason here in the same commit.
The next agent should not have to rediscover it.
