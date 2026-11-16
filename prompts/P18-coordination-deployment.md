# P18 — Spatial coordination and secure team deployment

Goal: useful geometry findings and a deployment that can protect project data.

Deliver R4 and R5 as separate reviewed changes. R4: benchmark license-compatible clash engines using known fixtures; define units, coordinates, tolerances and federated models; show element evidence and useful BCF viewpoints. R5: implement authentication, project roles, authorization for every data/tool path, backup/restore, storage quotas, worker resource limits and audit logs. Choose SQLite versus a shared database and local versus distributed jobs from measured workload.

Gate: clash false positives/negatives measured; real BCF import works; unauthorized access rejects; restore and worker-failure drills pass.
