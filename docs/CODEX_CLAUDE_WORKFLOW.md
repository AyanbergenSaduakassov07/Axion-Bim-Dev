# Codex and Claude Code workflow for Axiom

## One source, two agents

After P14, the new private repository is the development source. The existing public Axion-Bim repository is a reviewed portfolio release target. Only the designated integrator merges into the private default branch or promotes a public release. Never run Codex and Claude Code in the same checkout.

## Claim a task

1. Read docs/AXION_ROADMAP.md, docs/AXIOM_TARGET_ARCHITECTURE.md, prompts/INDEX.md, this file and .claude/handoff.md when present.
2. Inspect `git worktree list`, `git branch --list 'agent/*'` and `git diff --stat main...agent/<other>` before editing.
3. Assign one prompt or a smaller bounded task to one agent. Record owner, files, dependencies, acceptance gate and branch in .claude/handoff.md. Keep that file around 60 lines.
4. Create a separate worktree: `git worktree add ../axiom-bim-<task> -b agent/<task>`. Each agent owns its worktree and files. The other agent may review the diff read-only.

## Execute and integrate

- Use the existing service/repository boundary and small changes. For material logic, write a regression or known-answer check first. Do not invent engineering standards, calculation inputs, or IFC properties.
- Keep research and experiments in scratch space. Never commit confidential customer models or credentials.
- Before commit, inspect `git status` and `git diff --stat`; stage only task files. Write the commit hash, tests and limitations in the handoff.
- The integrator reviews the branch, merges one agent branch at a time, reruns relevant backend/web checks and records the result. If branches overlap, reassign ownership before editing or merge the first branch and rebase the second.
- Only the integrator updates prompt status to done after its acceptance gate. Do not use a status label as evidence that tests or engineering validation happened.

## Review and communication

Codex can call Claude headless from its own worktree; Claude can request Codex review through its plugin. Reviews inspect code, tests, model evidence, license and privacy implications. A reviewer does not edit the author's worktree. Handoff notes state the current branch, owner, files changed, exact commands/results, unresolved questions and next safe task.

## Public release

Promote a private commit to the public repository only after a content/history scan, license review, documented test results, public-safe fixtures and a clear limitations statement. No agent pushes to the public remote merely because a private task passed.
