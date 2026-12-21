# KZ norms: reference and out-of-scope buckets (wave 58)

Two buckets of the full-coverage plan (`w55-full-coverage-plan.md`, buckets A and E). Both are marked in `standards/kz/norm-register.yaml` with `coverage:` and `reason:` on the clause row. Neither is a check and neither is ever a pass.

- **Reference** (15 rows): definitions and methods with no limit. `src/axiom/rules/kz_norms/reference.py` returns one `not_evaluated` finding per row with the reason and the register quote. Not part of `NORM_RULES`, so the "N checks of 237" figure is unchanged; reference rows are counted separately.
- **Out of scope** (5 rows, below): need a document or site data the model cannot carry. Only rows with no limit in the quote were marked. Rows with a limit that need site, roof or MEP data are left for the declared-property waves.

## Out-of-scope rows

| Register row | Reason |
| --- | --- |
| СН РК 3.02-09-2023 5.3.3 | Fire-engine and rescue access from all sides depends on site roads and surroundings, which the building model does not carry. |
| СН РК 3.02-13-2014 5.7.6 | Curb ramps at pedestrian crossings are site and street elements outside the building model. |
| СН РК 3.02-11-2011 5.3.14 | Defers electrical, communications and fire-alarm requirements to other regulations and design documents, which the model does not carry. |
| СН РК 3.02-11-2011 5.4.2.2 | Room groups and specialist classrooms depend on the school curriculum and room programme, which the model does not carry. |
| СП РК 1.02-114-2018 7.12 | Concerns the authoring software's IFC export capability and the edition of СТ РК ISO 16739, which is not a property of the model. |

## Left out on purpose

- `Прил. А А.5`, `А.8`, `Прил. Б Б.4`, `Б.5`, `Б.8`: the method carries a limit or coefficient (2 м, 1,6 м, 1,8 м, reduction factors), so a later wave may check them.
- `Прил. Б Б.3`: the register threshold names niche minimums that the quoted text does not state. The register row needs review before it is marked.
