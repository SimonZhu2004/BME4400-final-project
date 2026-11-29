"""Steps C3–C4: the Ningbo unit list and its check (PRD §5 C3, C4; amendment 13). Labels and format only.

    python src/ningbo_units.py

Rule C3, fixed in the PRD before part 2 was read:
  1. start from the 34,905 part-2 records of the parts manifest;
  2. rhythm codes = the 11 codes of src/dra_inspect.py plus 251166008 and 17366009;
  3. keep records with exactly one rhythm code, and that code one of the six targets;
  4. drop records with any all-zero lead, or a header other than 12 leads x 5,000 samples at 500 Hz;
  5. among identical signal arrays keep the lowest JS id;
  6. drop any record whose signal hash equals a Shaoxing unit's.
Writes results/ningbo/units.csv (record, label, code, folder, signal_sha256) and results/ningbo/unit_check.json
(C4: counts per class, drops per step, other Dx codes, format vs part 1). No model is loaded.
"""
from __future__ import annotations

import csv
import json
import os
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import scipy.io as sio

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ecg_io  # noqa: E402
from dra_inspect import RHYTHM  # noqa: E402

ROOT = ecg_io.DEFAULT_DATA_ROOT / "ecg-arrhythmia" / "1.0.0" / "WFDBRecords"
OUT = ecg_io.REPO / "results" / "ningbo"
RHYTHM_CODES = set(RHYTHM) | {"251166008", "17366009"}
assert len(RHYTHM_CODES) == 13
TARGET = {"426783006": ("SR", 0), "426177001": ("SB", 1), "427084000": ("ST", 2),
          "427393009": ("SI", 3), "164889003": ("AFIB", 4), "164890007": ("AFL", 5)}   # PRD §3
LEADS = ["I", "II", "III", "aVR", "aVL", "aVF", "V1", "V2", "V3", "V4", "V5", "V6"]


def read_header(task):
    record, folder = task
    text = (ROOT / folder / f"{record}.hea").read_text(errors="replace").splitlines()
    first = text[0].split() if text else []
    sig_lines = [l.split() for l in text[1:13]]
    dx = next((l.split(":", 1)[1].strip().split(",") for l in text if l.startswith("#Dx:")), [])
    dx = [d.strip() for d in dx if d.strip()]
    return {"record": record, "folder": folder, "first": first[:4],
            "leads": [s[-1] if s else "" for s in sig_lines], "gains": sorted({s[2] for s in sig_lines if len(s) > 2}),
            "fmt": sorted({s[1] for s in sig_lines if len(s) > 1}), "dx": dx}


def read_signal(task):
    record, folder = task
    sig = sio.loadmat(ROOT / folder / f"{record}.mat")["val"]
    shape_ok = sig.shape == (12, 5000)
    zero_lead = bool(shape_ok and (np.abs(sig).max(axis=1) == 0).any())
    return record, shape_ok, zero_lead, (ecg_io.signal_sha256(sig.astype(np.int16)) if shape_ok else "")


