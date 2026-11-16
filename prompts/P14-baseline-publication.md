# P14 — Create a private development copy

Goal: keep the existing public Axiom repository as the portfolio version and copy the current reviewed branch, roadmap and prompts into a new private development repository.

1. Read the roadmap, architecture and two-agent workflow. Inventory local/remote branches, worktrees, tests, license, tracked history, large files, credentials and identifying data. Do not print secret values.
2. Confirm the current development commit includes the roadmap and prompts. Create a new **private** GitHub repository, preserving the reviewed branch history and attribution. Keep the existing Axion-Bim GitHub repository public and unchanged.
3. Push the current development branch to the private repo, choose its default branch, and set the local development remote to private. Retain a clearly named `public` remote for selective, reviewed portfolio releases.
4. Verify both repository URLs and privacy states, the private branch tip, and a fresh clone. Document how to promote a safe release to the existing public repository. Do not put confidential IFCs, credentials or private evaluations in Git history.

Gate: existing portfolio repo remains public; new repo is private and includes this commit; remotes, branch roles and release process are recorded. If GitHub access is unavailable, complete local preparation and report the exact remote steps blocked.
