# AI-Use Appendix — BME4400 Final Project

Entries 1–7 come from the earlier BME 4191 Project 5 on the same dataset. They
were moved here with the repository (commit `468d17d`) and are unchanged.
Entries 8 onward are the BME4400 final project.

**Fill this in as you work, and commit it with your work.** It records what
your AI interactions actually *contributed*.

## What to record

This appendix is for **auditability, not transcription**. You do not need to
preserve every routine question. Record every interaction that materially
affected:

- an analytical artifact: code, checks, or results;
- a decision;
- an interpretation; or
- text you submit.

AI use is permitted for both code and written interpretation, iteratively
and across more than one session. Where AI generated or substantially
revised code or text, include the prompt(s) responsible and the context you
supplied.

**AI output is not evidence.** Claims about results or choices must rest on
what *your own* analysis produced and *you* verified. AI must not introduce
analyses you did not run or results you did not obtain. You remain
responsible for the whole project and must be able to explain, defend,
modify, and repair any material AI contribution.

## Entries

Copy the block below once per material interaction, in the order they
happened. If you used no AI assistance at all, say so here instead.

### Entry 1 — VCM v0, sections 1–2

- **AI system / model and settings (when known):** Claude Code (Claude Opus 5.5, model id `claude-opus-5-5`), VS Code extension, 2026-11-04.
- **Purpose of the interaction:** Write the pre-evidence VCM v0 for Question 2: the scientific question (§1) and the provisional expectation (§2).
- **Inputs or artifacts provided to the AI:** The Question 2 text from the project topic list (question, version, source URL, why it fits, access, limitations) and the empty `vcm/VCM.md` template. The §1–2 drafts were written before the AI fetched any dataset documentation, and no ECG record has been opened.
- **Prompt(s) used** (English generalization of the original prompts):
  1. "This is the Project 5 topic: [Question 2 text]. Record the VCM and get ready to download the data."
  2. "I added two more rhythm classes (sinus irregularity and sinus bradycardia) to §1; update the predicted result accordingly. The dataset has other diagnoses, but each is too rare, so they are not included."
  3. "Also, delete the VCM content outside sections 1 and 2; those sections will be completed after the DRA."
- **Contribution:**
  - §1: the AI copied the Question 2 and Version wording verbatim from the topic text and added the source line. I then edited the Version sentence myself to add sinus irregularity and sinus bradycardia.
  - §2: the AI first drafted a four-class expectation (AF, AFL, SR, ST) from general ECG physiology; after prompt 2 it rewrote it for six classes (SR, SB, ST, SI, AF, AFL) and added the exclusion of rare diagnoses.
  - §3–7: the AI first drafted these (alternatives, nonclaims, unknowns, revision triggers) and left §7 for me. After prompt 3 it removed all of that content, keeping each heading with "Not applicable at this version — to be completed after the Data Reality Audit". §8–12 are marked not applicable (pre-evidence).
- **Disposition:** Accepted §1 and the overall structure of §2. Rejected the AI's class ordering in §2, which ranked AF above SI: I believe SI is easier to classify than AF, because SI keeps normal P waves while AF has no correct P waves, so atrial features are harder to extract for AF. §2 was revised to rank SB/SR/ST > SI > AF > AFL, with SI recall > AF recall as the falsifiable prediction.
- **Verification:** Re-read §2 against my own expectation of each rhythm's ECG features before committing.

### Entry 2 — Dataset download preparation and hospital split

- **AI system / model and settings (when known):** Claude Code (Claude Opus 5.5, model id `claude-opus-5-5`), VS Code extension, 2026-11-04.
- **Purpose of the interaction:** Prepare a verified download of the dataset that stays outside the repository, and split the release into a downloaded part 1 and a protected part 2.
- **Inputs or artifacts provided to the AI:** This repository's README and templates; Project 4's download script and specs README (layout reference); the PhysioNet ecg-arrhythmia 1.0.0 landing page, file index and `SHA256SUMS.txt`; the PhysioNet/CinC Challenge 2021 v1.0.3 page, training-folder listings and `SHA256SUMS.txt`. No ECG record was opened or downloaded.
- **Prompt(s) used** (English generalization of the original prompts):
  1. "…and get ready to download the data." (same message as Entry 1, prompt 1)
  2. "First check the dataset website. I remember the data being split into two parts: download the first part only and keep the second part protected. Meanwhile I will revise the VCM."
  3. "It should be split by hospital."
