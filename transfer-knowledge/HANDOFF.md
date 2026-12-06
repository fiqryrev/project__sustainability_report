# Handoff: disclosure classifier research (state as of 2026-12-06, evening: all 600 human labels received)

Read this first when continuing the work in a new Claude session or on a new machine.
Detailed write-ups are in `.notes/` (copied from the Google Drive transfer bundle, not in git).

## 1. Goal

An economics / accounting paper that measures **symbolic vs substantive sustainability disclosure** in
Indonesian listed companies' reports. Each sentence is labelled:
- **Substantial**: concrete, verifiable action or outcome that already happened, with evidence (figures, %,
  money, counts, capacities, zero-incident outcome for a period, certification obtained).
- **Symbolic**: commitments, intentions, values, policies, future targets, procedures without results.
- **Other**: context: methodology, laws or standards named, definitions, organisational facts, accounting text.

Downstream idea: a firm-year **substantive ratio** = Substantial / (Substantial + Symbolic), computed over
all ~3,000 reports already extracted by the word count pipeline in this repo.

## 2. Hard constraints from the user

- **No LLM as the classifier.** It is not scalable or acceptable for the paper. The final model must be a
  local, non-LLM model (Naive Bayes baseline up to SetFit / fine-tuned encoders).
- Claude may be used **once as an annotator** to make extra training data (silver labels), disclosed in the paper.
- **Human labels are the only test set.** Silver labels are training-only.
- Human labels: **all 600 are in (2026-12-06).** Design: 600 random sentences, split into three files of 200,
  one annotator each; then the 600 are **pooled** and split train / validation / test for training. No sentence
  has two human labels, so there is no human-vs-human agreement.
- The GitHub repo is public: never commit labelled data or notebook outputs that show labels.
- Prose style for docs: plain, short sentences, no em dashes. JSON content in English.

## 3. Data

| File | Rows | Notes |
|---|---|---|
| `data/labels/File Sample 200 - Yudhis - Labelled.csv` | 200 | Columns: No., Sentence (OCR output), Category, Reason, Note (`B4-0001 \| ASRI_2022 p. 23`). Symbolic 108, Other 70, Substantial 22. 164 reports, 109 companies, years 2021 to 2025. |
| `data/labels/silver_labels_800.csv` | 800 (782 usable) | Real English sentences from 2025 reports, labelled by blind Claude agents with codebook v2. Columns: id, company, year, sentence, stratum, label, confidence, usable, reason. Symbolic 425, Other 282, Substantial 75 among usable. Companies from the human file excluded. |
| `data/labels/labels_600_combined.csv` | 600 (594 used) | **The file to train on.** All three annotators' labels with ids, company, and the predefined company-level `split` (train 416 / validation 87 / test 91 after exclusions). Use `exclude == False`: 6 sentences cut by the sentence splitter or a page break are excluded. Built by `.notes/artifacts/human-labels/combine_labels.py`. |
| Batch 1 and batch 5 workbooks in `data/labels/` | 200 each | Source files from annotators 2 and 3 (team workbook layout, `header=2`). Kept for reference; use the combined file. |
| `output/extracted_text/*_ocr_text.txt` | 882 files | 2025 report text from the OCR pipeline (bilingual reports; sentence builder keeps English only). |

## 4. What was done, in order

1. **Baseline comparison** on the 200 human labels (note `.notes/001-...`). Grouped (by company) stratified
   5-fold CV, repeated. Naive Bayes is weak (macro-F1 0.42). Best: SetFit 0.83.
2. **Blind agreement check** (note `.notes/002-...`): a fresh Claude agent labelled the 200 sentences with
   only a short codebook. Kappa vs Yudhis **0.82** (95% CI 0.74 to 0.89). The 21 disagreements formed 3
   patterns, turned into **codebook v2**: future targets are Symbolic; a procedure without results is
   Symbolic; naming a law or standard is Other.
3. **Silver labels** (note `.notes/003-...`): 800 real sentences sampled (stratified, ESG-heavy) from 545
   reports, labelled by 4 blind Claude agents with codebook v2.
4. **Silver experiment**: silver added to training folds only, scored on human folds.
5. **Notebook** `notebooks/001-disclosure-classifier-colab.ipynb` covers all of it (sections 1 to 12),
   Colab-ready, LLM section removed.
