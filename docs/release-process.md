# Public development and public portfolio release

## Repositories

| Role | GitHub repository | Visibility | Local checkout |
|---|---|---|---|
| Development source | AyanbergenSaduakassov07/Axion-Bim-Dev | Public (since 2026-12-15) | /Users/ayanbergen/Desktop/Projects/axiom-bim-dev |
| Portfolio | AyanbergenSaduakassov07/Axion-Bim | Public | /Users/ayanbergen/Desktop/Projects/axiom-bim |

This repository was private until 2026-12-15 and is public now: anything pushed to it is published, so the checks under "Public release" apply to every push.

The development repository was created from Axiom commit 4742bb0 on 2026-11-16. It preserves the available history and includes the new roadmap and P14–P19 prompts. GitHub visibility was verified for both repositories. The existing public repository was not changed. The development checkout’s `origin` points to the public Axion-Bim-Dev repository. Its `public` remote fetches the portfolio and has push URL `no_push` to prevent an accidental release.

## Baseline review

- The private main checkout was freshly cloned from GitHub and its HEAD matched 4742bb0.
- Backend verification on that source revision: 271 passed, 1 expected failure.
- Tracked paths with sensitive-sounding names were reviewed; the IFC files matched are test conformance fixtures.
- A scan of reachable history for common GitHub/OpenAI/AWS token and private-key signatures returned no matches. This pattern scan is a limited check, not a full secret or data-provenance audit.
- Keep customer IFC files, credentials and private evaluations out of Git. Inspect new release commits and any added assets before publishing.

## Two-agent development

Use separate worktrees and the ownership rules in [agent-workflow.md](agent-workflow.md). New work starts from development `main`, on an `agent/<task>` branch. Only the integrator merges a reviewed branch into development `main`, reruns relevant checks and pushes development `main`.

## Public release

1. Select a development commit whose feature scope and limitations are documented.
2. Review every changed file and the intended public history for secrets, confidential data, fixture rights, license and attribution.
3. Run backend/web checks and the user walkthrough relevant to that release; record failures honestly.
4. For a portfolio release, update the portfolio repository through a dedicated release checkout/branch and review its diff before pushing. The development checkout’s `public` remote is fetch-only by default.
5. Verify the public page, license, README, demo and release commit. Do not publish private evaluation data or customer models.

No automatic mirror is configured. Each public release is an explicit editorial decision.