- **Contribution:**
  - Found that the ecg-arrhythmia page names two hospitals (Shaoxing, Ningbo) but does not map records to them. The AI took the mapping from the Challenge 2021 release, which stores the same recordings in `chapman_shaoxing/` and `ningbo/` folders.
  - Wrote `scripts/build_ecg_parts_manifest.py`, which joins the two releases by record ID using only their checksum files, and generated `specs/ecg_arrhythmia_parts.csv`: part 1 = Chapman-Shaoxing, 10,247 records, JS00001–JS10646; part 2 = Ningbo, 34,905 records, JS10647–JS45551.
  - Wrote `scripts/download_ecg_arrhythmia.py` (part 1 only by default; part 2 refused without `--unseal-part2`; every file verified against a pinned checksum list) and `specs/ecg_arrhythmia_README.md`.
  - Added WFDB file types and folders to `scripts/check_evidence_boundary.py` and `.gitignore`, replaced `mne-base` with `wfdb` in `environment.yml` and `checks/check_environment.py`, and filled in the README "Source data" section.
- **Disposition:** Accepted. 
- **Verification:** Ran `--check`; confirmed the manifest builder's counts (10,247 + 34,905 = 45,152) and that all `.mat` files are identical across the two releases; `python scripts/check_evidence_boundary.py` passes.

### Entry 3 — Data Reality Audit (part 1, Chapman-Shaoxing)

- **AI system / model and settings (when known):** Claude Code (Claude Opus 5.5, model id `claude-opus-5-5`), VS Code extension, 2026-11-04.
- **Purpose of the interaction:** Inspect the downloaded part-1 records and write the DRA.
- **Inputs or artifacts provided to the AI:**
  - The downloaded part-1 files in `~/bme4191_ecg/` (10,247 `.hea` + `.mat`, `ConditionNames_SNOMED-CT.csv`, `RECORDS`, `SHA256SUMS.txt`), the `dra/DRA.md` template and `specs/ecg_arrhythmia_parts.csv`.
  - Documentation fetched by the AI: the PhysioNet ecg-arrhythmia v1.0.0 page, Zheng et al. 2020 *Sci Data* (Europe PMC full text, PMC7016169; verbatim up to Table 2) and the Challenge 2021 v1.0.3 page.
  - Part 2 (Ningbo) was not downloaded, opened or inspected.
- **Prompt(s) used** (English generalization):
  1. "The data has been downloaded. Complete the DRA and record it in the AI-use appendix."
  2. "I infer from the Zheng (Zhang) paper that one ECG corresponds to one individual patient. Record this in the DRA."
  3. "I infer that the 399 absent records are actually the SI records. Record this in the DRA."
- **Contribution:**
  - Wrote `src/dra_inspect.py` and ran it on all part-1 records; it writes `results/dra/`. The script counts only; it computes no features and fits no model.
  - Drafted all 11 sections of `dra/DRA.md` from those outputs and the documentation, tagged D/O/I/U.
  - Corrected one of its own findings before drafting: a reported checksum mismatch (JS10055, aVR) was a header writing −32768 as 32768, not a signal error.
  - Main findings:
    - Sinus irregularity (code 427393009) does not occur in part 1. The paper lists 399 such ECGs, and 399 record IDs are absent from the range.
    - Four Dx codes are missing from the condition table.
    - 13 record pairs have byte-identical signals and metadata.
    - 15 records have all-zero chest leads.
    - One header (JS01052) is malformed.
    - The documented amplitude scale (4.88 per bit) conflicts with the header gain (1000/mV).
    - The maximum age is 89, while the paper reports 98.
- **Disposition:** I added my own inference: one ECG = one patient, from the paper's equal subject and record counts. It is recorded as [I] in DRA §5, §8 and §10, with U5 and U6 kept as the residual uncertainty. I also added my inference that the 399 absent record IDs are the 399 SI records. It is recorded as [I] in DRA §6, §8 item 1 and §10, supported by every other rhythm count matching the paper, with U1 kept for direct confirmation. _Rest to fill in._
- **Verification:** Re-ran `src/dra_inspect.py` and matched the CSV hashes in DRA §11; opened JS01052.hea and one zero-lead record myself; checked the D quotes against the PhysioNet page and the paper.

### Entry 4 — VCM v1 (post-DRA revision of §1–2)

