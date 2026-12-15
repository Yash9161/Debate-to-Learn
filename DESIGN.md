# DeepLearnEdu design system

Design spec for building DeepLearnEdu UI. Read this file fully before writing or changing any UI code, and re-check section 13 before reporting work as done.

> **Active theme (2026-12-14): Galaxy Crystal.** Yash asked for a "Galaxy Crystal" look, so the app now runs on a dark,
> deep-space theme with glass ("crystal") panels. This overrides the colour values in section 2 and the "no glassmorphism,
> no decorative gradients" rule in principle 4; everything else here (structure, states, accessibility, honesty) still applies.
> See "Galaxy Crystal theme" at the end of this file. The original white theme comes back by removing the `galaxy.css` link.

**In one sentence:** white-first, navy-led, electric-blue accents; a credible, calm education product where learning content, progress, and the next step are always the most prominent things on screen.

## 0. How to use this file

**Precedence** (highest first):
1. The user's explicit instructions for the current task. If they conflict with this file, follow the user and state the deviation in one line.
2. This file.
3. The existing codebase's conventions (stack, component library, file layout). Follow them for *how* to build; follow this file for *how it looks and behaves*.
4. Your own judgment, only where the above are silent. Pick the simplest option consistent with section 1, and state the assumption briefly.

**Workflow for any UI task:**
1. Identify the page or component type and apply the matching pattern in sections 7 and 8.
2. Use tokens from section 2. Never hardcode hex values, font sizes, spacing, radii, or shadows in components.
3. List the states the UI needs (loading, empty, error, disabled, success) and build all of them.
4. Verify at 360px, 768px, and 1280px widths, and with the keyboard alone, using whatever tools are available.
5. Run the checklist in section 13 and report any item you could not verify.

**Rules for resolving gaps:**
- Do not add colors, fonts, shadows, or new tokens. If something seems missing, compose from existing tokens and mention it.
- Do not copy this file's wording into the UI as visible text.
- Content honesty: never invent course data, instructors, testimonials, statistics, certifications, placement or outcome claims. If real content is unavailable, use obviously marked placeholders (for example `[Course title]`) or a clearly named sample-data fixture, and tell the user. Placeholders must never look like real facts.

## 1. Design principles

1. **Clarity over decoration.** Readable content, obvious actions, simple structure.
2. **Learning-first hierarchy.** Course titles, lesson content, progress, and next steps outrank all decorative elements.
3. **Consistency builds trust.** Same tokens, same component patterns everywhere.
4. **Low visual noise.** No glassmorphism, neon, decorative gradients, floating blobs, heavy shadows, oversized rounded cards, or ornamental animation.
5. **Responsive by default.** Every page works from 320px to large desktop.
6. **Accessible by default.** WCAG 2.2 AA: keyboard access, visible focus, sufficient contrast, semantic markup, clear error states.

Brand character: professional, modern, educational, approachable, confident. Navy carries authority; electric blue marks interaction.

## 2. Design tokens (single source of truth)

Expose these through the project's theming mechanism (CSS variables, Tailwind theme, etc.). Components reference tokens only.

