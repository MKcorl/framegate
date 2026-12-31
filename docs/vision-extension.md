# Second-stage protocol

The first implementation and physical controls are reproducible at be2b59c61ade0cda5d414866b1cc9449b924546d. Their measurements are development evidence after the initial run. Keep all initial fields and decisions unchanged. The two extensions below were specified before opening the separately generated second suite (24 cases, SHA-256 c53425c3db9e815908f1005aae3b5b4fd49f885b11c3c265dd11f66f454ffc89). Report the suites separately. No human data enters either.

1. Compare the consecutive global reversal detector with its union with a closed cyclic pulse. A 1–3 frame plateau must have opposing supported steps (unchanged ≥8-level, 75% within ±3 threshold), nearly cancelling offsets and a stable surround. Width refers to frames. A looping cut can mimic the same event.
2. Compare the original tile-local suspect field with a separate continuity flag. For a jump, use peak neighboring activity in the surrounding 3 × 3 tile window as a conservative reference. Also check a mirrored three-frame path returning to the same endpoint with nontrivial edge movement on both sides. Treat this as a possible reversal. The mirrored path can be intentional. D21 tests only position and must be scored separately even when a reversal is correctly detected in the time domain.
3. Keep the original motion detector, including missed fast or weak translations.

The second suite checks portability and generalization beyond the 38 development cases. Keep a new flag as an additional diagnostic if it reduces errors on the development controls, introduces no additional false positives on the separate 24-case suite and does not increase total errors on that suite. A tie on the second suite is inconclusive. Do not claim a benefit there. If a flag fails this screen, retain the original detector and report the failed experiment. The second suite is then a selection set, not an untouched accuracy benchmark. Do not retune. Never let the new signals change a contractual verdict.

## Decision after both runs

The [alternative implementation and harness](https://github.com/MKcorl/framegate/tree/57eb5cbf2a1cd17202f584d8bbb6ef8ff4bb8230) preserve both variants. In that checkout run `node scripts/vision-check.mjs` and `node scripts/vision-check.mjs --holdout`. The raw inputs, labels and every original output field were compared with the retained implementation.

| Alternative | 38 controls, errors before → after | 24 additional cases, errors before → after | Decision |
| --- | --- | --- | --- |
| Short cyclic pulse or consecutive reversal | 5 → 3 of 37 | 7 → 6 of 23 | Keep both counters. Zero false alarms on these sets. |
| Neighborhood and mirror instead of local structure | 8 → 6 of 38 | 3 → 5 of 24 | Drop. Three false alarms disappeared but five true discontinuities were missed in the second set. |

The dropped variant also raised 18 extra flags on the 21-source positional controls. An intentional turnaround may reverse velocity even if its endpoint matches. The two test definitions differ. The retained local test cannot detect an abrupt reversal when the first and last images are identical.