- **AI system / model:** Claude Code (Claude Opus 5.5), 2026-11-04.
- **Prompt** (English generalization): "Modify the v1 VCM. Include the inferences and omit the split validation."
- **Contribution:** Revised `vcm/VCM_v1.md` §1–2 from the DRA findings:
  - narrowed the question to five rhythms at Shaoxing (SI dropped);
  - added my two inferences (one ECG per patient; the 399 SI records were removed);
  - removed the validation-split wording;
  - filled in §12.
- **Disposition / verification:** Accepted.

### Entry 5 — VCM v2

- **AI system / model:** Claude Code (Claude Opus 5.5), 2026-11-04.
- **Prompt** (English generalization): "Still include SI in VCM v2. Say clearly that I infer the 399 records to be SI."
- **Contribution:** Created `vcm/VCM_v2.md` from v1:
  - restored SI to §1–2, with my inference stated explicitly;
  - marked SI as untestable on part 1 as released (0 SI records);
  - added a v1 → v2 note in §12.
- **Disposition / verification:** Accepted.
### Entry 6 — Moving the local work into the official repository

- **AI system / model:** Claude Code (Claude Opus 5.5), VS Code extension, 2026-11-11.
- **Purpose:** Staff released the official `p5-jinzemao78` repository on 2026-11-11. Entries 1–5 were done in a local folder (`Project5`) built from the Project 4 layout. This interaction moved that work into the official layout.
- **Inputs provided to the AI:** Both folders: the official repository (templates only) and the local `Project5` folder (all files listed in Entries 1–5). No raw recordings.
- **Prompts** (English generalization): "Compare and evaluate the differences between the git repo and the local Project 5 folder." Then: "Move all the documents into the repo, putting everything into the corresponding folders."
- **Contribution:** Copied every file into the official layout and updated paths:
  - `vcm/VCM_v0.md`, `VCM_v1.md`, `VCM_v2.md` → one `vcm/VCM.md` (the official template keeps one file name, with versions in Git history);
  - `scripts/download_ecg_arrhythmia.py`, `scripts/build_ecg_parts_manifest.py` → `src/`;
  - `scripts/check_evidence_boundary.py` → `checks/`;
  - `specs/ecg_arrhythmia_parts.csv`, `specs/ecg_arrhythmia_README.md` → `results/source_data/`;
  - updated the matching paths in the code, DRA, PRD, checkpoint report and source-data README. The official `README.md` was left unchanged at my request; the local README's Source data, Evidence boundary and Tags sections were not carried over;
  - kept the local `environment.yml`, `checks/check_environment.py` (both add `wfdb`), `.gitignore` (raw-recording patterns) and `.github/workflows/gate_tags.yml`.
  - Entries 1–5 above are unchanged and keep the paths in use at the time. The mapping above translates them.
- **Disposition:** Accepted. I chose to keep the official `README.md` unchanged and not to carry over the local README's Source data, Evidence boundary and Tags sections. The three VCM versions became one `vcm/VCM.md`, with versions held in Git history as the official template requires.
- **Verification:** No file contents changed except paths. The scripts parse, `src/download_ecg_arrhythmia.py --help` runs and finds the manifest at its new path, and `python checks/check_evidence_boundary.py` passes. My own checks (2026-11-12): `diff` shows VCM v0, v1 and v2 in commits 998a28f, 147f0b3 and 1eb4005 are identical to `Project5/vcm/VCM_v0.md`, `VCM_v1.md` and `VCM_v2.md`; `cmp` shows `results/source_data/ecg_arrhythmia_parts.csv` is byte-identical to the local `specs/` copy; `diff` of the DRA and `src/dra_inspect.py` against the local copies shows only path changes; the evidence-boundary check passes.


### Entry 7 — Assignment 5.4 repair: U1 and U9 checked against the original figshare release