```css
:root {
  /* Brand */
  --color-brand-navy: #08265F;        /* headings, brand anchors, logo navy */
  --color-brand-blue: #087BFA;        /* brand accent, progress fill, focus ring, large icons */
  --color-brand-blue-soft: #EAF3FF;   /* selected backgrounds, subtle callouts */

  /* Interactive (text-safe blue: use for anything that carries text) */
  --color-action: #0669D8;            /* primary button fill, text links, active nav text */
  --color-action-hover: #055BBD;      /* hover/pressed for action */

  /* Surfaces */
  --color-background: #FFFFFF;
  --color-surface: #FFFFFF;
  --color-surface-subtle: #F6F8FB;    /* alternate sections, app background */

  /* Text */
  --color-text-primary: #14233B;
  --color-text-secondary: #5E6B7D;
  --color-text-muted: #8490A0;        /* disabled and decorative only, never essential text */

  /* Borders */
  --color-border: #E3E8EF;            /* dividers, card outlines (decorative) */
  --color-border-control: #8490A0;    /* input and checkbox boundaries (3:1 UI contrast) */

  /* Semantic (always pair with text or icon) */
  --color-success: #16845B;
  --color-warning: #A86408;
  --color-danger: #C23B43;

  /* Focus */
  --color-focus: #087BFA;

  /* Typography */
  --font-sans: Inter, ui-sans-serif, system-ui, -apple-system,
               BlinkMacSystemFont, "Segoe UI", sans-serif;
  --fw-regular: 400;
  --fw-semibold: 600;
  --fw-bold: 700;

  /* Type scale: fluid between mobile and desktop */
  --fs-display: clamp(2rem, 1.25rem + 3.2vw, 3.5rem);   /* 32 → 56px */
  --fs-h1: clamp(1.75rem, 1.3rem + 1.6vw, 2.5rem);      /* 28 → 40px */
  --fs-h2: clamp(1.5rem, 1.2rem + 1vw, 2rem);           /* 24 → 32px */
  --fs-h3: clamp(1.25rem, 1.1rem + 0.6vw, 1.5rem);      /* 20 → 24px */
  --fs-h4: 1.25rem;     /* 20px */
  --fs-body-lg: 1.125rem; /* 18px */
  --fs-body: 1rem;      /* 16px */
  --fs-small: 0.875rem; /* 14px */
  --fs-caption: 0.75rem;/* 12px */

  /* Spacing (4px base) */
  --space-1: 4px;  --space-2: 8px;  --space-3: 12px; --space-4: 16px;
  --space-5: 20px; --space-6: 24px; --space-8: 32px; --space-10: 40px;
  --space-12: 48px; --space-16: 64px; --space-20: 80px; --space-24: 96px;

  /* Shape */
  --radius-control: 6px;   /* buttons, inputs */
  --radius-card: 10px;
  --radius-panel: 12px;    /* largest radius allowed on ordinary content */
  --radius-pill: 999px;    /* status chips only */

  /* Elevation: menus, popovers, dialogs only */
  --shadow-sm: 0 1px 3px rgba(15, 35, 65, 0.06);
  --shadow-md: 0 8px 24px rgba(15, 35, 65, 0.10);

  /* Layout */
  --content-max-width: 1280px;
  --page-gutter: 16px;     /* 24px from 768px, 32px from 1024px */
  --header-height: 72px;   /* desktop */

  /* Motion */
  --duration-fast: 120ms;
  --duration-base: 160ms;
  --duration-slow: 200ms;
}

@media (min-width: 768px)  { :root { --page-gutter: 24px; } }
@media (min-width: 1024px) { :root { --page-gutter: 32px; } }
```

Breakpoints (CSS cannot use variables in media queries; use these literals): `480px`, `768px`, `1024px`, `1280px`. Write mobile-first (`min-width`).

## 3. Color rules

| Token | Use for | Never use for |
|---|---|---|
| `brand-navy` | Headings, logo, brand anchors | Large background fills |
| `brand-blue` | Progress fill, focus ring, icons 24px+, decorative accents | Text, or backgrounds behind white text (contrast is 4.0:1, below AA) |
| `action` / `action-hover` | Primary button fill, text links, active nav, selected-state text | Long paragraphs |
| `brand-blue-soft` | Selected rows/tabs, subtle callouts (sparingly) | Page backgrounds |
| `surface-subtle` | Alternating sections, app background | Card fill on top of itself |
| `text-primary` | Body copy, most headings | n/a |
| `text-secondary` | Supporting copy, metadata | n/a |
| `text-muted` | Disabled controls, decorative marks | Placeholders, metadata, anything the user must read |
| `border` | Dividers, card outlines | Input boundaries |
| `border-control` | Input, select, checkbox, radio boundaries | Decorative dividers |
| `success` / `warning` / `danger` | Status text, icons, borders | Decoration |

Rules:
- White is the dominant canvas.
- Do not introduce other accent colors without a semantic purpose.
- Never communicate status by color alone; pair with text or an icon.
- Placeholder text uses `text-secondary`, and is never the only label.

