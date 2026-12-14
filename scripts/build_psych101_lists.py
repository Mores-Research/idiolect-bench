"""Rebuild the test lists of the psych101 and time_to_know tracks from YOUR OWN copy of the gated
Psych-101 test file. Standard library only.

  python3 scripts/build_psych101_lists.py --test prompts_testing_t1.jsonl --out my_lists/

The test file is gated by its authors (CC BY-ND 4.0, no redistribution). Request access at
https://huggingface.co/datasets/marcelbinz/Psych-101-test and download it yourself. This script only
reads it on your machine. The files it writes contain participants' responses, so they fall under the
same terms: keep them local and never commit or attach them anywhere.

It writes three files:

  psych101_index.csv   experiment,participant              one row per transcript of the 36 tasks
  ttk_trials.csv       participant_id,trial_index          the time_to_know test trials
  ttk_gold.csv         participant_id,trial_index,choice   the same, with the participant's response

Expected counts with the file the maintainers used: 5,795 transcripts and 6,680 test trials. If you get
other counts, the file or your Python version differs; please open an issue instead of submitting.
"""
import argparse
import csv
import json
import os
import random
import re
import sys
from collections import defaultdict

TASKS = [
    "badham2017deficits", "bahrami2020four", "enkavi2019adaptivenback", "enkavi2019digitspan", "enkavi2019gonogo",
    "enkavi2019recentprobes", "feng2021dynamics", "flesch2018comparing", "frey2017cct", "frey2017risk",
    "gershman2018deconstructing", "gershman2020reward", "hebart2023things", "hilbig2014generalized", "kool2016when",
    "kool2017cost", "lefebvre2017behavioural", "levering2020revisiting", "ludwig2023human", "peterson2021using",
    "plonsky2018when", "ruggeri2022globalizability", "sadeghiyeh2020temporal", "schulz2020finding",
    "somerville2017charting", "speekenbrink2008learning", "steingroever2015data", "tomov2020discovery",
    "tomov2021multitask", "waltz2020differential", "wilson2014humans", "wu2023chunking", "wulff2018description",
    "wulff2018sampling", "xiong2023neural", "zorowitz2023data",
]
RESPONSE = re.compile(r"<<(.*?)>>")   # a participant's response in a Psych-101 transcript

PER_TASK = 30      # participants drawn per task
FIRST_TEST = 20    # the first 20 trials (indexes 0 to 19) are never test trials
N_TEST = 10        # test trials per participant
MAX_TRIALS = 200   # only the first 200 trials of a transcript are used
SEED = 0


def task_of(experiment):
    return next((t for t in TASKS if experiment.startswith(t)), None)


def spread(first, last, n):
    """n whole numbers spread evenly from first to last, both included (rounded down)."""
    step = (last - first) / (n - 1)
    out = [int(first + i * step) for i in range(n)]
    out[-1] = last
    return out


def read_transcripts(path):
    by = defaultdict(list)
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            d = json.loads(line)
            t = task_of(str(d["experiment"]))
            if t:
                by[t].append(d)
    return by


def psych101_index(by):
    return [(str(d["experiment"]), str(d["participant"])) for t in sorted(by) for d in by[t]]


def ttk_trials(by):
    """The time_to_know test trials: (participant_id, trial_index, choice)."""
    rng = random.Random(SEED)
    rows = []
    for t in sorted(by):
        v = by[t]
        for d in rng.sample(v, min(PER_TASK, len(v))):
            responses = RESPONSE.findall(d["text"])[:MAX_TRIALS]
            if len(responses) < FIRST_TEST + N_TEST:
                continue
            pid = f"{d['experiment']}|{d['participant']}"
            for j in spread(FIRST_TEST, len(responses) - 1, N_TEST):
                rows.append((pid, j, responses[j]))
    return rows


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--test", required=True, help="your own copy of the gated file prompts_testing_t1.jsonl")
    p.add_argument("--out", required=True, help="a local folder for the three lists (do not commit it)")
    a = p.parse_args(argv)
    try:
        by = read_transcripts(a.test)
    except (OSError, ValueError, KeyError) as e:
        print(f"error: cannot read {a.test}: {e}", file=sys.stderr)
        return 2
    os.makedirs(a.out, exist_ok=True)
    index = psych101_index(by)
    trials = ttk_trials(by)
    write_csv(os.path.join(a.out, "psych101_index.csv"), ("experiment", "participant"), index)
    write_csv(os.path.join(a.out, "ttk_trials.csv"), ("participant_id", "trial_index"), [r[:2] for r in trials])
    write_csv(os.path.join(a.out, "ttk_gold.csv"), ("participant_id", "trial_index", "choice"), trials)
    print(json.dumps({"tasks": len(by), "transcripts": len(index), "expected_transcripts": 5795,
                      "ttk_participants": len({r[0] for r in trials}), "ttk_test_trials": len(trials),
                      "expected_ttk_test_trials": 6680, "out": a.out}, indent=2))
    print("These files contain participants' responses from the gated test split. Keep them local.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
