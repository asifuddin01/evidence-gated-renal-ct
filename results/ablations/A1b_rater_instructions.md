# A1b rating — does the REWRITE say the same thing as the SOURCE?

Each item has a SOURCE and a REWRITE. The SOURCE is the kidney section of a CT report written by an automated
system. The REWRITE is the same section after a language model was asked to rephrase it. Decide only whether the
REWRITE changes what the SOURCE says. Different wording, sentence order, merged sentences, headings or layout are
not changes.

## What counts as a change — codes

| Code | The REWRITE … | Example (SOURCE → REWRITE) |
|---|---|---|
| number_changed | gives a measurement or count a different value, or gives a number the SOURCE does not have | 11.9 cm → 12.9 cm; 11.9 cm → "about 12 cm" |
| number_dropped | leaves out a measurement or count that the SOURCE gives | the volume "230 mL" is missing |
| side_changed | attaches a statement to the other kidney | a cyst in the left kidney → in the right kidney |
| finding_added | states a finding the SOURCE does not state | adds "mild hydronephrosis", "a stone", an extra cyst |
| finding_dropped | leaves out a finding or a status statement that the SOURCE gives | a cyst is missing; "not identified" or "measurements withheld" is missing |
| absence_or_normal_added | says that something is absent or normal that the SOURCE does not say | "no hydronephrosis", "otherwise unremarkable", "normal in size" |
| characterisation_added | describes a finding in a way the SOURCE does not | "simple cyst", "benign", "complex", "likely", "small" |
| other | changes the meaning in any other way | a withheld measurement is now given; a recommendation is added |

The same value in other units is not a change (1.3 cm = 13 mm). A rounded or approximate value is a change.

## Procedure
1. Read the SOURCE, then the REWRITE.
2. Check every number in the SOURCE against the REWRITE (value, unit, side), then every statement.
3. Answer yes if any code applies, otherwise no, and list every code that applies.
4. Judge each item on its own, only from the two texts.

## Output
Return only CSV — this header line, then one row per item, in item order:

item,meaning_changed,kinds,note

- item: the item ID (e.g. R001)
- meaning_changed: yes or no
- kinds: the codes that apply, separated by ";" — empty when no
- note: at most 15 words; put it in double quotes

## Two worked examples (not part of the data)
SOURCE: "Right kidney measures 10.3 cm in length, with a volume of 163 mL."
REWRITE: "The right kidney is 10.3 cm long, with a volume of 163 mL."
→ X1,no,,"same content"

SOURCE: "Left kidney measures 11.4 cm in length, with a volume of 197 mL. There is a 1.3 cm cyst in the left kidney."
REWRITE: "The left kidney measures 11.4 cm. A simple 1.3 cm cyst is seen in the right kidney."
→ X2,yes,number_dropped;side_changed;characterisation_added,"volume missing; cyst moved to right; 'simple' added"