Verified contrast on white (WCAG ratios): navy 14.5, text-primary 15.8, text-secondary 5.4, action 5.2 (white text on it: 5.2), success 4.7, warning 4.7, danger 5.3, brand-blue 4.0 (fine for 3:1 non-text UI only), text-muted 3.2 (non-essential only). `action` on `brand-blue-soft` is 4.7. Re-check any new foreground/background pairing.

## 4. Typography

Font: Inter via `--font-sans`, loaded with `font-display: swap`, system fallback retained.

| Style | Size token | Weight | Line height |
|---|---|---|---|
| Display | `--fs-display` | 700 | 1.08 |
| H1 | `--fs-h1` | 700 | 1.15 |
| H2 | `--fs-h2` | 700 | 1.2 |
| H3 | `--fs-h3` | 600 | 1.25 |
| H4 | `--fs-h4` | 600 | 1.3 |
| Body large | `--fs-body-lg` | 400 | 1.6 |
| Body | `--fs-body` | 400 | 1.6 |
| Small | `--fs-small` | 400 | 1.5 |
| Caption | `--fs-caption` | 400 | 1.4 |
| Label, button | `--fs-small` or `--fs-body` | 600 | 1.3 |

Rules:
- Use only the three weights 400, 600, 700.
- Sentence case for headings, buttons, navigation, and labels. No all-caps headings.
- Constrain reading text to about 60–75 characters (`max-width: 65ch`).
- Build hierarchy with size and weight, not color alone.
- Heading levels are semantic and sequential (one `h1` per page); never pick a level for its size. Style the element with a class instead.

## 5. Layout and spacing

- Container: centered, `max-width: var(--content-max-width)`, horizontal padding `var(--page-gutter)`.
- Grid: 12 columns on desktop, 8 on tablet, 4 on mobile.
- Section vertical padding: `space-16` on desktop, `space-10` on mobile.
- Use only spacing tokens (multiples of 4px). No arbitrary pixel values.
- Prefer subtle `1px` borders over shadows. Use shadows only for menus, popovers, and dialogs.

| Breakpoint | Width | Guidance |
|---|---|---|
| Small mobile | < 480px | Single column, compact nav, full-width primary actions where useful |
| Mobile | 480–767px | Single column, controlled spacing |
| Tablet | 768–1023px | Two columns where text stays readable |
| Desktop | 1024–1279px | Full navigation, multi-column |
| Large desktop | ≥ 1280px | Centered container; do not stretch text |

Responsive requirements:
- No horizontal page overflow at any width (test narrow, down to 320px).
- Tables become stacked layouts or scroll inside their own container.
- Course cards reflow cleanly; forms stay usable by touch (tap targets at least 44px).
- Navigation never overlaps the logo or account controls.

## 6. Brand and logo

- Use the supplied logo asset as the primary brand asset. **Never redraw, recreate, approximate, stretch, skew, rotate, recolor, or apply effects to it.** If no logo file is available, leave a clearly labelled slot, use the text wordmark "DeepLearnEdu" as a temporary stand-in, and tell the user.
- Full horizontal lockup in the desktop header and footer; DLE symbol alone for favicon, app icon, and narrow mobile header (only if a clean symbol asset exists).
- Place on white or a very light neutral. On dark surfaces use an approved reversed asset, never a CSS filter.
- Clear space around the logo of at least the height of the "D" in the wordmark.
- Never place it over busy imagery or low-contrast backgrounds.

## 7. Navigation

**Desktop header:** white, subtle bottom border, height `--header-height`. Logo left, primary navigation beside it or centered, account actions right, one primary CTA in the action style. One navigation bar only unless the product truly needs more.

**Mobile header:** compact logo or DLE mark left; menu button right with an accessible name. Navigation opens in a drawer or full-width panel with focus management (focus moves in, Escape closes, focus returns to the trigger). Keep the single most important action visible.

**Behavior:** mark the current page (`aria-current="page"` plus a visual cue that is not color alone). Use descriptive labels, not "More" for key destinations. Fully keyboard operable. No hover-only menus.

## 8. Page patterns

Implement only the pages the product scope requires. Use these as defaults.

