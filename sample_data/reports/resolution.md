# Resolution evaluation

Automatic linking is scored here with the switch on, so precision and recall
describe the scorer. The application default keeps that switch off and sends
those same pairs to the human queue. A queue item is not a merge.

Cases: 33. Holdout cases: 11.
Queue items while automatic linking is on: 10.

## Seen cases

False merges: 0
Pairwise precision: 1.00 (13 / 13)
Pairwise recall: 0.93 (13 / 14)
Correct links: 13
Queue is not counted as a merge. Missed true pairs: 1
- Missed c06 + c07: c07 queued score 75 for name_match, father_match, age_compatible, address_overlap against none

## Holdout cases

This block was not used to choose weights. Use it to judge whether the scorer generalised.

False merges: 0
Pairwise precision: 1.00 (6 / 6)
Pairwise recall: 0.86 (6 / 7)
Correct links: 6
Queue is not counted as a merge. Missed true pairs: 1
- Missed c30 + c31: c30 queued score 55 for name_match, father_match, age_compatible, contradicts against father_conflict; c31 queued score 65 for same_phone, name_match, father_match, contradicts against age_conflict
