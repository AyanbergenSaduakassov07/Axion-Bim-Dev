# P15 outside-user pilot protocol

Status: protocol prepared; reviewer recruitment and session **pending**.

## Participants and data

The owner arranges one outside BIM practitioner with relevant model-review experience. Record role and experience band rather than personal contact details. A developer operating as a coordinator is not an independent pilot.

Use the synthetic BCF kit first and then an independently sourced public or authorized IFC with matching project requirements. Record model license/permission, file hash, schema, size, origin category and selected IDS hash. Never upload confidential files to hosted validation or an LLM. Keep raw private observations and captures in approved local storage, outside Git.

Run locally or in a trusted, authorized environment. This session is not a hosted team rollout and does not remove the separate authentication/authorization gate.

## 30–45 minute session

| Time | Reviewer task | Evidence to record |
|---|---|---|
| 0–5 min | Explain role, consent, data and chosen project requirements | Prerequisites, model/IDS hashes, app commit and environment |
| 5–12 min | Upload IFC and inspect audit outcome | Completion time, job failures, unexpected findings |
| 12–20 min | Explain a fail, warning and unavailable/unevaluated check | Can reviewer identify rule source, applicability, expected/actual value and affected element? |
| 20–25 min | Interpret MHI, coverage and delivery decision | Does reviewer understand which checks did not run and that MHI is information quality? |
| 25–32 min | Compare revisions and inspect one persistent/fixed issue | Correct interpretation of model identity, uncertainty and rule changes |
| 32–38 min | Review triage, evidence and an issued certificate | Does reviewer understand digest integrity versus issuer authentication? |
| 38–45 min | Import BCF using the separate protocol; summarize blockers | Topic/element/viewpoint usability, missing fields and next action |

BCF import may require a separate session on the target machine. Keep that gate pending until it actually occurs. Ask the reviewer to work without coaching first; record assistance separately rather than counting an assisted completion as independent.

## Outcome record template

- Session date, app commit/build, platform, reviewer role/experience band.
- Model/IDS hashes and permission category; no customer names or private filesystem paths.
- Task: completed independently / assisted / failed / not attempted, elapsed time, expected and observed behavior.
- Finding sample: rule/version, affected GlobalId, reviewer verdict (correct / false positive / missed issue / ambiguous / out of scope), explanation.
- Counts: reviewed positives, confirmed positives, false positives, independently known missing issues. State sample size; do not claim recall without a ground-truth issue inventory.
- Explainability: could reviewer locate the exact evidence and distinguish missing data from failed requirements?
- Interpretation: did reviewer understand score, coverage, delivery gate, uncertainty and certificate limits?
- Export: link the BCF observation record and exact kit hashes.
- Defects: reproduction, severity, proposed follow-up, owner and targeted regression.
- Unresolved requirements, data rights and external-tool access.

## Release decision

P15 remains open until the deterministic implementation checks, real BCF import and outside-user evidence are recorded. Triage defects before expanding scope. A session does not establish structural safety, comprehensive regulation compliance, broad user acceptance or model generalization. Report what the selected cases support, with sample size and limitations.

No external message, recruitment or model transfer is automated by this protocol. The owner coordinates those actions.