- **AI system / model:** Claude Code (Claude Opus 5.5, model id `claude-opus-5-5`), VS Code extension, 2026-11-11 to 2026-11-12.
- **Purpose:** Assignment 5.4 asks for the four readiness questions. The AI judged that "all DRA issues that could change the claim's meaning are resolved" was **no** (U1: SI missing; U9: SB/SR/ST labels possibly rate thresholds), so the project is on the Repair branch. This interaction carried out the repair for U1 and U9.
- **Inputs provided to the AI:** The Assignment 5.4 text, `vcm/VCM.md`, `dra/DRA.md`, `results/dra/record_table_part1.csv`, and the part-1 `.mat` files in `~/bme4191_ecg/`. The AI found and downloaded the figshare ChapmanECG collection (id 4560497) itself: the four metadata spreadsheets and `ECGData.zip`, all MD5-checked against figshare's published values, stored outside the repository. Part 2 (Ningbo) was not touched.
- **Prompts** (English generalization):
  1. "[Assignment 5.4 text] This is the assignment due Friday. What should we do? Answer me in Chinese."
  2. "OK, let's check U1 and U9 first. Help me do that."
  3. "1. Follow your recommendations. 2. Yes, tell me how to reclaim. 3. Yes, update the DRA."
  4. "OK, change the VCM. Tell me how to verify Diagnostics.xlsx."
- **Contribution:**
  - Wrote `src/figshare_check.py` (standard library only): pairs JS id *k* with `Diagnostics.xlsx` row *k*, explains every disagreement, tabulates VentricularRate by rhythm label. Writes `results/figshare_check/summary.json`, `id_alignment.csv`, `rate_by_rhythm.csv`.
  - Wrote `src/figshare_signal_check.py`: compares every paired figshare CSV with its part-1 `.mat`, and checks the 399 SA signals. Writes `signal_match.csv`, `signal_summary.json`. No features, no model.
  - Main findings (DRA O21–O32): the 399 absent ids are exactly the 399 SA rows; part-1 `.mat` = figshare signal rounded to whole µV for all 10,247 records; SA signals complete; ages ≥ 90 capped at 89; codes 251166008 / 17366009 = AVNRT / SAAWR; SB/SR/ST agree with 60/100 bpm thresholds on VentricularRate in 7,253 / 7,283 records; the 13 identical pairs carry two different MUSE file names.
  - Updated `dra/DRA.md`: §1, §2 (figshare acquisition and MD5s), §3 (D17–D19), §4 (O21–O32), §5, §6, §7, §8 (repair notes under items 1, 2, 5, 6, 7), §9 (U1, U2, U4, U7 resolved; U6, U9 narrowed; U13 added), §10 (data statement v1; v0 kept), §11.
  - Proposed how to restate the claim: SI back in from figshare; a heart-rate-only model as comparator, because a threshold rule cannot output SI/AFIB/AFL; SB/SR/ST demoted to a consistency check. After prompt 4 ("OK, change the VCM"), wrote VCM v3: §1–2 revised (v2 wording quoted in §12), §3–8 written, §9–11 marked not applicable, §12 change note and repair note. The unit counts in §8.1 (9,907 → 9,902 → 9,888) were computed from `results/figshare_check/id_alignment.csv`. The split seed (4191), test fraction (0.2), bootstrap settings, the 5-bpm / 95% heart-rate check and the support/weaken/refute thresholds were proposed by the AI.
- **Disposition:** Accepted the repair findings, the DRA update and VCM v3. I accepted the AI-proposed §8 conditions to support, weaken or refute the claim as written. I edited §7 myself.
- **Verification (2026-11-12, by me; all passed):**
  - MD5 of `Diagnostics.xlsx` matches figshare's published value.
  - In a copy of the spreadsheet: 10,646 rows; 399 SA, 223 of them male; counts match the paper's Table 2.
  - Row *k* ↔ JS*k* spot checks: JS00001 against its `.hea`; JS00003 and JS00028 are SA and have no part-1 file; JS00081 is 90 in figshare and 89 in its header.
  - U9 counts with COUNTIFS: SB < 60 bpm 3,868; SR 60–100 bpm 1,821; ST > 100 bpm 1,564.
  - Re-ran `src/figshare_check.py`; `summary.json` matches the SHA-256 in DRA §11.

## BME4400 Final Project entries

All entries below used Claude Code (Claude Opus 5.5, model id `claude-opus-5-5`) in the VS Code extension. Prompts were partly in Chinese and are given as English generalizations. Fields marked _to fill in_ need my own words.

### Entry 8 — Repository set-up and clearing the Project 5 content

- **Date:** 2026-11-25.
- **Purpose:** Put the Project 5 files into the team repository (SimonZhu2004/BME4400-final-project) and remove what belonged to the old project.
- **Inputs provided to the AI:** The local `BME4400/` folder, which held two git repositories: the team repository and a standalone `FinalProject/` copy.
- **Prompts:**
  1. "There are two repos in the folder; which one is linked to the SimonZhu2004 repo? Remove the other one."
  2. "Commit and push the documents now."
  3. "Change the README. It is a different project, so remove everything and keep only the dataset description. The name is BME4400 Final Project."
  4. "Also change the VCM: remove the claims and keep the dataset description. Follow the template."
  5. "Add `report/` back, but remove the P5 checkpoint file from the repo."