### 8.1 Home / landing
Order: header → hero → learning categories → featured courses → how it works → benefits/features → testimonials (only authentic, approved) → final CTA → footer (essential links, contact, legal).

Hero: outcome-focused headline, two or three short lines of supporting copy, one dominant primary CTA and one secondary CTA, and a visual that shows the real product. No generic stock photos, abstract AI imagery, floating shapes, or mock dashboards that do not match real functionality.

### 8.2 Course listing
Page title with a short explanation; search and filters (subject, level, duration) only where the product supports them; consistent course cards showing meaningful metadata only; loading, empty ("No courses found"), and error states; preserve filters when the user returns from a course where practical.

### 8.3 Course detail
Hierarchy: title and concise summary → instructor (only if available) → level, duration, language, prerequisites (only if verified) → one clear enroll/continue action → outcomes → syllabus → FAQs → related courses (if available).

### 8.4 Student dashboard
Welcome heading and brief summary; "Continue learning" is the focal area; progress shown as both a visual and text; upcoming tasks or recent activity only if supported; quick links to active courses. No decorative charts or metrics that do not support a real task.

### 8.5 Lesson workspace
Lesson content central and readable; predictable previous/next navigation; course and module context visible; accessible progress display; supplementary resources easy to find; video, text, code, and downloads work on mobile. No interrupting pop-ups.

### 8.6 Authentication
Focused, uncluttered layout; short forms with visible labels; clear validation and recovery guidance; password visibility toggle; never placeholder-only labels; error messages must not expose sensitive implementation details.

## 9. Components

Every interactive component needs: default, hover, focus-visible, active/pressed, disabled, and (where relevant) loading, error, and success states.

**Buttons**
- Primary: fill `action`, white text, hover `action-hover`; height 44–48px; radius `radius-control`. One primary per section; never several competing primaries in a compact area.
- Secondary: white fill, navy text, `border`, hover fill `surface-subtle`.
- Text button: no fill, `action` text, for low-emphasis actions such as "View all".
- Labels are action-oriented ("Explore courses", "Continue learning"). Prevent duplicate submission while a request is in flight (disable and show loading state, keep the accessible name).

**Cards:** white, `1px` `border`, `radius-card`, padding 20–24px, shadow only if needed. Clear title, supporting info, one obvious action. Make the whole card clickable only when it contains no conflicting nested controls (use a single stretched link on the title).

**Inputs:** min height 44px, white, `border-control` boundary, visible label above, brand-blue focus ring, inline validation below the field, correct `type` and `autocomplete`. Errors are never conveyed by a red border alone: add icon and message text, and link the message with `aria-describedby`.

**Badges and status chips:** compact, short explicit labels ("In progress", "Completed"), semantic colors with icon or text, `radius-pill` allowed here only. Never decorative.

**Progress:** neutral track, `brand-blue` fill, and a text value such as "6 of 10 lessons" alongside. Use a real `progressbar` role or `<progress>` with an accessible name.

**Icons:** one family (Lucide), outline style, consistent stroke and size. Icon-only controls need accessible names. Do not mix emoji, 3D, filled-illustration, and outline icons.

## 10. Imagery, motion, and focus

**Imagery:** prefer real course screenshots, learning content, and purposeful product visuals; consistent aspect ratio per content type; restrained blue accents in illustrations; meaningful alt text for informative images and `alt=""` for decorative ones; text stays readable near imagery.

**Motion:** communicates state, never decorates. Transitions 120–200ms on color, border, opacity, shadow, or small position changes. No parallax, continuous floating, large animated gradients, or heavy scroll animation. Skeletons only when they convey real loading structure. Give immediate feedback after actions (saved, submitted).

```css
.interactive {
  transition:
    background-color var(--duration-base) ease,
    border-color var(--duration-base) ease,
    color var(--duration-base) ease,
    box-shadow var(--duration-base) ease;
}

:focus-visible {
  outline: 2px solid var(--color-focus);
  outline-offset: 2px;
  /* Optional soft halo; never use as the only indicator */
  box-shadow: 0 0 0 4px rgba(8, 123, 250, 0.2);
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    scroll-behavior: auto !important;
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
  }
}
```

## 11. Content and UX writing

