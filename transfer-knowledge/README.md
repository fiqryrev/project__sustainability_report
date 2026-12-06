# Transfer knowledge: run the disclosure classifier work on another PC

This folder moves the Symbolic / Substantial / Other classifier work (notebook, experiments, notes) from the
MacBook to another machine, for example an AMD-based desktop PC.

**The GitHub repo is public.** Labelled data never goes into git. It travels through a private Google Drive
folder instead (the "transfer bundle", built on the Mac as `~/Downloads/sustainability-ml-transfer/`).

| What | Where it comes from |
|---|---|
| Code, notebook (no outputs), guides, scripts | `git clone` (this repo) |
| Human labels, silver labels, research notes, executed notebook, Claude session | Google Drive transfer bundle |
| Report text (for new silver labels or scoring reports) | Google Drive bundle, `extracted_text_ocr_2025.zip` |
| Python packages, model weights | Installed and downloaded on the PC (step 3) |

Files in this folder:
- `README.md` (this file): setup steps.
- `HANDOFF.md`: everything a new Claude session needs to continue the work.
- `requirements-ml.txt`: Python packages for the ML work.
- `check_env.py`: checks packages and whether PyTorch sees a GPU.
- `scripts/`: the silver-label and agreement scripts used outside the notebook.

## 1. Is it normal that training slows the Mac down?

Yes. The MacBook has 16 GB of unified memory shared by the CPU, the GPU and every app. Training a
transformer (SetFit, ClimateBERT, RoBERTa) loads the model, its gradients and optimizer state into that
memory and keeps the GPU busy, so the rest of the system swaps. During the run free memory dropped to
about 6%. A desktop with a separate GPU (its own VRAM) or Google Colab avoids this.

## 2. Get the code and the bundle onto the PC

1. Clone the repo:
   ```bash
   git clone https://github.com/fiqryrev/project__sustainability_report.git
   ```
   Use the branch where this folder was committed (check `git branch -a`).
2. Download the transfer bundle folder from Google Drive and unzip it anywhere.
3. Copy files from the bundle into the clone (paths relative to the repo root):

   | Bundle path | Put it in the repo at |
   |---|---|
   | `data/File Sample 200 - Yudhis - Labelled.csv` | `data/labels/` |
   | `data/silver_labels_800.csv` | `data/labels/` |
   | `notes/` (whole folder) | `.notes/` |
   | `notebook_executed/*.ipynb` | `.notes/artifacts/notebook_executed/` (optional, to see outputs; keep it out of `notebooks/`, which is tracked) |
   | `extracted_text_ocr_2025.zip` | unzip into `output/extracted_text/` (optional) |

   `data/`, `output/` and `.notes/` are not tracked by git, so nothing private gets committed by accident.

### Update bundles (v2 and later)

Later bundles (for example `sustainability-ml-transfer-v2`) are built to **overwrite** the first one. Inside:
`repo/` mirrors the repo root, `claude/` holds the session and memory, and `apply_update.py` copies both into
place. It only writes git-ignored paths, keeps files that exist only on the PC, backs up every file it
replaces, and merges the memory index instead of replacing it.

```bash
python <bundle>/apply_update.py --repo .            # dry run: lists NEW / REPLACE / SAME
python <bundle>/apply_update.py --repo . --apply    # copy, with backup in <bundle>/_backup_<time>/
```

Or open Claude Code in the repo and paste the prompt from the bundle's `APPLY_WITH_CLAUDE.md`.

## 3. Install Python and packages

Python 3.12 is what was tested (3.10 to 3.12 work).

```bash
cd project__sustainability_report
python -m venv .venv-ml
```

Activate it: Windows PowerShell `.venv-ml\Scripts\Activate.ps1`, Linux or WSL `source .venv-ml/bin/activate`.

**Install PyTorch first, for your GPU.** Check what is in the PC (Windows: Task Manager > Performance > GPU).

