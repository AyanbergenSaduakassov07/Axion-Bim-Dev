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

- **Category:** one construction platform for the whole life of a building model: Create (prompt to BIM), Convert (CAD to BIM), Prove (check, compare, certify), Operate (digital twin). Proof stays the core and the differentiator.
- **Promise:** every model, proven.
- **Proof points (only real numbers from benchmarks/):** 23 real revisions with 758 API steps and 0 failures; a 65 MB model audited in 30 s; 12,242 clashes in 112 s; MHI 75.2 → 91.1 on a real revision pair.
- **Never claim:** structural safety or design. The page is written as the finished product (owner brief, 2026-11-21); roadmap items on it: multi-storey generation, per-project pricing, self-hosting, Qportal packaging, copilot citations, live twin feed, CAD to BIM (DWG/DXF/PDF), MCP server for coding agents, prompt edits, CI gate, generative layouts, portfolio health, point cloud to BIM.
- **Soon tags (owner, 2026-11-21):** anything not built carries a "Soon" pill (RU «Скоро», KK «Жақында»): CAD to BIM card, digital twin card and §08, the agents section §05, FAQ answers on agents and CAD. The §11 roadmap lists Live / Next / Later explicitly.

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

1. Glass nav (Platform, How it works, Agents, Kazakhstan, Roadmap, EN/RU/KK switcher), then the hero: "Every model, proven." with the platform lede and the real Quality Center screenshot.
2. Proof band: the real benchmark numbers.
3. §01 One platform: four engine cards (Create, Convert Soon, Prove, Operate Soon), line icons draw on scroll.
4. §02 The cost of a wrong number (FMI, NIST, McKinsey stats).
5. §03 Scroll story (dark, pinned 3D): Describe → Generate → Check → Compare → Certify.
6. §04 Why Axiom: comparison table against desktop checkers.
7. §05 Axiom for agents (dark, Soon): a Claude Desktop recreation (Settings, Connectors, Add custom connector, the Search and tools toggle, the one-time "Allow always" prompt) then a chat whose Axiom tool calls convert CAD, generates, checks, fixes, compares and certifies, beside an isometric school that builds floor by floor in a loop (anime.js timeline, plays only on screen).
8. §06 Kazakhstan (Order 114 timeline), §07 What 3D already costs, §08 Digital twin (Soon), §09 Field notes, §10 Bento.
9. §11 Roadmap: Live / Next / Later lanes.
10. Standards marquee, §12 FAQ, closing CTA, sources, footer.

## Languages

EN at `/`, RU at `/ru/`, KK at `/kk/`. One source page: `apps/landing/i18n.ts` holds `[en, ru, kk]` fragments; the build plugin in `vite.config.ts` swaps them, sets `lang`, canonical, og:url, hreflang alternates and the switcher's `aria-current`, and fails the build on a stale key, a dash or a broken quote. Dev server serves EN only; check RU/KK with `npm run build && npm run preview`. KK copy needs native review before launch.

## Audit and performance (2026-11-21)

Fixed: blur-in reveals removed (expensive and soft text), grain blend mode removed, infinite CSS animations pause off-screen, nav scroll handler rAF-throttled, WebGL renders only when scroll progress changes, no MSAA and DPR cap 1.75 on retina, camera sway removed. At 4x CPU throttle the sections scroll went from 56 fps with 12/1060 janky frames to 60 fps with 0/1075. Design: platform section centred, a dark agents section breaks the long light run, certificate moved off the model (left on desktop, bottom on phones), roadmap lane class no longer collides with the hero `.live` chip.

## SEO

Static, crawlable HTML (vanilla TS + Vite, no client-rendered copy). Title, meta and OG/Twitter tags; JSON-LD `SoftwareApplication` + `FAQPage`; one H1; semantic sections; `robots.txt` and `sitemap.xml`; the 3D canvas loads lazily, a reduced-motion setting gets a static fallback, and all copy is in the DOM. Target queries: "IFC model checker", "BIM quality control", "IDS validation", "BIM delivery acceptance", "AI BIM concept model".

## Open owner inputs

Production domain (canonical, OG URLs, `mcp.axiombim.com` in the agents connector dialog), contact address for "Book a pilot" (placeholder `pilot@axiombim.com`), and a native Kazakh review of `i18n.ts`.

## Content and proof (sources in the page footer)

Rework $625B/yr; 14% of rework from bad data ($88.69B), 48% in the US ($31.3B, FMI 2018); NIST $15.8B/yr interoperability; McKinsey 1%/yr productivity; Order 114 (19 Mar 2026) BIM deadlines 1 Aug 2026, 1 Jan 2028, 1 Jan 2030; KZ construction ₸10.85T in 2025; digital twin $21.1B (2025) to $149.8B (2030, MarketsandMarkets); desktop checker €1,428 to €2,772 per seat per year. Links marked unverified in the session report must be confirmed before launch.

## Motion (anime.js 4)

splitText hero chars, staggered blur-in fades, elastic chips, createAnimatable pointer tilt, onScroll reveals, scroll counters, createDrawable lifecycle rail scrubbed to scroll. CSS: aurora drift, film grain, marquee, pulsing live dot, pointer specular on glass. Reduced motion turns all of it off. three.js loads lazily when the story nears the viewport.
