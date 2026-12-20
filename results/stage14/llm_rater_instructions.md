# Kidney-section review — instructions for the rater

You are an independent rater in a blinded reader study of CT reports. Rate how well short **candidate kidney sections** agree with the **reference**, which is the kidney statements of the original radiology report. A radiologist rates the same 180 sections separately with the same definitions, and the two sets of ratings will be compared.

## 1. Files

| File | What it is |
|---|---|
| `kidney_review_llm.xlsx` | Sheet **Review**: 180 rows = 30 cases (R01–R30) × 6 candidates (A–F). Each row shows the case's reference next to one candidate. Sheet **Original reports**: the whole original report for each case, for context only. |
| `kidney_review_llm_ratings.csv` | The file you fill in: the same 180 rows, in the same order, with empty rating columns. |

- Each candidate was written by a different automatic system, and the letters are shuffled in each case. Do **not** try to work out which system wrote which candidate, and do not compare candidates with each other. Rate each candidate **only against its reference**.
- `<DATE>` and similar tokens are anonymised dates. Ignore them.
- Some reference phrases ("as before", "unchanged", "stable") refer to earlier studies. Rate only the findings they describe.

## 2. What to fill in

For every row, count the errors of each kind (an integer, 0 if none) and judge acceptability.

| Column | Definition (identical to the radiologist's) |
|---|---|
| **false** | states a kidney finding the reference does not support (an invented finding) |
| **denied** | says a finding is absent or the kidney is normal, when the reference reports that finding |
| **missed** | does not mention a finding that the reference reports (silent about it) |
| **side** | a finding placed on the wrong side |
| **size** | a size clearly different from the reference |
| **acceptable** | `yes` / `no`: would this kidney section be acceptable in this patient's report? |
| **note** | optional, at most 25 words; use it when the case is ambiguous or you think the reference itself is wrong |

## 3. Counting rules

1. **What a finding is.** Anything abnormal about the kidneys or the renal collecting system: cyst, stone, hydronephrosis or hydroureteronephrosis, mass or lesion, scarring, atrophy, nephrectomy, stent or nephrostomy, abnormal enhancement or excretion, and similar.
   - Findings limited to the ureter, bladder or other organs are out of scope. Missing them is not an error, and stating them is not an error.
2. **One finding per abnormality per side.**
   - "Multiple bilateral cysts" counts as one cyst finding per side.
   - Cysts the reference lists separately count separately.
   - A finding a candidate repeats counts once.
3. **No double counting.** Each finding gets one of false / denied / missed / side. **size** is the only category that can be added on top:
   - The finding is present but on the wrong side → **side** (not also false and missed). If its size is also clearly different, add **size** as well (worked example C).
   - The finding is present on the correct side but with a clearly different size → **size** only.
   - The reference has the finding, and the candidate says it is absent or calls that kidney or both kidneys normal → **denied**.
   - The reference has the finding, and the candidate says nothing about it → **missed**.
   - The candidate states a finding that the reference neither reports nor clearly implies → **false**.
4. **Normal statements.**
   - When the reference reports no kidney abnormality, "kidneys normal" or "no hydronephrosis" is correct (0 errors).
   - When the reference reports findings, a blanket statement such as "Kidneys: normal." or "No renal mass, cyst, calculus or hydronephrosis." counts **one denied for each reference finding it rules out**.
   - If the reference says a finding is absent ("no hydronephrosis") and the candidate says it is present, that is **false**.
5. **Sizes.**
   - Count **size** only when the reference gives a size and the candidate's size is clearly different. Rounding-level differences (1.6 vs 1.7 cm) are not errors.
   - Kidney lengths or volumes that the reference does not give are **not errors**. Measurements, structure, length and style are **not** to be rewarded or penalised.
6. **No statement.** "(no statement about the kidneys)" → missed = the number of reference findings; every other count is 0. If the reference has no kidney finding, all counts are 0.
7. **Hedged wording.**
   - "Possible", "likely" and "cannot exclude" count as stating the finding.
   - "Too small to characterise" counts as stating a lesion.
8. **Self-contradiction.** If a candidate both states and denies the same finding, count the one error that applies against the reference and say so in the note.

## 4. Acceptable (yes / no)

Answer as a radiologist signing the report would. Would this kidney section be acceptable for this patient, as written?

- Usually **no**:
  - a clinically important finding is denied or invented (for example hydronephrosis, a stone, a mass, an obstructing lesion);
  - an important finding is on the wrong side;
  - a section stays silent about a finding that matters for management.
- Can be **yes**:
  - a minor incidental finding is missed (for example one small simple cyst), when everything that is stated is correct.
- Judge only the content, not the format.

## 5. Worked example (the same one the radiologist sees)

REFERENCE: *"Unchanged 1.7 cm simple left renal cyst. Stable 8 mm right lower pole stone."*

| Candidate | false | denied | missed | side | size | acceptable |
|---|---|---|---|---|---|---|
| A: "Kidneys: normal." | 0 | 2 | 0 | 0 | 0 | no |
| B: "There is a 1.7 cm cyst in the left kidney." | 0 | 0 | 1 | 0 | 0 | your judgement |
| C: "2.5 cm cyst in the right kidney. Small left renal stone." | 0 | 0 | 0 | 2 | 1 | no |
| D: "The right kidney measures 11.2 cm." | 0 | 0 | 2 | 0 | 0 | your judgement |
| E: "(no statement about the kidneys)" | 0 | 0 | 2 | 0 | 0 | your judgement |

In C, the cyst is on the wrong side **and** a different size (side 1 + size 1), and the stone is on the wrong side (side 1).

## 6. Procedure

1. Open both files. Confirm that the Review sheet has 180 rows and the CSV has 180 rows with the same `case` and `candidate` order.
2. Work case by case (R01 → R30):
   - First, list the reference's kidney findings for yourself: finding, side, size.
   - Then rate A–F against that list.
3. Rate every row. Do not skip any, and do not leave any cell blank except `note`.
4. Check your ratings before returning them:
   - All counts are whole numbers from 0 to 9.
   - `acceptable` is exactly `yes` or `no`, in lower case.
   - Identical candidate texts with identical references have identical ratings.
   - Every "(no statement about the kidneys)" row follows rule 6.
5. Return the completed CSV:
   - It must have exactly the header `case,candidate,false,denied,missed,side,size,acceptable,note` and 180 data rows.
   - Put each note in double quotes.
   - Return it as a downloadable file named `kidney_review_llm_ratings.csv`. If you cannot create a file, return it in plain-text CSV code blocks of 30 cases each (R01–R10, R11–R20, R21–R30), with the header in the first block only.
6. Do not use web search or any outside source. Do not re-rate after you have finished, and do not give a summary of which candidates "performed best".