- **Contribution:**
  - The AI moved the standalone `FinalProject/` folder to the Trash; its 9 commits of history were lost, but its files were identical to the copy in the team repository. It committed all 34 files (`468d17d`).
  - It replaced `README.md` with a dataset description (`92c1e55`, `ceaa6d5`).
  - It reduced `vcm/VCM.md` to the dataset description on the template skeleton, with the claim sections marked not applicable (`221f96f`, `86c3b2f`).
  - It removed `report/P5_checkpoint_VCM_DRA.md` (`17c18b4`).
- **Disposition:** Accepted.
- **Verification:** The AI confirmed that the push succeeded after rebasing onto a teammate's upload (`BME4400_pitch(1).pptx`, untouched). _My own checks: to fill in._

### Entry 9 — Choosing the question; VCM v1

- **Date:** 2026-11-25.
- **Purpose:** Choose a classification question about recording length and write VCM v1.
- **Inputs provided to the AI:** The dataset description in the VCM and my teammate's `lead duration sweep` idea file (commit `edea921`).
- **Prompts:**
  1. "Based on the dataset description, what is a good classification project? We want to see whether shortening the recordings (1–2 s vs 10 s) changes accuracy; what to classify is open."
  2. "Look at my teammate's lead/duration sweep idea."
  3. "My proposal: compare time windows, and fitting on raw data vs on a feature table; write VCM v1."
  4. "Windows are 2, 4, 6, 8, 10 s; use my teammate's model suggestions."
  5. "OK, write the VCM and push."
- **Contribution:**
  - The AI first proposed a four-class design (SR/SB/ST merged) with 1–10 s windows. It then reviewed the teammate's plan: the window grid, derived limb leads, AFIB at short windows, SI label validity in short crops, group-wise CV and test-set power.
  - It wrote VCM v1 (`731474c`): the question (six rhythms, windows 2–10 s, raw-signal vs feature-table models), the three-part expectation, and R3 (mean recall of SI, AFIB, AFL) as the primary metric. SB/SR/ST were not counted as evidence because their labels are rate thresholds.
  - It set one deciding model pair (gradient-boosted trees vs 1D CNN), with LR, MLP and MiniRocket as secondary models and M_HR as the floor.
  - The AI proposed seed 4400, the tuning budget and ΔG = G(2 s) − G(10 s) as the part-3 quantity.
- **Disposition:** I chose the question (time windows × raw vs feature models), the windows (2, 4, 6, 8, 10 s) and the teammate's model list. I rejected the AI's four-class merge and its 1 s window. _§7 (independent commitment) to confirm in my own words._
- **Verification:** _to fill in._

### Entry 10 — PRD v0, VCM v2, the feature list and F1

- **Date:** 2026-11-25.
- **Purpose:** Write the procedure (PRD) and bring the VCM in line with it.
- **Inputs provided to the AI:** VCM v1, the PRD template and the DRA.
- **Prompts:**
  1. "Write the plan. Initial idea: test accuracy on folds of the first site at the longest window, then see differences as windows shorten, then fit on the whole dataset and test on the second site."
  2. Correction: "That's not what I meant. Train new models on the first 2, 4, 6, 8 s of the data, test with 80% folds, and keep 20% of Shaoxing as the test set."
  3. "How is the feature table extracted, and which features?" / "Raw data can be fitted too, right? With which models?"
  4. "We train on Shaoxing and only test on Ningbo? How long does fitting on Shaoxing take?"
  5. "For accuracy, also use F1."
- **Contribution:**
  - The AI's first PRD trained only at 10 s and tested on shorter crops. After my correction it rewrote the PRD (`b07c2ca`):
    - one model per window, trained on the first T s;
    - 5-fold CV on the 80% development set;
    - the 20% Shaoxing test set predicted once (Stage B);
    - Ningbo kept sealed until the models are frozen (Stage C).
  - It wrote VCM v2 to match the PRD.
  - It specified the feature table (NeuroKit2 on leads II and V1: RR, P-wave, atrial-spectrum and QRS features) and the CNN and MiniRocket inputs and architecture.
  - It gave rough run-time estimates, which it labelled as unmeasured.
  - It added F1 as a secondary metric (`6488128`): per-class F1, F1-3, macro F1, and parts 1–3 recomputed with F1.
