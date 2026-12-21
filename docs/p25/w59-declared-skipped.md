# Wave 9 (bucket D): clauses not done

Done: 17 clauses as declared-property rules (`Axiom_KzNorm.*`, insufficient_data when undeclared). Rule ids are in `standards/kz/norm-register.yaml` (`implemented:`).

## Not done

| Clause | Why |
|---|---|
| СП РК 3.02-109-2012 4.3.26, 4.4.3.3 | Only `multifunctional` is listed; the engine never resolves that building use, so a rule could not run. Needs a use resolver first. |
| СП РК 3.02-110-2012 4.4.2.6 | Room-kind by facility-type matrix (18/15, 50, 3,8, 36, 16 м², per-child norms); needs a room-kind taxonomy, not a single declared count. |
| СП РК 3.02-101-2012 Прил. Б Таблица Б.1 | Informational lift-band table with notes; 4.4.3.17 covers only "lifts are provided" at class III-IV and 14 м or more. |
| СП РК 3.02-107-2014 4.2.2.28, 4.2.2.31, 4.2.2.34 (Table 10) | Width and distance tables keyed by fire resistance and flow density; table values not transcribed. 4.2.2.34 checks only the 1,2 м minimum. |
| СП РК 3.02-108-2013 4.2.7 (Table 2), 4.2.11 | Same: only the 0,8 м minimum is checked; Table 3 route limits not transcribed. |
| СП РК 2.02-102-2022 4.46 | Exception conditions are qualitative; 4.45 takes one declared flag `SingleDetectorConditionsMet` for all of them. |
| СН РК 2.02-01-2023 5.3.3 | Qualitative protection of egress routes, no explicit limit. |
| СП РК 3.02-113-2014 4.2.10 functional classes | Declared as one flag `SingleExitFunctionalClassAllowed` (Ф1.2, Ф3 clinics, Ф4.3); the class itself is not read from the model. |
| СП РК 3.02-110-2012 4.3.9 for buildings above 3 storeys | Clause is silent; reported not_applicable. |

## Declared-input conventions

Counts and classes are plain numbers (fire resistance degree I-V as 1-5, structural class С0-С3 as 0-3, stairwell type Н1-Н3 as 1-3). Lengths, areas and loads carry the unit in the property name (`...M`, `...M2`, `...KN`, `...Lps`). Coded values are range-checked (degree 1-5, structural class 0-3, stairwell type 1-3, integers only); out of range is undeclared. Structural class С0 passes the С1 limit (stricter). Flags must be booleans, numbers must be int or float; any other type is treated as undeclared.
