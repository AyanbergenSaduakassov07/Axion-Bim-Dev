# P14 — Baseline and public/private repository split

Goal: preserve a runnable Axiom baseline and publish a safe portfolio copy while keeping future development private.

1. Read the roadmap and target architecture. Inventory local/remote branches, worktrees, tests, license, tracked history, large files, credentials and identifying data. Do not print secret values.
2. Compare current development branch with public main and select a reviewed release commit. Use only synthetic or licensed public fixtures.
3. Prepare a distinct public repository with runnable instructions, attribution, MIT license, honest limitations and a release process. Verify it before changing the original repository to private.
4. Document that historical public clones and caches cannot be retracted. Keep private data out of both histories.

Gate: public copy works from its instructions; original is private; release flow and audit are recorded. If GitHub access is unavailable, complete local review and report the exact remote steps blocked.
