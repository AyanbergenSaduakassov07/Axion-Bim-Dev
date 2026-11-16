# P15 — Evidence-grade audit

Goal: every finding explains its origin, applicability, evidence and limits.

Trace extraction, rules, IDS, MHI, certificate and BCF code. Define a result contract with rule ID/source/version, model revision, required inputs, element evidence, coverage and explicit pass/fail/warning/not_evaluated/insufficient_data/error states. Preserve MHI as information quality. Evaluate local buildingSMART validation as one bounded layer. Add known-answer IFCs for missing data, invalid structure, unsupported checks and unstable GlobalIds. Import BCF into a named target application; record actual behavior. Run an outside BIM-reviewer walkthrough.

Gate: no missing-input false pass; findings reproduce from stored versions; interoperability and reviewer results are documented.