- **Disposition:** The design is mine (prompt 2). I accepted the feature list and F1 as secondary; R3 stayed primary. _to fill in._
- **Verification:** _to fill in._

### Entry 11 — Reproducibility: environment, stratified split, seeds

- **Date:** 2026-11-25.
- **Prompt:** "Make sure every teammate can reproduce everything from the PRD and VCM: a split stratified by label, a specified environment, random seeds."
- **Contribution (`366c087`):**
  - **Environment:** `environment.yml` pins every package (environment `bme4400-final`, adding neurokit2, pytorch and sktime). The AI dry-run-solved it for macOS, Linux and Windows and wrote a macOS lock file. `checks/check_environment.py` checks the exact versions.
  - **Split:** `src/make_split.py` writes the stratified split and 5 folds (seed 4400) and checks every count. The AI reran it and got identical hashes.
  - **Seeds:** a PRD §3 table lists every random source.
  - **README:** a "How to reproduce" section.
  - **New finding:** the split script found a 14th identical pair (SI JS02561 = JS04771). JS04771 was dropped by the existing rule, giving 9,887 units (PRD amendment 1).
- **Disposition:** Accepted.
- **Verification:** `make_split.py` rerun gives no `git status` change; `check_environment.py` all PASS. _My own checks: to fill in._

### Entry 12 — Feature extraction and QC; heart-rate check decision; tables committed

- **Date:** 2026-11-25.
- **Prompts:**
  1. "Start implementing the feature data table generation."
  2. "Record these."
  3. "Choose option 1; commit and push."
  4. "Run it and put the feature tables in the repo."
- **Contribution:**
  - The AI wrote `src/features.py` (16 features per window, computed only from the first T s), `src/feature_qc.py`, `src/qc_rpeak_detectors.py` and 18 tests. It ran the extraction on the 7,909 development units.
  - It made two changes after looking at development-set QC, recorded as PRD amendments 2–3:
    - heart rate computed from the mean RR instead of the median;
    - DWT delineation features (which "found" P waves in AFIB) replaced by a per-lead P-region beat-to-beat correlation, `p_consistency` (24 → 16 features).
  - The heart-rate check failed (94.2% < 95%; AFIB 87.8%, AFL 86.0%). The AI offered two options; I chose option 1 (proceed, keep the check recorded as failed, narrow what M_HR can show). This is recorded in amendments 4–5 (`5417e46`).
  - The development tables were committed in the repository (amendment 6, `623244a`), byte-identical to the first run. The test tables were not computed.
- **Disposition:** I chose option 1. The two feature changes were AI proposals made after seeing development data, and are recorded as amendments. _to fill in._
- **Verification:** 18 tests pass; rerun hashes are equal; `feature_qc.py` reproduces 94.2%. _My own checks: to fill in._

### Entry 13 — Stage A for the feature models; positive control removed; RF and SVM added

- **Date:** 2026-11-28.
- **Inputs provided to the AI:** The repository after my teammates' uploads: Simon's `train_shaoxing_raw_models.py` and `results_shaoxing_raw/` (`e3699ab`), and Qian's branch. Also the committed development feature tables.
- **Prompts:**
  1. "What did my teammates upload?" / "What's next? Have the feature-table models been trained?"
  2. "Write the amendment, keep the models in the repo, write `train_features.py` first and run Stage A."
  3. "Remove the positive control, don't change anything my teammates have uploaded. What models are we using?"
  4. "Try other models like random forest, SVM, linear/logistic regression?"
  5. "Commit."
- **Contribution:**
  - The AI found that Simon's raw-model run had already done Stage A to B3 for the CNN and MiniRocket. It wrote amendment 7: keep that run as the single B3 for M_raw and MiniRocket and list its deviations (a)–(e), including only one CNN seed.
  - It wrote amendment 8 (model files kept in the repository) and amendment 9 (exact MLP resampling; output paths).
  - It wrote `src/train_features.py` with tests: 5-fold CV for M_HR, M_feat, LR and MLP, plus the negative, floor and majority controls. Results go to `results/cv/` (`74961e8`, `de6af37`).
  - The positive control failed: M_HR gave macro recall 0.716 over SR/SB/ST. The AI diagnosed the cause: SR and SI have the same rate, and balanced class weights push SR units to SI. On my instruction it was removed (amendment 10), recording honestly that this happened after the failure.
  - On my request the AI added RF and SVM as exploratory models (amendment 11).