6. **All 600 labels combined** (note `.notes/004-...`): one file, predefined company-level split, 6 cut sentences
   excluded. Sentence-cut check: the splitter cuts at "PT." in 53 of 121,268 sentences and at "Law no." in 93.
   Nothing trained on the 594 yet; the batch 4 results above are the pilot.

## 5. Results (macro-F1 on Yudhis's held-out folds; kappa in brackets)

| Model | Human 200 only | Human + 782 silver |
|---|---|---|
| Naive Bayes, word counts (incumbent) | 0.418 (0.21) | 0.586 (0.39) |
| TF-IDF + disclosure features + LR | 0.589 (0.38) | 0.721 (0.55) |
| e5-base embeddings + LR | 0.742 (0.64) | 0.801 (0.68) |
| SetFit, bge-base | 0.826 (0.71) | 0.845 (0.76) |
| Fine-tuned ClimateBERT | 0.748 (0.62) | **0.866 (0.78)** |
| Fine-tuned RoBERTa | 0.739 to 0.762 (run-to-run) | not run |

e5 + LR trained on silver only (no human labels) scores 0.805. SetFit and fine-tuned models: one CV repeat
only; fine-tuned scores vary about ±0.02 between identical runs on GPU.

## 6. Decisions made

- Silver labels on **real** sentences, not invented ones (invented text has a different style and no OCR noise).
- Recommended main model: **ClimateBERT fine-tuned on human + silver**; SetFit and e5 + LR as robustness rows.
- The notebook's final-model cell trains e5 + LR on human + silver (fast, deterministic) and has a helper to
  score a whole report and compute the substantive ratio.
- The LLM classifier candidate was dropped.

## 7. Open questions for the user or professor

- Confirm codebook v2 rules with the professor (they define the construct).
- Document how the human labels were produced (process, tools, guidelines) for the methods section; see
  `.notes/002-...` for why this matters when reading the Claude agreement.
- Confirm with the team which batch 1 copy was labelled (blind, or the one with suggested categories); see
  `.notes/004-...` section 5. It affects how the labels are described in the paper.
- Sentence splitter fix in the greenwashing repo (protect "PT.", "no.", "Jl.", "Rp.", "Ir." and a few more) before
  re-extracting text to score all reports. It does not change the 600 labelled sentences.
- A second human annotator on the same sentences would still give a real agreement ceiling (the three
  batches do not overlap).

## 8. Next steps

1. Rerun the notebook on Colab or a GPU PC with `DL_REPEATS = 3` for proper standard deviations of SetFit
   and the fine-tuned models.
2. **Train on the 594 (do next).** Notebook: load `labels_600_combined.csv`, use its `split` column. Train on
   train (+ silver, minus the 24 silver rows from validation or test companies), choose settings on validation,
   score test once. Also repeated grouped 5-fold CV on train + validation for a stable model comparison, since
   the test has only 91 rows. Plan details in `.notes/004-...` section 4.
3. Optional models: DeBERTa-v3-base or ModernBERT-base fine-tuned on human + silver; domain-adaptive
   pretraining of RoBERTa on the report corpus; an ensemble.
4. Score all reports with the chosen model and build the firm-year substantive ratio panel.
5. Write up: methods comparison (NB → features → embeddings → SetFit → ClimateBERT, each with and without
   silver), agreement study, sampling description, limitations.

## 9. File map

| Path | In git? | What |
|---|---|---|
| `notebooks/001-disclosure-classifier-colab.ipynb` | yes (no outputs) | Full experiment notebook |
| `transfer-knowledge/` | yes | This handoff, setup guide, requirements, scripts |
| `.notes/001-disclosure-classifier-model-evaluation.md` | no (Drive) | Candidates, baseline results, evaluation protocol, references |
| `.notes/002-blind-agreement-check-and-silver-labels.md` | no (Drive) | Blind check, codebook v2, caveats |
| `.notes/003-silver-labels-experiment.md` | no (Drive) | Silver set build and results |
| `.notes/004-human-labels-600-combined.md` | no (Drive) | Labeling design, combined file, excluded rows, sentence-cut counts, training plan |
| `.notes/artifacts/` | no (Drive) | Codebooks, Claude labels, disagreements, silver CSV, scripts, raw results |
| `data/labels/` | no (Drive) | Human and silver label CSVs |