def main() -> int:
    parts = ecg_io.read_parts_manifest()
    p2 = sorted((r, v["folder"]) for r, v in parts.items() if v["part"] == "2")
    assert len(p2) == 34905, len(p2)
    workers = max(1, (os.cpu_count() or 2) - 1)
    with Pool(workers) as pool:
        heads = pool.map(read_header, p2, chunksize=200)
    steps = {"1_part2_records": len(heads)}

    # Step 3: exactly one rhythm code, one of the six.
    keep, n_rhythm = [], Counter()
    for h in heads:
        rh = [d for d in h["dx"] if d in RHYTHM_CODES]
        n_rhythm[len(rh)] += 1
        if len(rh) == 1 and rh[0] in TARGET:
            h["label"], h["code"] = TARGET[rh[0]]
            h["other_dx"] = [d for d in h["dx"] if d not in RHYTHM_CODES]
            keep.append(h)
    steps["3_one_rhythm_code_among_six"] = len(keep)

    # Step 4: header format, then signal shape and all-zero leads.
    hdr_bad = [h for h in keep if h["first"] != [h["record"], "12", "500", "5000"]]
    keep = [h for h in keep if h["first"] == [h["record"], "12", "500", "5000"]]
    with Pool(workers) as pool:
        sig = {r: (ok, z, hsh) for r, ok, z, hsh in pool.map(read_signal, [(h["record"], h["folder"]) for h in keep], chunksize=50)}
    shape_bad = [h["record"] for h in keep if not sig[h["record"]][0]]
    zero = [h["record"] for h in keep if sig[h["record"]][0] and sig[h["record"]][1]]
    keep = [h for h in keep if sig[h["record"]][0] and not sig[h["record"]][1]]
    for h in keep:
        h["signal_sha256"] = sig[h["record"]][2]
    steps["4_header_12x5000_500Hz_and_no_zero_lead"] = len(keep)

    # Step 5: identical arrays -> lowest JS id (records are sorted by id).
    seen, dups = {}, []
    for h in keep:
        if h["signal_sha256"] in seen:
            dups.append((h["record"], seen[h["signal_sha256"]]))
        else:
            seen[h["signal_sha256"]] = h["record"]
    dup_ids = {d for d, _ in dups}
    keep = [h for h in keep if h["record"] not in dup_ids]
    steps["5_after_duplicate_removal"] = len(keep)

    # Step 6: no signal shared with a Shaoxing unit.
    with (ecg_io.REPO / "results" / "splits" / "shaoxing_units.csv").open() as fh:
        shx = {r["signal_sha256"]: r["record"] for r in csv.DictReader(fh)}
    shared = [(h["record"], shx[h["signal_sha256"]]) for h in keep if h["signal_sha256"] in shx]
    keep = [h for h in keep if h["signal_sha256"] not in shx]
    steps["6_after_removing_signals_shared_with_Shaoxing"] = len(keep)

    assert all(int(h["record"][2:]) >= 10647 for h in keep)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "units.csv").open("w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["record", "label", "code", "folder", "signal_sha256"])
        for h in keep:
            w.writerow([h["record"], h["label"], h["code"], h["folder"], h["signal_sha256"]])

    counts = Counter(h["label"] for h in keep)
    other = Counter(d for h in keep for d in h["other_dx"])
    check = {
        "step": "PRD §5 C4 (labels and format only; no model output)",
        "rule": "PRD §5 C3; rhythm codes = src/dra_inspect.py RHYTHM (11) + 251166008, 17366009",
        "units": len(keep),
        "counts_per_class": {c: counts.get(c, 0) for c in ["SR", "SB", "ST", "SI", "AFIB", "AFL"]},
        "classes_below_30_units (PRD §9 small-class rule)": [c for c in ["SR", "SB", "ST", "SI", "AFIB", "AFL"] if counts.get(c, 0) < 30],
        "records_remaining_after_each_step": steps,
        "rhythm_codes_per_part2_record": {str(k): v for k, v in sorted(n_rhythm.items())},
        "dropped": {"step4_header_not_12x5000_500Hz": [h["record"] for h in hdr_bad],
                    "step4_signal_not_12x5000": shape_bad, "step4_all_zero_lead": len(zero),
                    "step5_duplicates (dropped, kept)": dups, "step6_shared_with_Shaoxing (ningbo, shaoxing)": shared},
        "other_dx_codes": {"units_with_any": sum(bool(h["other_dx"]) for h in keep), "distinct_codes": len(other),
                           "most_common": dict(other.most_common(15))},
        "format": {"lead_names_as_part1": all(h["leads"] == LEADS for h in keep),
                   "gains": sorted({g for h in keep for g in h["gains"]}),
                   "storage_formats": sorted({f for h in keep for f in h["fmt"]}),
                   "part1_reference": {"leads": LEADS, "gain": "1000/mV", "fs": 500, "samples": 5000}},
        "units_csv_sha256": ecg_io.sha256_file(OUT / "units.csv"),
    }
    (OUT / "unit_check.json").write_text(json.dumps(check, indent=2) + "\n")
    print(json.dumps({k: check[k] for k in ("units", "counts_per_class", "classes_below_30_units (PRD §9 small-class rule)",
                                            "records_remaining_after_each_step", "format")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
