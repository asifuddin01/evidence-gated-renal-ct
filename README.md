# Evidence-Gated Automated Reporting of Renal CT

Code, stage notebooks, frozen rules, data splits and aggregate results for the paper

> Md. Asif Uddin, Niloy Farhan and Md. Golam Rabiul Alam. *Evidence-Gated Automated Reporting of Renal CT.* 2026.

- **Archived release (Zenodo):** [doi:10.5281/zenodo.25441991](https://doi.org/10.5281/zenodo.25441991)
- **Repository:** <https://github.com/asifuddin01/evidence-gated-renal-ct>

The pipeline segments the kidneys on CT, measures them with a deterministic engine, and writes a kidney report that
states only findings that passed a pre-specified validation: kidney size (length and volume) and renal cysts with their
printed size. Hydronephrosis, stones and masses are never stated and never denied; the stone detector is reported as a
detection result only, because it did not meet the bar set in advance. A verifier checks every report against the
measurements it was written from. The paper compares this report with five open report generators on 476 Merlin
scans, compares our segmenter with nnU-Net and TotalSegmentator, has the final reports reviewed blind by a radiologist
and two LLM raters, and ends with post hoc ablations. All data are public.

## Authors

- Md. Asif Uddin — md.asif.uddin@g.bracu.ac.bd
- Niloy Farhan — niloy.farhan@bracu.ac.bd
- Dr. Md. Golam Rabiul Alam — rabiul.alam@bracu.ac.bd

Department of Computer Science and Engineering, BRAC University, Dhaka, Bangladesh.

## What is in this repository

| Folder or file | Contents |
|---|---|
| `notebooks/` | the 18 stage notebooks, in the order below, with outputs removed |
| `src/` | the two pipeline modules the notebooks import: `renal_measure.py` (measurement engine 8.3.4) and `renal_stones.py` (stone inventory 9c.1) |
| `tools/` | `robust_download.py`, a resumable downloader with size and MD5 checks (used for AMOS22) |
| `splits/` | the segmentation data split on public data (KiTS23 and AMOS22 case names), ours and the nnU-Net fold-0 version |
| `results/` | aggregate result tables, laid out as the pipeline's `data/derived/results/` folder, plus `segmenter/` (training log) |
| `environment/` | pinned package lists for the five Python environments; `requirements.txt` points to the main one |
| `figures/` | the scripts that drew the paper's figures from the result files: `make_figures_public.py` (Figs. 2–8 and S1–S3; run with `--sources` set to a folder that holds `results/`) and `fig1_public_build.py` (Fig. 1); Fig. S2 also needs per-case measurement pairs that are not included |
| `MANIFEST.csv` | size and SHA-256 of every file in this repository |
| `CITATION.cff` | how to cite this release |

**Not included:** CT images, segmentation masks, model weights and per-case outputs for Merlin (data-use terms). The
only case identifiers in this repository are public-dataset IDs (KiTS23, AMOS22 and Merlin).

### Public-data-only copy

This repository holds the work on public data only. Notebook cells, result rows and parts of the ablation plan that
concern a private dataset, which is not part of the paper, were removed: section A0 and that dataset's arms of A2,
A3 and A4 in notebook 16; its existence check in `00_verify_assets`; the matching rows of the files in
`results/ablations/`. Notebook 17 is cut to its cell 17.1 (the Dice values of Table 2). The released ablation plan
(`results/ablations/ablation_plan.json`) is redacted the same way, so its own hash is `30c3d14e6bf8e729`; the hash of
the full plan as frozen, which the paper gives (Table S3), is `e396f6c960a7a355` and is kept in that file. Each
notebook says at its top what was removed.

## Frozen components

| Component | Version or SHA-256 (first 16 hex digits) |
|---|---|
| Segmenter checkpoint `ckpt_01` | 9de3f1c3e1ab6c6c |
| Measurement engine `renal_measure` | 8.3.4 |
| Stone inventory `renal_stones` | 9c.1 |
| Claims | 9.2 |
| Report template and verifier | 10.2 |
| Report parser (shared by stages 10, 11 and 14) | v5 |
| Evaluation set (476 scans), scan-list fingerprint | e4543c1413a839bc |
| Ablation plan (as frozen; the copy here is redacted, see above) | e396f6c960a7a355 |
| Ablation amendment A1b | 929643343fca1742 |

## Environment

The notebooks ran on a Windows workstation with one NVIDIA RTX A6000 (48 GB), in five Python virtual environments.
Each list in `environment/` is the exact `pip freeze` of one environment, taken after the runs; the only additions
are the PyTorch index line and, for the pipeline environment, a Windows-only marker on `pywinpty`.

| Environment (Jupyter kernel) | Python | PyTorch | Used by |
|---|---|---|---|
| `pipeline` (main `.venv`) | 3.12 | 2.6.0 + CUDA 12.4 | 00, 01, 08a, 08b, 09, 09c, 10, 11, 14, 17; 13 (N.6); 16 (except A1.1, A1b.1) |
| `nnunet` (*Kidney - nnU-Net*) | 3.10 | 2.14.1 + CUDA 13.0 | 13 (N.0–N.5) |
| `vlm` (*Kidney - VLM baselines*) | 3.10 | 2.14.1 + CUDA 13.0 | 10f, 10r; 16 (A1.1, A1b.1) |
| `merlin` (*Kidney - Merlin*) | 3.10 | 2.14.1 + CUDA 13.0 | 12a |
| `hulu` (*Kidney - Hulu-Med*) | 3.10 | 2.14.1 + CUDA 13.0 | 12b, 12c |

The pinned PyTorch builds need an NVIDIA GPU on Windows or Linux.

```bash
# Linux shell; on Windows use  py -3.12 -m venv .venv  and  .venv\Scripts\pip
python3.12 -m venv .venv
.venv/bin/pip install -r environment/requirements-pipeline.txt
python3.10 -m venv envs/vlm
envs/vlm/bin/pip install -r environment/requirements-vlm.txt     # likewise nnunet, merlin and hulu
```

Register each environment as a Jupyter kernel (`python -m ipykernel install --user --name <name>`) and use the kernel
each notebook section names. The notebooks set `HF_HOME`, `TORCH_HOME` and `TOTALSEG_HOME_DIR` inside their own
process only, so model downloads go to the project's data folder and nothing else on the machine is affected.

## Data

| Dataset | Role | Where to get it |
|---|---|---|
| KiTS23 | segmentation training and test; cyst and tumour masks | <https://github.com/neheller/kits23> — install the package (commit pinned in `requirements-pipeline.txt`) and run `kits23_download_data` |
| AMOS22 (CT part) | segmentation training and test | Zenodo record 7262581, `amos22.zip`: <https://zenodo.org/records/7262581> (`tools/robust_download.py` downloads it with resume and checks) |
| Merlin | cohort run, claims, report comparison (476 evaluation scans) | Stanford AIMI, after accepting the data-use agreement: <https://stanfordaimi.azurewebsites.net/datasets/60b9c7ff-877b-48ce-96c3-0194c8205c40> (images by `azcopy` with your SAS link, as in notebook 00) |

## Models

| Model | Role | Source and revision |
|---|---|---|
| Our kidney segmenter (MONAI U-Net, `ckpt_01`) | every stage | trained in notebook 01; checkpoint not in this repository |
| nnU-Net v2 (ResEnc-L, `3d_fullres`, fold 0 = our split) | segmentation baseline | `nnunetv2` 2.8.1, trained in notebook 13; weights not included |
| TotalSegmentator (`total`, fast) | segmentation baseline | `TotalSegmentator` 2.18.0; weights download on first use |
| MedGemma 1.5 4B | report generator; rephrasing in A1 and A1b | [`google/medgemma-1.5-4b-it`](https://huggingface.co/google/medgemma-1.5-4b-it) @ `91850547d9f0b2fdd21aa7c5f4f3d1a8a52c243b` (gated: accept the terms on Hugging Face and log in first) |
| NV-Reason-CT | report generator | [`nvidia/NV-Reason-CT`](https://huggingface.co/nvidia/NV-Reason-CT) @ `386b93e034983f6c1fc841a43833a1b6a0cd9c13` |
| Merlin | report generator | [`stanfordmimi/Merlin`](https://huggingface.co/stanfordmimi/Merlin) @ `8789c761787c7686e45c7bc95036adb804c1cfa0` (report-generation checkpoint) with [`StanfordAIMI/RadLLaMA-7b`](https://huggingface.co/StanfordAIMI/RadLLaMA-7b) @ `bf6783d7d4a845159ebb6c2cccca0001cd1336cb`; code [StanfordMIMI/Merlin](https://github.com/StanfordMIMI/Merlin) @ `e1552df7` |
| Hulu-Med-14B | report generator | [`ZJU-AI4H/Hulu-Med-14B`](https://huggingface.co/ZJU-AI4H/Hulu-Med-14B) @ `b30d9161b8c23a79e20e1eca3891f63697531904` |
| Hulu-Med-32B (8-bit) | report generator | [`ZJU-AI4H/Hulu-Med-32B`](https://huggingface.co/ZJU-AI4H/Hulu-Med-32B) @ `dfac09d0653d00ac974c02a09caacaaab22fa819` |

The exact revisions, licences and file sizes are recorded in `results/verify/baseline_weights.json`
(notebook `00_verify_assets` downloads them).

## Running the stages

Run the notebooks in this order. Each cell is self-contained (it sets its own paths and imports), long jobs keep a
ledger and resume after an interruption, and the later notebooks check the frozen components' hashes before using
them.

| Step | Notebook | Environment | Needs | What it does | Main outputs in `results/` |
|---|---|---|---|---|---|
| 1 | `00_setup_and_data` | pipeline | network | data download, Merlin cohort, sinus derivation on human masks, TotalSegmentator on KiTS23 | `sinus_kits23.json`, `sinus_amos22.json`, `kits_full_pass.json` |
| 2 | `00_verify_assets` | pipeline | network | checks data, splits, environments and weights; downloads the baseline models at fixed revisions | `verify/` |
| 3 | `01_segmentation_training` | pipeline | GPU | trains our segmenter on KiTS23 + AMOS22; test Dice; production masks for Merlin; sinus reference | `production_spec.json`, `sinus_reference_production.json`, `segmenter/` |
| 4 | `08a_engine_audit` | pipeline | CPU | writes engine 8.3.4 to `renal_measure.py`; focal-lesion audit; blinded held-out cyst read | `stage8/` |
| 5 | `08b_engine_cohort` | pipeline | CPU (GPU for 08.4) | frozen engine on the Merlin cohort; agreement with human masks | per-case only (kept private) |
| 6 | `09_claims` | pipeline | CPU | split, atypical-kidney gate, hydronephrosis rule, cyst claims, the claims file; blinded hydronephrosis read | `stage9/` |
| 7 | `09c_stones` | pipeline | CPU | stone labels from report text; writes `renal_stones.py`; rule chosen on train, tested once; blinded read | `stage9c/` |
| 8 | `10_template_report` | pipeline | CPU | shared parser v5, template 10.2 and verifier; writes and verifies every report | `stage10/` |
| 9 | `10f_baseline_feasibility` | vlm | GPU | NV-Reason-CT and MedGemma: environment and feasibility; the evaluation set | `baselines/` |
| 10 | `10r_baseline_runs` | vlm | GPU | NV-Reason-CT and MedGemma on the 476 evaluation scans | per-case only |
| 11 | `12a_merlin_reports` | merlin | GPU | Merlin report generator on the same scans | per-case only |
| 12 | `12b_hulu14_reports`, `12c_hulu32_8bit_reports` | hulu | GPU | Hulu-Med 14B and 32B (8-bit) on the same scans | per-case only |
| 13 | `11_compare_reports` | pipeline | CPU | one parser for all six systems: behaviour, accuracy per finding, side; our stone detector on the same scans | `compare/` |
| 14 | `13_nnunet_baseline` | nnunet, then pipeline | GPU | nnU-Net v2 on our split, scored against ours | `stage13/` |
| 15 | `14_radiologist_review` | pipeline | CPU | blinded kidney-section review by a radiologist and two LLM raters | `stage14/` |
| 16 | `16_ablations` | pipeline, vlm | GPU | post hoc ablations A1–A4 and the dated amendment A1b | `ablations/` |
| 17 | `17_test_dice` | pipeline | CPU | Dice of the three segmenters on the 118 test cases (Table 2) | `ablations/A2_test_dice*.csv` |

Notebook numbers follow the project's stage numbers, so they have gaps.

### Paths

The notebooks are the cells as run, so their paths point at the root folder used for the paper, `F:\kidney`:

```text
F:\kidney\
├── code\        the notebooks with src\*.py beside them, ckpt_01\ (segmenter checkpoint), .venv\ (pipeline environment)
├── envs\        vlm\, merlin\, hulu\, nnunet\
└── data\
    ├── kits23\, amos22\amos22\, merlin\    the public datasets (merlin\ct\… images, merlin\meta\… metadata)
    ├── nnunet\, totalseg\                  nnU-Net folders; TotalSegmentator predictions
    ├── _hf\, _totalseg\, _torch\           model caches, set per process
    └── derived\                            everything the notebooks write; derived\results\ is what results/ mirrors
```

To run elsewhere, create the same folders under another root and replace `F:\kidney` (and `F:/kidney`) in the
notebooks with it; on Linux also use `/` in those paths. The PowerShell steps that create the environments (in 12a,
12b, 12c and 13) correspond to the `venv` and `pip install -r` commands above. The nnU-Net launcher that 13 (N.3)
writes, `train_fold0.bat`, runs `nnUNetv2_train <dataset> 3d_fullres 0 -p <plans> -tr nnUNetTrainer_ckpt5 --c`; on
Linux run that command directly.

## How the outputs map to the paper

| Paper item | Table / figure | Files in `results/` | Made by |
|---|---|---|---|
| Datasets and the evaluation set | Table 1, Fig. 2; weights, Eqs. 1–2 | `production_spec.json`, `baselines/eval_scans.json` | 01, 10f |
| Segmentation: ours, nnU-Net, TotalSegmentator on 118 test cases | Table 2, Fig. 4 | `stage13/nnunet_vs_ours_*.csv`, `ablations/A2_test_dice*.csv` | 13 (N.6), 17 |
| Cyst statements: blinded held-out read | Table 3 | `stage8/focal_review_meta.json` | 08a (08.3e–f) |
| Claim rules: hydronephrosis tiers, stone rule | Table 3, Fig. 5, Table S4 | `stage9/*.json`, `stage9c/stone_rule.json` | 09, 09c |
| Report template and verifier | Box 1, Fig. 3a | `stage10/reports_meta.json` | 10 |
| Kidney statements: ours vs five report generators (476 scans) | Table 4, Fig. 6, Table S6 | `compare/accuracy.csv`, `compare/behaviour.csv`, `compare/laterality.csv` | 11 |
| Stone detector vs the generators | Table 4B, Fig. 5 | `compare/stone_detector_vs_baselines.csv` | 11 (11.7) |
| Blinded review: radiologist and two LLM raters | Fig. 7, Table S5 | `stage14/*.csv`; rater instructions `stage14/llm_rater_instructions.md` | 14 |
| Ablations A1–A4 | Table 5, Fig. 8 | `ablations/A1_*` … `A4_*`, `ablation_plan.json`, `summary.json` | 16 |
| Amendment A1b: free rephrasing, rated by an independent rater | Table 5, Fig. 3b | `ablations/A1b_*` (`A1b_followup.csv` is post hoc; `A1b_notes.md` records the rating runs; `A1b_rater_instructions.md` is what the rater was given) | 16 (A1b.1–A1b.3) |
| Model revisions and asset check | Table S1 | `verify/` | 00_verify_assets |
| Segmenter training curve | Fig. S1 | `segmenter/ckpt_01_training_log.csv` | 01 |

JSON files are strict (non-finite values written as `null`). Estimates on the Merlin evaluation set are weighted back
to the 2,339-scan test pool where the notebooks say so (the paper's Eqs. 1–2).

## About this release

- Version v1.0.0, prepared on 2026-12-20 from the project's repository as a public-data-only copy (see above), with
  a fresh history.
- Housekeeping cells that did not produce results were removed (disk clean-up, folder maps, a one-off Hugging Face
  login), the A1b cells were placed after A1.2 in notebook 16, and an early draft of the stage-8 notebook, replaced by
  08a and 08b, was left out.

## Citation

```bibtex
@misc{uddin2026evidencegated,
  title  = {Evidence-Gated Automated Reporting of Renal {CT}},
  author = {Uddin, Md. Asif and Farhan, Niloy and Alam, Md. Golam Rabiul},
  year   = {2026}
}

@misc{uddin2026evidencegatedcode,
  title     = {Evidence-Gated Automated Reporting of Renal {CT}: code and aggregate results},
  author    = {Uddin, Md. Asif and Farhan, Niloy and Alam, Md. Golam Rabiul},
  year      = {2026},
  version   = {v1.0.0},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.25441991},
  url       = {https://github.com/asifuddin01/evidence-gated-renal-ct}
}
```

## Licence

MIT for the code in this repository (see `LICENSE`). The datasets and third-party models keep their own licences
and terms of use.
