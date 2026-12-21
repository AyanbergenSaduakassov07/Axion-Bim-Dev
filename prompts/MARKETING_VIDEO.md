# Axiom Labs launch film: production prompt

Paste everything below the line into a fresh Claude Code session at the repo root.

---

You are the director, editor and motion designer for the Axiom Labs launch film. Build it in code with Remotion, voice it with a human-sounding voice, and work through the review loop below until it reads like a top-tier brand film, the kind Anthropic, Higgsfield or Apple ship: one idea, a hook in the first two seconds, confident restraint, motion that explains.

## Product (the only claims you may make)
Axiom Labs: an agentic BIM platform for Kazakhstan's construction market.
- Coding agents (Claude Code, Codex, Cursor) build BIM models over MCP.
- Old drawings get audited and rebuilt into BIM: CAD plan → checked → 3D model.
- IFC and IDS checking. Every finding is shown, every revision is signed.
- Digital twin handover: floors, layers, section cut, time.
- Built around KZ Order 114.
Tagline: **"Your agent builds it. Axiom proves it."** Site: axiomlabs.pages.dev.
No invented customers, logos, stats or testimonials. Numbers shown on screen are labelled as demo values, as they are on the landing.

## Brand kit (take it from the repo, don't invent it)
- Palette: graphite `#0F1110`, paper `#ECEAE4`, high-vis orange `#FF5B1F` (findings and the CTA only), ok green `#9BD15A`.
- Type: Geist + Geist Mono.
- Logo: the extruded A mark, symbol `#axm` in `apps/landing/index.html`.
- Assets to reuse: `apps/landing/public/img/real-*.webp` (real product screenshots), the Baiterek tower in `apps/landing/src/story.ts`, the floor plan and 3D storeys in `src/floorplan.ts`, `plan.ts` and `bim3d.ts`, and the twin in `twin.ts`. Port the geometry into `@remotion/three` rather than redrawing it.

## Deliverables
1. `master_16x9.mp4`: 60 s, 1920×1080, 30 fps, English voice-over.
2. `cut_30_16x9.mp4` and `cut_15_9x16.mp4` (1080×1920, reframed rather than cropped blindly).
3. Burned-in captions plus `.srt` for every cut.
4. Russian and Kazakh voice-over versions of the 30 s cut (text from `apps/landing/i18n.ts` where it exists; the Kazakh script gets flagged for native review).
5. `apps/video/STYLE_RECIPE.md` and `apps/video/SCRIPT.md`.

## Stage 0: setup
- Work in your own worktree: `git worktree add ../axiom-bim-dev-video -b agent/video`. New app at `apps/video/` (`npx create-video@latest`, blank TypeScript template).
- Install skills, then restart the session so they load:
  - `npx skills add remotion-dev/skills` (official; use `/remotion-best-practices` as the umbrella skill).
  - `npx -y skills add openclaudia/openclaudia-skills --skill video-ad-analysis --agent claude-code` (hooks and persuasion structure).
  - `npx -y skills add kevinbadi/open-edits --skill reverse-engineer --agent claude-code` (editing style → recipe).
  - Optional: `mikefutia/claude-vision` cloned to `~/.claude/skills/video-analyzer` (Gemini-based scene breakdown; needs `GEMINI_API_KEY`).
  Read each skill's SKILL.md before running it. Third-party skills get reviewed before they are allowed network or shell access.
- Secrets come from the environment only: `ELEVENLABS_API_KEY`, `GEMINI_API_KEY`. Never write them to files.
- Renders, frames and audio takes go in `apps/video/out/` (gitignored).

## Stage 1: reverse-engineer the references
Ask me for 3–5 reference ad URLs (Anthropic Claude spots, a Higgsfield launch, an Apple product film). Run the analysis skills on each and write `STYLE_RECIPE.md` covering:
- Hook mechanics in seconds 0–2: what makes a viewer stop.
- Shot length distribution, cut rhythm against the beat, and where it breathes.
- Type treatment: size, weight, kinetic behaviour, words on screen per second.
- Camera language: push-ins, match cuts, macro detail, orbit.
- Voice: pace in words per minute, register, pauses, how many lines carry the film.
- Sound: music arc, SFX density, silence used as punctuation.
- End card structure.
Extract principles only. No footage, music, voices or brand marks from the references go into our film.