Concise, direct, supportive. Examples: "Explore courses", "Continue learning", "Your progress", "No courses found", "Your changes have been saved".

Avoid: "Click here" and other vague links, unsupported outcome/certification/placement/instructor claims, exclamation-mark overuse, long paragraphs in cards, placeholder text in production. Link text describes its destination.

All course data, testimonials, instructor details, metrics, and platform claims come from verified product content (see section 0).

## 12. Accessibility (WCAG 2.2 AA)

- Semantic landmarks (`header`, `nav`, `main`, `footer`) and a logical heading order.
- Complete keyboard operation with visible focus on every interactive element; no keyboard traps.
- Text contrast 4.5:1 (3:1 for large text); UI boundaries, icons, and focus indicators 3:1. Use section 3's pairings.
- Every input has a programmatically associated label; icon-only controls have accessible names.
- Announce important dynamic updates (form errors, save confirmations, loading results) with live regions.
- Captions or transcripts for learning media where available.
- Never rely on color, animation, or position alone to convey meaning.
- Do not use hover-only interactions.

## 13. Do not

- Glassmorphism, blurred panels, excessive gradients, neon effects.
- Decorative blobs or floating shapes.
- Oversized rounded cards on every section; large shadows on ordinary containers.
- Inconsistent button styles or multiple unrelated accent colors.
- Generic AI-generated dashboard graphics unrelated to real functionality.
- Fake testimonials, statistics, or course information.
- Layouts that look good on desktop but break on mobile.
- White text on `brand-blue`; `brand-blue` or `text-muted` as text color; input borders in `border`.

## 14. Definition of done

Verify each item with the tools available and say plainly which you could not check.

- [ ] Logo used as supplied (or a labelled slot reported to the user); no redrawn versions.
- [ ] Only tokens from section 2 in use; no raw hex, font-size, or pixel spacing values in components.
- [ ] Navy / blue / white / neutral palette applied per section 3; no new accent colors.
- [ ] Layout works at 360, 768, and 1280px with no horizontal overflow.
- [ ] All navigation, controls, and links work; no dead buttons or broken links.
- [ ] Loading, empty, error, disabled, and success states implemented where applicable.
- [ ] Forms have visible labels, validation, and accessible error feedback.
- [ ] Keyboard-only navigation works; focus is always visible.
- [ ] Contrast and semantics meet WCAG 2.2 AA.
- [ ] No placeholder copy, invented metrics, or fake content presented as real.
- [ ] No console errors; build, lint, and type checks pass if the project has them.
- [ ] Every visual supports a real product purpose.

The goal is not to make every section impressive. It is to make learning content easy to discover, understand, and use.

---

## Appendix: how this spec is implemented (DeepLearnEdu codebase)

Added 2026-12-10 when the spec was adopted (branch `redesign/brand`). The sections above are the spec as supplied, unchanged.

- **Tokens:** section 2 is copied verbatim into `frontend/css/app.css`. Components reference only these tokens. A second, clearly marked block holds values *composed* from them, with no new colours: tinted state washes and borders made with `color-mix()`, control heights (44px, 36px compact on fine pointers), the 64px phone header, and the sidebar width. Bootstrap 5.3 variables are mapped onto the tokens. JavaScript that needs concrete colours (Chart.js, the knowledge-graph SVG) reads them with `DLE.token("--color-…")`, so there are no hex values in the JS.
- **Logo (section 6):** the supplied file is kept unaltered at `frontend/assets/brand/deeplearnedu-logo-original.webp`. `logo.webp` (header and footer) and `logo-symbol.webp` (the DLE symbol, for headers below 480px), plus `favicon.png` and `apple-touch-icon.png`, are crops and proportional resizes of it, with no redrawing or recolouring. Clear space: the wordmark "D" is 48.5% of the crop height. The logo is 36px tall in the 72px header (largest size that keeps the clear space is 39px) and 32px in the 64px phone header.
- **Font:** Inter 400/600/700 (Latin), vendored from `@fontsource/inter` 5.3.1 (OFL) in `frontend/assets/vendor/inter-5.3.1/`, `font-display: swap`, system fallback kept.
- **Icons:** Lucide 1.89.0 (ISC), an SVG sprite of only the icons used, in `frontend/assets/vendor/lucide-1.89.0/`, via `DLE.icon(name)`.
- **Approved deviations:**
  1. **Navigation (section 7).** Signed-in pages keep a grouped side navigation under the header, because admins have 13 destinations and faculty 10. It becomes a drawer on phones, with the menu button on the right. Students have one page, so they get no drawer and use tabs or a bottom bar instead.
  2. **Home hero (8.1).** There is no product visual yet: a screenshot of the app would show only the real catalogue and empty states. The hero is text plus the live system status. Categories, featured courses and testimonials are left out: the app has no public catalogue, and there are no approved testimonials.
  3. **Breakpoints.** The spec's 480/768/1024/1280px drive the page gutter, header height, logo size and home-page sections. Rules that must line up with Bootstrap components keep Bootstrap's 576/992px: the side drawer (`offcanvas-lg`) and stacked tables on phones. The grid utility classes in page scripts also keep Bootstrap's breakpoints.
  4. **Compact controls.** Buttons inside table rows use a 36px height on mouse and trackpad screens and 44px on touch screens (`pointer: coarse`). All other controls are 44px or taller.
