# P17 — Controlled IFC edits

Goal: users and assistants can propose the same safe, reviewable change.

Define a typed operation contract with target GlobalId, precondition revision/hash, parameters and rollback. Implement set-property and set-classification first. Preview and validate before authorization. Apply with IfcOpenShell to a copy, preserve the source, create a new revision, compare changes and rerun affected checks. Undo records a new action instead of deleting history. Agent tools may propose and validate; applying uses the same approval gate as manual edits.

Gate: stale proposals reject; original bytes remain intact; unrelated elements survive IFC round-trip; change and undo evidence is complete.
