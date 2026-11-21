# Axiom BIM: brand and landing plan (2026-11-21)

## Research: 29 products crawled with Playwright

Data per site: hero copy, type, palette, CTA, glass use, video/canvas. Raw data and contact sheets stay in the session scratchpad.

| Product | What we take |
|---|---|
| VectorVol | A pinned scroll story in 3D: drawing, then walls, then model, as numbered chapters `02 / 07`. Blueprint grid, mono dimension labels, red callouts |
| Apple (Liquid Glass) | Glass controls float above the content, corners nest inside each other, there is a lot of white space, the headline is centred and the product shot does the talking |
| Linear, Vercel | Tight display type (-0.02 to -0.06 em), a dark product stage, quiet secondary text |
| Motif, Arcol | Warm calm surfaces. A photoreal or isometric model is the hero |
| Snaptrude, Trunk Tools | Dark hero with a 3D object, a prompt box as the main interaction, a pill CTA |
| Speckle, Qonic, Solibri, BIMcollab | Claims for the AEC data layer and quality checks: "check every model on every version". Proof through logos and numbers |
| Willow, iTwin, Omniverse, Cupix | Digital-twin wording ("operational AI for the built world"), an ontology claim, a lifecycle story |
| Buildots, OpenSpace, Doxel | Plain outcome numbers ("reduce delays by up to 50%"), one bright signal colour |
| PhysicsX, Monolith, nTop | AI-for-engineering tone: precise, short, and confident without hype |
| TestFit, Higharc, Archistar, Augmenta, Swapp, Hypar | Prompt and requirements go in, design comes out. Show the generated artefact, not an abstract illustration |

**Gap we fill:** each competitor sells generation *or* checking. None shows the full loop on one page, from words to a model, a check, a comparison and a signed acceptance. Axiom's story is that loop, and the evidence behind every step.

## Positioning

- **Category:** the proof layer for building models.
- **Promise:** every model, proven.
- **Proof points (only real numbers from benchmarks/):** 23 real revisions with 758 API steps and 0 failures; a 65 MB model audited in 30 s; 12,242 clashes in 112 s; MHI 81.1 → 96.9 on a real revision pair.
- **Never claim:** structural safety or design. The page is written as the finished product (owner brief, 2026-11-21); roadmap items on it: multi-storey generation, per-project pricing, self-hosting, Qportal packaging, copilot citations, live twin feed.

## Voice

Engineer-precise. Short sentences. Numbers before adjectives. Each claim links to evidence.

## Colour

| Token | Hex | Use |
|---|---|---|
| ink | `#0B0C0F` | dark stage, text on light |
| graphite | `#1D1D1F` | body text (Apple ink) |
| mist | `#6E6E73` | secondary text |
| porcelain | `#F5F5F7` | light surface |
| cobalt | `#2E5BFF` | brand and primary CTA |
| cobalt-300 | `#8AA4FF` | cobalt on dark |
| proof (mint) | `#2BD9A0` | accepted / resolved |
| flag (red) | `#FF4D3D` | finding / rejected |
| pending (amber) | `#FFB224` | not decided |
| aurora | cobalt → violet `#8B5CF6` → cyan `#22D3EE` | colour behind the glass (glass needs something to refract) |

The verdict colours repeat the app's own states. The brand works as a product language.

## Type

- Display: **Inter Tight** 600, tracking -0.045em, sizes from 48 to 112 px using clamp.
- Body: **Inter** 400/500, 17 px, line height 1.5.
- Data and annotations: **Geist Mono** 500, uppercase labels, tracking +0.08em (the VectorVol blueprint voice).

## Liquid glass system

- `.glass`: translucent fill, `backdrop-filter: blur() saturate(180%)`, a 1 px light rim, a specular inner highlight, and a soft shadow underneath.
- Nav pill: SVG `feDisplacementMap` refraction in Chromium as a progressive enhancement. Other browsers get a frosted pill.
- Corners nest: outer radius = inner radius + padding.
- Glass always sits over colour (aurora) or over the 3D model. Never put it on flat white.

## Logo direction

The proof cube: an isometric cube outline whose front face holds a check mark, the model and the verdict in one mark. Wordmark "axiom" in lower case Inter Tight 600.

## Page structure

1. Glass nav, then the hero: "Every model, proven." on aurora, with the real Quality Center screenshot in a glass frame.
2. **Scroll story** (dark, pinned 3D, chapters `01` to `05`): Describe → Generate → Check → Compare → Certify. A procedural building assembles, walls are flagged red, then turn mint, the MHI counts 81.1 → 96.9, and a certificate seals it.
3. Proof band: the real benchmark numbers.
4. Bento grid of capabilities (glass cards).
5. Digital twin: "A twin is only as true as its data." Versioned, verified, traceable, plus the lifecycle rail from concept to as-built.
6. Field notes (research): real defects found in real models.
7. Standards strip, FAQ, closing CTA, footer.

## SEO

Static, crawlable HTML (vanilla TS + Vite, no client-rendered copy). Title, meta and OG/Twitter tags; JSON-LD `SoftwareApplication` + `FAQPage`; one H1; semantic sections; `robots.txt` and `sitemap.xml`; the 3D canvas loads lazily, a reduced-motion setting gets a static fallback, and all copy is in the DOM. Target queries: "IFC model checker", "BIM quality control", "IDS validation", "BIM delivery acceptance", "AI BIM concept model".

## Open owner inputs

Production domain (canonical, OG URLs), contact address for "Request a pilot", and the ru/kk versions.

## Content and proof (sources in the page footer)

Rework $625B/yr; 14% of rework from bad data ($88.69B), 48% in the US ($31.3B, FMI 2018); NIST $15.8B/yr interoperability; McKinsey 1%/yr productivity; Order 114 (19 Mar 2026) BIM deadlines 1 Aug 2026, 1 Jan 2028, 1 Jan 2030; KZ construction ₸10.85T in 2025; digital twin $21.1B (2025) to $149.8B (2030, MarketsandMarkets); desktop checker €1,428 to €2,772 per seat per year. Links marked unverified in the session report must be confirmed before launch.

## Motion (anime.js 4)

splitText hero chars, staggered blur-in fades, elastic chips, createAnimatable pointer tilt, onScroll reveals, scroll counters, createDrawable lifecycle rail scrubbed to scroll. CSS: aurora drift, film grain, marquee, pulsing live dot, pointer specular on glass. Reduced motion turns all of it off. three.js loads lazily when the story nears the viewport.