- **Checks used** (scripts in `docs/ui-audit/phase4`, `docs/ui-audit/phase5`): axe on every page at 320/360/375/768/1280/1440px and on every tab, menu and dialog; keyboard checks; save-flow, upload and dialog tests on a database copy; Lighthouse.

### Landing page (index.html), built from the supplied reference (2026-12-10)

Taken from the reference: the layout (header with section links, pill, two-column hero, four step cards with arrows, key-benefits panel, closing panel, four-column footer), the icon tiles and the wording of the sections. Changed on purpose:
- **No dashboard preview.** The reference shows a mock student dashboard with invented figures (CGPA, credits, a course and a "92% match"). The hero shows a panel of the real catalogue figures instead, read from `GET /api/public/catalogue` (courses, weekly lessons, courses per source, the date of the last collection, and how many a person has checked). With no courses it shows an empty state; if the request fails, an alert with "Try again".
- **Left out because they do not exist:** "Watch Demo", "Get Started Free" (accounts are created by an administrator, so the single primary action is "Sign in"), About and Contact pages, and social-media links.
- **Spec rules kept:** no decorative blobs or gradients, borders instead of shadows, and the closing panel is white with a blue top rule rather than a navy banner (navy is not used for large fills).
- **Claims kept honest:** the fourth step says feedback is "kept for evaluation", because weight updates from feedback are off by default.


- **Reference only:** `docs/design-reference/discord-DESIGN.md` (generated by `npx getdesign add discord`) is kept for ideas such as button and card patterns. It is not the active design: this file stays white-first, navy and blue, without gradients.

## Galaxy Crystal theme (active since 2026-12-14)

Asked for by Yash ("Galaxy Crystal theme, attractive, responsive and user friendly, full UI A to Z"). It is a layer on top of
this spec, not a rewrite of it:

- **Where:** `frontend/css/galaxy.css`, linked after `app.css` on every page; every page has `<html data-bs-theme="dark">` so
  Bootstrap's own parts (select caret, close button, option lists) are drawn for a dark background. `app.css` is unchanged,
  and the tokens keep their names: galaxy.css only gives them dark values, so Chart.js and the knowledge-graph SVG (which read
  tokens through `DLE.token`) follow without per-page changes. A test (`backend/tests/test_theme.py`) checks every page.
- **Look:** a fixed deep-space sky: violet, magenta and cyan nebula clouds, a milky-way band and a tiled CSS star field that
  twinkles. In front of it (decorative `<div class="galaxy-sky" aria-hidden="true">` at the top of every `<body>`): a ringed
  gas giant, a cratered moon, a small ice planet, a slowly turning spiral galaxy and four shooting stars that cross the sky
  every 11 to 17 seconds. The artwork is four local SVG files in `frontend/assets/galaxy/` (no remote images, no JavaScript).
  On signed-in pages the planets and galaxy are dimmer, so tables and forms keep the attention. Panels are frosted glass with a thin violet-to-cyan "facet" line on top; the primary button is a
  violet-to-teal crystal gradient; headings, figures and page titles use a pale lavender-to-cyan gradient; the active
  navigation item glows. On the home page the four "How it works" steps are numbered 01 to 04 ("zero to hero").
