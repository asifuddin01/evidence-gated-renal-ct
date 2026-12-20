# A1b — rating and analysis notes

- Amendment `929643343fca1742` (frozen 2026-12-09T13:55:28, before any A1b output). A1b.1 and A1b.2 ran in notebook 16 on Windows.
- Reference: the independent LLM rater (Opus, on a separate account), blind to the scorer and the verifier. Package: `A1b_rater_instructions.md` and 4 batch files, 476 source/rewrite pairs in random order (rating seed 1602) under neutral IDs R001–R476; the key stayed outside the package.
- Batches 1, 2 and 4 were rated once. Batch 3 was rated three times; the third run is the one saved and analysed (`A1b_ratings_opus_batch3.csv`). As reported by the author, R240 and R289 came out yes, no, yes across the three runs. With both as "no", 10/476 rewrites change the meaning instead of 12/476 (`A1b_followup.csv`).
- A1b.3 ran on the Mac on 2026-12-12 with the unchanged A1b.3 cell (only the folder paths differ), reading the copies in `stage 16/ablations/`: `A1b_summary_opus.csv`, `A1b_residual_opus.csv`.
- `A1b_followup.csv` is post hoc (Claude, 2026-12-12) and not part of the amendment's analysis plan: which reports carried the abstention clause, and what the full verifier (checks 1-3, including layout) would have issued.
