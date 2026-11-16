# AXION roadmap

Sequence challenge: your hypothesis (reconstruction+viewer → agentic edit → simulation → twin) is right on ordering, wrong on one point: **Axiom's checker is already ahead of Structra's reader**, and it is the asset that makes both reconstruction and agent edits trustworthy. So Priority 1 is the *closed loop* (reconstruct → check → show uncertainty), not reconstruction alone.

## Now (≤2 weeks)
| # | Task | Effort | Depends |
|---|---|---|---|
| 1 | Commit Structra slab fix + bridge test as a CI check ("Structra output audits without high findings") | 0.5 d | owner commit |
| 2 | Independent drawing set #2 and #3 into benchmark (generalisation gate) | 3–5 d | drawings |
| 3 | Decide licence path (PolyForm) | owner | legal |
| 4 | Align ifcopenshell pin in Structra to 0.9 | 1 d | 569 tests |
| 5 | Triage stale Structra branches | 0.5 d | owner |

## MVP (Feb 2027 pilot)
- `reconstruction.json` sidecar + "measured vs assumed" layer in Axiom viewer (3–4 d)
- Classification references from user-supplied scheme (CLS-001, 2 d) — never invented
- Auth/tenancy/backup decision (hosted is NO-GO today) (1–2 wk)
- Axion shell wired to real Axiom API in place of mock agent (1–2 wk)

## Next release
- Edit-operation contract, 3 ops, revision-per-edit, approval UI (2–3 wk)
- Agent tool surface (MCP) exposing: query, propose-op, validate, diff. No apply without approval (1 wk)
- Raster/scan path with explicit uncertainty; VLM only for labels (4+ wk, high risk)

## R&D
- Constraint store (grid, parallel, orthogonal) for reconstruction repair
- PyNite frame analysis on reconstructed model, assumptions explicit (4–6 wk)
- OpenSees only if a customer needs nonlinear/seismic; otherwise overkill
- Digital twin: do not start before a customer with sensors exists