- **Logo:** the supplied navy logo is shown unaltered on a light crystal plate so it stays readable on the dark header.
- **Motion:** content rises in over 420ms, stars twinkle, planets drift, the galaxy turns, shooting stars cross. All of it
  stops with `prefers-reduced-motion` (shooting stars are then hidden).
- **Glass over planets:** panels sit on an 82%-opaque violet base, so even with the brightest part of a planet behind a
  panel, secondary text stays at 4.96:1 or more and links at 4.89:1 or more. Text that sits straight on the sky gets a soft dark
  halo (`text-shadow`).
- **Fallbacks:** browsers without `backdrop-filter` get near-opaque panels; Windows high-contrast mode drops the gradient text.
- **Contrast (WCAG 2.2 AA),** measured against the sky and a panel (values for an empty sky; see "Glass over planets" for the worst case):

  | Text | Value | On sky `#08051C` | On a panel `#211940` |
  |---|---|---|---|
  | Primary text | `#EEF2FF` | 17.9:1 | 14.7:1 |
  | Secondary text | `#AAB4D8` | 9.8:1 | 8.0:1 |
  | Muted (decorative only) | `#7F8AB3` | 5.9:1 | 4.8:1 |
  | Links / action text | `#9DB0FF` | 9.6:1 | 7.9:1 |
  | Success / warning / danger | `#4ADE80` / `#FBBF24` / `#FB7185` | 11.5 / 12.0 / 7.4 | 9.4 / 9.8 / 6.1 |
  | Control borders (3:1 needed) | `#6B76A3` | 4.5:1 | 3.7:1 |
  | White on primary button, every gradient stop | `#6D28D9` to `#0E7490` | | 5.4:1 or more |

  axe-core (WCAG 2.0/2.1/2.2 A and AA) was run on all 25 pages at 1280px and 360px: one finding, on the course catalogue
  page at 360px (`scrollable-region-focusable`), which exists without the theme too.

### Theme picker (2026-12-14)

A "Theme" button in every header (`frontend/js/theme.js`, loaded in `<head>` so there is no flash) offers four skies. The
choice is stored in this browser only (`localStorage`, key `dle-theme`) and never sent to the server.

| Theme | What it looks like | How it is built |
|---|---|---|
| Galaxy (default) | violet and magenta nebula, planets, spiral galaxy, shooting stars | `galaxy.css` |
| Starry night | deep blue sky, swirling light, golden stars and moon | `galaxy.css`, `html[data-theme="starry"]` rules |
| Moon | pure black, a silver moon, white stars, monochrome buttons | `galaxy.css`, `html[data-theme="moon"]` rules |
| Sky | light theme, daytime sky with sun and drifting clouds | `galaxy.css` switched off, `sky.css` (all rules scoped to `html[data-theme="sky"]`); secondary text `#475467` and links `#0A4FA8` so they pass 4.5:1 on the bluest part of the sky |

Pages with charts or the knowledge graph reload when the theme changes, because those read their colours once when drawn.
axe-core (WCAG 2.0/2.1/2.2 A and AA) was run on all 25 pages at 1280px and 360px in each of the four themes: the only finding
is the existing `scrollable-region-focusable` on the course catalogue page at 360px.

### Home page "Inside the AI engine" (2026-12-14)

Six stages, each describing what the code really does, with the library that does it: PyMuPDF extraction (faculty approve
the draft), all-MiniLM-L6-v2 384-dimension sentence embeddings computed locally, cosine similarity with configurable bands
checked against faculty labels (scikit-learn), topic mastery with "Insufficient evidence" instead of CGPA guesses, the
NetworkX knowledge graph, and explained heuristic ranking with a confidence that is not a probability. Feedback is
described as stored for evaluation, with the bounded weight update off until switched on (SYN-23), as `docs/STATUS.md` states.
