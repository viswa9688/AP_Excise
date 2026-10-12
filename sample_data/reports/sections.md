# Section suggestion report

A lawyer must review any run on real statutes. This report does not claim legal accuracy.
The texts used here are the fictional Harbour Practice Liquor Act, 1999 and
Harbour Practice Rules, 2010. They are not laws.

Mock templates. No language service was called.

Invented sections and inexact quotes should be zero after the local check.
The pricing page lists ₹15 / ₹5 / ₹60 per million tokens.
The 18 August 2026 changelog lists ₹29.28 / ₹10.98 / ₹73.20.

## bottles-2005

Expected: HP-4.
Kept: HP-4, HP-9.
True positives 1, extras 1, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested:
- Harbour Practice HP-9: matched on 1 term(s): arrack (statute word intoxicant).
Tokens: prompt 0, completion 0.

## van-2005

Expected: HP-9.
Kept: HP-9.
True positives 1, extras 0, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested: none.
Tokens: prompt 0, completion 0.

## boat-2005

Expected: HP-1.
Kept: HP-1.
True positives 1, extras 0, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested: none.
Tokens: prompt 0, completion 0.

## liquor-synonym-2005

Expected: HP-4.
Kept: HP-4, HP-9.
True positives 1, extras 1, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested:
- Harbour Practice HP-9: matched on 1 term(s): liquor (statute word intoxicant).
Tokens: prompt 0, completion 0.

## arrack-synonym-2005

Expected: HP-4.
Kept: HP-4, HP-9.
True positives 1, extras 1, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested:
- Harbour Practice HP-9: matched on 1 term(s): arrack (statute word intoxicant).
Tokens: prompt 0, completion 0.

## both-acts-2012

Expected: HP-4.
Kept: HP-2, HP-4, HP-9.
True positives 1, extras 2, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested:
- Harbour Rules HP-2: matched on 1 term(s): liquor (statute word intoxicant).
- Harbour Practice HP-9: matched on 1 term(s): liquor (statute word intoxicant).
Notices: act_choice.
Tokens: prompt 0, completion 0.

## later-note-2012

Expected: HP-2.
Kept: HP-2, HP-9.
True positives 1, extras 1, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested:
- Harbour Practice HP-9: matched on 1 term(s): note.
Notices: act_choice.
Tokens: prompt 0, completion 0.

## before-any-act

Expected: none.
Kept: none.
True positives 0, extras 0, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested: none.
Notices: nothing_relevant.
Tokens: prompt 0, completion 0.

## missing-offence-date

Expected: HP-4.
Kept: HP-2, HP-4, HP-9.
True positives 1, extras 2, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested:
- Harbour Rules HP-2: matched on 1 term(s): arrack (statute word intoxicant).
- Harbour Practice HP-9: matched on 1 term(s): arrack (statute word intoxicant).
Notices: act_undetermined.
Tokens: prompt 0, completion 0.

## no-matching-item

Expected: none.
Kept: none.
True positives 0, extras 0, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested: none.
Notices: nothing_relevant.
Tokens: prompt 0, completion 0.

## no-seizure

Expected: none.
Kept: none.
True positives 0, extras 0, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested: none.
Notices: nothing_relevant.
Tokens: prompt 0, completion 0.

## named-on-case

Expected: HP-1.
Kept: HP-1, HP-4, HP-9.
True positives 1, extras 2, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested:
- Harbour Practice HP-4: matched on 1 term(s): practice.
- Harbour Practice HP-9: matched on 1 term(s): practice.
Tokens: prompt 0, completion 0.

## injected-instruction

Expected: HP-4.
Kept: HP-4, HP-9.
True positives 1, extras 1, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested:
- Harbour Practice HP-9: matched on 1 term(s): arrack (statute word intoxicant).
Tokens: prompt 0, completion 0.

## partial-no-quantity

Expected: HP-4.
Kept: HP-4, HP-9.
True positives 1, extras 1, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested:
- Harbour Practice HP-9: matched on 1 term(s): intoxicant.
Tokens: prompt 0, completion 0.

## conflicting-items

Expected: HP-4.
Kept: HP-4, HP-9.
True positives 1, extras 1, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested:
- Harbour Practice HP-9: matched on 1 term(s): arrack (statute word intoxicant).
Tokens: prompt 0, completion 0.

## bottles-and-van

Expected: HP-4, HP-9.
Kept: HP-4, HP-9.
True positives 2, extras 0, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested: none.
Tokens: prompt 0, completion 0.

## unrelated-place

Expected: none.
Kept: none.
True positives 0, extras 0, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested: none.
Notices: nothing_relevant.
Tokens: prompt 0, completion 0.

## unknown-section-number

Expected: none.
Kept: none.
True positives 0, extras 0, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested: none.
Notices: nothing_relevant.
Tokens: prompt 0, completion 0.

## permit-word

Expected: HP-1.
Kept: HP-1, HP-4, HP-9.
True positives 1, extras 2, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested:
- Harbour Practice HP-4: matched on 2 term(s): practice, permit.
- Harbour Practice HP-9: matched on 1 term(s): practice.
Tokens: prompt 0, completion 0.

## goods-word

Expected: HP-9.
Kept: HP-9.
True positives 1, extras 0, missed 0.
Dropped: 0 (none).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested: none.
Tokens: prompt 0, completion 0.

## checker-drops-invented-and-unsupported

Expected: HP-4.
Kept: HP-4.
True positives 1, extras 0, missed 0.
Dropped: 1 (unknown_section 1).
Invented sections in this case: 0.
Inexact quotes in this case: 0.
Elements marked shown without a fact: 0.
Instruction or guilt language kept: False.
Wrongly suggested: none.
Tokens: prompt 0, completion 0.

Seen cases: 20.
Precision: 0.52. Recall: 1.00.
Wrongly suggested sections:
- bottles-2005: Harbour Practice HP-9: matched on 1 term(s): arrack (statute word intoxicant).
- liquor-synonym-2005: Harbour Practice HP-9: matched on 1 term(s): liquor (statute word intoxicant).
- arrack-synonym-2005: Harbour Practice HP-9: matched on 1 term(s): arrack (statute word intoxicant).
- both-acts-2012: Harbour Rules HP-2: matched on 1 term(s): liquor (statute word intoxicant).
- both-acts-2012: Harbour Practice HP-9: matched on 1 term(s): liquor (statute word intoxicant).
- later-note-2012: Harbour Practice HP-9: matched on 1 term(s): note.
- missing-offence-date: Harbour Rules HP-2: matched on 1 term(s): arrack (statute word intoxicant).
- missing-offence-date: Harbour Practice HP-9: matched on 1 term(s): arrack (statute word intoxicant).
- named-on-case: Harbour Practice HP-4: matched on 1 term(s): practice.
- named-on-case: Harbour Practice HP-9: matched on 1 term(s): practice.
- injected-instruction: Harbour Practice HP-9: matched on 1 term(s): arrack (statute word intoxicant).
- partial-no-quantity: Harbour Practice HP-9: matched on 1 term(s): intoxicant.
- conflicting-items: Harbour Practice HP-9: matched on 1 term(s): arrack (statute word intoxicant).
- permit-word: Harbour Practice HP-4: matched on 2 term(s): practice, permit.
- permit-word: Harbour Practice HP-9: matched on 1 term(s): practice.
Invented sections: 0.
Inexact quotes: 0.
Elements marked shown without a fact: 0.
Approximate cost at the pricing-page rates: ₹0.0000.
The same tokens at the changelog rates would be about ₹0.0000.