- **Disposition:** The decisions to remove the positive control and add RF and SVM were mine. Teammates' files were not modified. _to fill in._
- **Verification:** The tests pass; the negative control is at chance. _My own checks: to fill in._

### Entry 14 — Freezing the models and predicting the Shaoxing test set once (B2–B3)

- **Date:** 2026-11-28.
- **Prompts:**
  1. "Record all the other models' performance, as well as on the test set; we will include this in the report."
  2. "Merge to main and push."
- **Contribution:**
  - The AI wrote `src/freeze_feature_models.py`, which refits the selected configurations on all development units, and committed the models and manifest before any test feature was computed (`7d5c289`, `124f597`).
  - It computed the test feature tables (`78acd77`).
  - It wrote `src/predict_test.py` and its tests (`2036754`). The script checks model hashes, predicts once, refuses to rerun, runs the paired class-stratified bootstrap (2,000 resamples, seed 4400) and applies the §9 rule.
  - It ran the script for all 8 models (`067c258`). `results/shaoxing_test/model_comparison.md` holds development-CV and test results for every model.
  - It merged `origin/main` (Simon's `9e9823a`) with a merge commit and pushed.
- **Disposition:** Accepted. _to fill in._
- **Verification:** Model hashes were checked against the committed manifest before prediction. Test R3 for M_feat runs from 0.451 at 2 s to 0.758 at 10 s. _My own checks: to fill in._

### Entry 15 — Reporting Simon's feature run beside ours; run names; CNN rerun deferred

- **Date:** 2026-11-28.
- **Prompts:**
  1. "Take Simon's results together with our results; mention that they are two separate runs. The files in bme4191 are different projects on the same dataset. We can rerun the CNN."
  2. Answer to the AI's question on how to rerun the CNN: "Don't run now."
  3. "Name our models model_jinze and model_simon; what is the next step?"
- **Contribution:**
  - The AI wrote amendment 12 and `src/combine_runs.py`. Every Shaoxing test result now sits in `all_runs_comparison.{csv,md}`, labelled model_jinze, model_simon (raw signal) or model_simon (features); the separate feature run decides nothing (`8f40efb`, `c93d66f`).
  - It found that Simon's run used test tables with different hashes but the same rows and NaN counts. LR is identical between the runs, and GB is within 0.014 of M_feat.
  - It flagged the CNN's 2 s anomaly (R3 0.734 at 2 s vs 0.561 at 4 s) as the result driving part 3, and offered a rerun. I deferred it.
  - It did not read the `~/bme4191_ecg/derived/` files of other projects.
- **Disposition:** The run labels and the decision not to rerun the CNN are mine. _to fill in._
- **Verification:** `combine_runs.py` asserts that its run 1 and run 2 intervals equal `bootstrap.csv`. _My own checks: to fill in._

### Entry 16 — Ningbo external test with the Stage B models (C2–C5)

- **Date:** 2026-11-28.
- **Prompts:**
  1. "Change the plan: just run the Ningbo data on the Stage B models."
  2. "Start doing the Ningbo data."
  3. "We decided to combine AFIB and AF in the Ningbo data, which means the model is correct if it gives AFIB or AF."
- **Contribution:**
  - **Amendment 13**, committed before this project read any part-2 file: Ningbo is predicted with the Stage B models and C1 (refit on all Shaoxing units) is dropped. The part-2 files were already on disk from another project; the AI re-verified them against SHA256SUMS rather than downloading them again.
  - **Unit list (`src/ningbo_units.py`):** 31,368 Ningbo units (SR 5,846, SB 11,883, ST 4,881, SI 1,313, AFIB 0, AFL 7,445), with checks and `--split ningbo` feature tables (`cf00ac7`, `7194b32`, `3b23bb1`, `a6af55d`).
  - **Amendment 14:** with AFIB absent, Ningbo R3 is computed over SI and AFL.
  - **Amendment 15**, written from my team's decision before any prediction: AFIB and AFL are merged into one class AF/AFL at Ningbo. Unmerged R3 is kept as a secondary result (`R3_strict`).
  - **numba:** MiniRocket needed numba, which was missing from the pins. The AI installed numba 0.62.1 after a dry run and pinned it.
  - **Prediction script:** the AI wrote `src/predict_ningbo.py` and its tests. The script reuses Simon's `preprocess_crop` and `build_cnn` without changing them, predicts once and refuses to rerun (`c86ee3c`).
  - **Results (`c04e0ee`):** M_feat R3 runs from 0.520 to 0.876; ΔG = 0.410 [0.388, 0.432]; site gaps are within ±0.05. Strict AFL recall is 0.12–0.31, because most AFL units are predicted AFIB.
- **Disposition:** The plan change and the AF/AFL merge are team decisions. The AI wrote them into the PRD before the predictions. _to fill in._
- **Verification:** All 10 raw-model hashes and the feature-model manifest were re-checked before prediction. The raw-model smoke test uses Shaoxing development records only. _My own checks: to fill in._

### Entry 17 — Figures

- **Date:** 2026-11-28.
- **Prompt:** "Yes, make these plots."
- **Contribution:** The AI wrote `src/make_figures.py` and produced five figures in `results/figures/` (`66b63bc`):
  - fig1: R3 vs T for the main models (development, Shaoxing test and Ningbo panels);
  - fig1b: R3 vs T for every model in all runs;
  - fig2: per-class recall;
  - fig3: confusion matrices;
  - fig4: the raw–feature gap G(T) and ΔG.
  
  The AI inspected the rendered images itself and fixed overlapping labels and the legend.
- **Disposition:** _to fill in._
- **Verification:** The figures are drawn only from the committed result CSVs. _My own checks: to fill in._

### Entry 18 — VCM v3 (observed evidence, bounded claim, provenance)

- **Date:** 2026-11-28.
- **Prompt:** "Put every result into the VCM."
- **Contribution:** The AI wrote VCM §9–12 (`af3dcf5`) and left §1–8 unchanged:
  - **§9:** the runs, the controls, the R3 tables, parts 1–3, Ningbo, the verdicts and the §6 triggers. The verdict at both sites: part 1 weakened, part 2 supported, part 3 supported.
  - **§10:** a bounded claim. Part 3's "supported" rests only on the 2 s CNN result. The CNN is behind M_feat at every other window, and the F1 check shows that M_raw loses performance at short windows.
  - **§11:** provenance.
  - **§12:** the v2 → v3 rationale (amendments 7–15).
  
  The AI also flagged that the §6 visual inspection of short SI crops has not been done.
- **Disposition:** _to fill in (in particular, whether §10 matches my own reading of the results)._
- **Verification:** Every number in §9 was taken from the committed result files. _My own checks: to fill in._

### Entry 19 — This appendix

- **Date:** 2026-11-28.
- **Prompt:** "Update AI use."
- **Contribution:** The AI drafted Entries 8–18 from the two session transcripts (2026-11-25 and 2026-11-28) and the git log, and retitled the file for the final project.
- **Disposition / verification:** _to fill in._

### Entry 20 — Raw-signal models (Simon's run)

- **AI system / model:** ChatGPT 6.1 Sol (OpenAI), used by Simon. Not Claude Code.
- **Date:** on or before 2026-11-26 (results committed in `e3699ab`, 2026-11-26).
- **Purpose:** Write and run the training, preprocessing and test-set evaluation for the raw-signal models: the 1D CNN (M_raw, main raw-signal model) and MiniRocket (secondary).
- **Inputs provided to the AI:** _to fill in by Simon._
- **Prompts:** _to fill in by Simon._
- **Contribution (as reported by Simon):** the script `train_shaoxing_raw_models.py` and the signal preprocessing it uses; its outputs are in `results_shaoxing_raw/` (CV results, frozen models, Shaoxing test predictions and metrics). `src/predict_ningbo.py` later reused its `preprocess_crop` and `build_cnn` unchanged (Entry 16).
- **Disposition:** The run is kept as the single Shaoxing test of M_raw and MiniRocket. Its deviations from the plan are recorded in amendment 7: Stage A–B3 run before the feature models' Stage A, one CNN seed, no early-stopping split in the final fit, a different Ridge grid for MiniRocket, unpinned SciPy / PyTorch versions.
- **Verification:** All 10 raw-model files were checked against `results_shaoxing_raw/model_manifest.json` before the Ningbo prediction (Entry 16). _Simon's own checks: to fill in._