| PC setup | What to install | Notes |
|---|---|---|
| NVIDIA GPU (Windows or Linux) | the CUDA build from the selector at pytorch.org/get-started/locally | Best local option. SetFit and fine-tuning run fast. |
| AMD Radeon GPU on Linux | the ROCm build from the same selector | Needs a ROCm-supported card (recent RX 7000 or newer is the safe bet). |
| AMD Radeon GPU on Windows | check AMD's current ROCm-on-Windows / PyTorch notes, or use WSL2 + Ubuntu with the ROCm build | Support depends on card and driver. If it fails, fall back to CPU + Colab. |
| AMD CPU only, or GPU not supported | `pip install torch` (CPU build) | Fast models are fine. Run SetFit and fine-tuning on Colab. |

Then:

```bash
pip install -r transfer-knowledge/requirements-ml.txt
python transfer-knowledge/check_env.py
```

`check_env.py` prints which accelerator PyTorch uses. ROCm on AMD shows up as `cuda` inside PyTorch, so the
notebook needs no change.

Model weights (bge, e5, ClimateBERT, RoBERTa) download automatically from Hugging Face on first use,
about 3 GB in total.

## 4. Run the work

**Notebook (all experiments):**
```bash
jupyter notebook notebooks/001-disclosure-classifier-colab.ipynb
```
It finds the CSVs in `data/labels/`. Switches at the top: `QUICK_MODE`, `RUN_SETFIT`, `RUN_FINETUNE`,
`USE_SILVER`, `DL_REPEATS`. On a CPU-only PC set `RUN_SETFIT = False` and `RUN_FINETUNE = False`, or run
the whole notebook on Google Colab (T4 GPU) and upload the two CSVs when asked.

**Scripts (outside the notebook):**
```bash
# Blind agreement between two label files (human vs Claude)
python transfer-knowledge/scripts/agreement.py "data/labels/File Sample 200 - Yudhis - Labelled.csv" <claude_labels.csv> <out_disagreements.csv>

# Build a new stratified sentence sample for silver labelling (needs output/extracted_text/)
python transfer-knowledge/scripts/build_silver_pool.py output/extracted_text "data/labels/File Sample 200 - Yudhis - Labelled.csv" data/labels/silver_round2 800

# Human-only vs human+silver experiment (scored on human labels only)
python transfer-knowledge/scripts/run_silver_experiment.py "data/labels/File Sample 200 - Yudhis - Labelled.csv" data/labels/silver_labels_800.csv results_silver.csv nb feat e5 bgel
python transfer-knowledge/scripts/run_silver_experiment.py "data/labels/File Sample 200 - Yudhis - Labelled.csv" data/labels/silver_labels_800.csv results_slow.csv climatebert setfit --only=human+silver
```

## 5. Continue with Claude on the PC

Two ways. The first is the reliable one.

**A. Fresh session with the handoff (recommended).** Open Claude Code in the cloned repo and say:
> Read transfer-knowledge/HANDOFF.md and .notes/*.md, then continue from "Next steps".

Also copy the bundle's `claude-session/memory/` files into the PC's Claude project memory folder (see B,
step 2) so the project memory carries over.

**B. Resume the exact Mac session.** Claude Code stores each session as a `.jsonl` file under
`~/.claude/projects/<folder named after the project path>/` (Windows: `%USERPROFILE%\.claude\projects\`).
1. On the PC, run `claude` once inside the cloned repo and exit. A new folder for the clone appears under
   `.claude/projects/`.
2. Copy `claude-session/<session-id>.jsonl` and the `memory/` folder from the bundle into that folder.
3. Run `claude --resume` in the repo and pick the session.

The resumed transcript still refers to Mac paths and Mac-only temporary files, so give it a nudge such as
"we are now on the PC; paths are relative to the repo; data is in data/labels/". The bundle copy of the
session is a snapshot from the moment it was made.