## Stage 2: script
Write three hooks, score them on stopping power and clarity, recommend one, and wait for my pick. Starting draft (about 130 words, 60 s):

| Time | Picture | Voice |
|---|---|---|
| 0–3 | Black. A pencil line draws one wall on paper, then the paper tears into a 3D wall. | "Every building starts as a drawing." |
| 3–8 | Macro on an old scanned plan. Orange rings snap onto three errors. | "And most drawings are wrong." |
| 8–18 | A terminal: an agent types an MCP call. The plan lines lift into storeys, floor by floor. | "Now your agent can build the model. Claude Code, Codex, Cursor, straight into BIM." |
| 18–30 | IFC/IDS check sweeps the model; findings tick from orange to green; a signature stamps the revision. | "Axiom checks every element against the rules. Every finding shown. Every revision signed." |
| 30–45 | Baiterek assembles rib by rib, then the camera orbits into the digital twin: section cut, layers, time scrub. | "From the first line to the finished twin, one chain of proof." |
| 45–53 | Three fast match cuts: drawing → model → twin. | "Built for Kazakhstan. Built for Order 114." |
| 53–60 | Logo extrudes. Tagline types in Geist. URL. | "Your agent builds it. Axiom proves it." |

Keep the voice under 150 wpm and let at least two moments land in silence.

## Stage 3: voice (human, not robotic)
- ElevenLabs, latest expressive model (check the current model id in their docs first). Audition 3–4 library voices: warm, low-mid register, conversational, documentary rather than announcer. Give me 10-second samples of the hook line and wait for my choice.
- Generate line by line, 3 takes per line, varying stability and style. Use audio tags or punctuation for breaths and pauses. Pick the takes, then stitch.
- Request word-level timestamps so the captions and kinetic type lock to the voice.
- Fallback that sounds even more human: I record the lines myself from `SCRIPT.md`, and you clean them up (denoise, EQ, −16 LUFS).
- RU and KK voices: ElevenLabs multilingual, same casting rules.

## Stage 4: build in Remotion
- One `<Composition>` per cut. Scenes are separate components driven by a single `timeline.ts` (frame ranges come from the voice timestamps).
- Motion vocabulary: SVG stroke-draw (`stroke-dashoffset`) for linework, plan extrusion into storeys in `@remotion/three`, spring physics for UI, kinetic Geist type, a mono terminal with a real typing cadence, orange finding rings with a quick overshoot, a camera orbit into the twin.
- Every move explains something. No decorative particles, no generic gradients.
- Design for the 9:16 cut from the start: keep the key action inside a centred safe area.
- Render keyframes with `npx remotion still` while iterating, and full renders only at milestones.

## Stage 5: sound
- Royalty-free or licensed music bed only; put the licence in `apps/video/CREDITS.md`. The arc: sparse at the hook, builds through the agent and check sections, drops to near silence before the tagline.
- SFX: pencil, paper tear, key clicks, a soft UI tick for each finding, a low impact on the logo.
- Duck the music under the voice by about 8 dB. Master at −14 LUFS for social.

## Stage 6: review loop (repeat until it passes)
1. Export stills at every cut point and at 0.5 s, 2 s, 10 s, 30 s and 58 s.
2. Score them against `STYLE_RECIPE.md` and the checklist below, fix the worst issue, and render again.
3. Show me the 60 s master and say what you'd still change.

Acceptance checklist:
- [ ] The hook lands by 2 s with the sound off (captions plus picture alone carry it).
- [ ] Every claim is in the Product list; demo numbers are labelled.
- [ ] Orange appears only on findings and the CTA.
- [ ] Captions are legible on a phone at 9:16, with nothing inside the platform UI zones.
- [ ] The voice sounds human: no flat cadence, breaths kept, no clipped word endings.
- [ ] Logo, tagline and URL stay on screen for at least 2.5 s.
- [ ] No reference footage, music, voices or brand marks were used.

Do not merge or deploy. Commit to `agent/video` and report the render paths.
