"""Reference scorer for the Idiolect tracks. Standard library only.

  python scripts/score.py --track chess             --pred preds.csv   --gold chess_gold.csv
  python scripts/score.py --track psych101          --pred preds.jsonl [--index psych101_index.csv]
  python scripts/score.py --track time_to_know      --pred preds.csv   --gold ttk_gold.csv
  python scripts/score.py --track eyebench_dyslexia --pred preds.csv   --gold copco_labels.csv [--index copco_test_trials.csv]

File formats are given in tracks/<track>.md. The scorer prints one JSON object; the
number that goes on the board is in its "score" field.

What is checked. Duplicate rows are always refused. chess and time_to_know are checked row
by row against the gold file, so a missing or unknown row is refused. psych101 must cover
exactly the track's 36 tasks, and eyebench_dyslexia exactly 4 folds; whether every single
transcript or trial is present can only be checked with --index, and without it the scorer
says so on standard error and prints "checked_against_index": false.

Gold and index files are NOT part of this repository (see README, "Data and licences").
You build them from the original data sources by following the track spec.
"""
import argparse
import csv
import json
import math
import re
import sys
from collections import defaultdict

from build_psych101_lists import TASKS as PSYCH101_TASKS

TTK_KS = ("1", "5", "10", "20")
EYEBENCH_FOLDS = 4
EYEBENCH_REGIMES = ("unseen_reader", "unseen_text", "unseen_reader_and_text")
_NUMBER = re.compile(r"[-+]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?")


class ScoreError(Exception):
    """A problem with the input files; the message is shown to the user."""


def read_csv(path, required):
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            missing = [c for c in required if c not in (reader.fieldnames or [])]
            if missing:
                raise ScoreError(f"{path}: missing column(s) {', '.join(missing)}; found {reader.fieldnames}")
            return [{k: (v or "").strip() for k, v in row.items() if k is not None} for row in reader]
    except OSError as e:
        raise ScoreError(f"cannot read {path}: {e}") from e
    except (UnicodeError, csv.Error) as e:
        raise ScoreError(f"{path} is not a plain UTF-8 CSV file ({e}); save it as UTF-8 and try again") from e


def to_float(value, what, lo=None, hi=None):
    """A finite number from a CSV cell (text) or a JSON value. Booleans, 'nan', '1_0' and the like are refused."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ScoreError(f"{what}: {value!r} is not a number")
    if isinstance(value, str) and not _NUMBER.fullmatch(value.strip()):
        raise ScoreError(f"{what}: {value!r} is not a number")
    v = float(value)
    if math.isnan(v) or math.isinf(v) or (lo is not None and v < lo) or (hi is not None and v > hi):
        raise ScoreError(f"{what}: {value!r} is outside the allowed range")
    return v


def index_rows(rows, key_cols, path):
    out = {}
    for r in rows:
        k = tuple(r[c] for c in key_cols)
        if k in out:
            raise ScoreError(f"{path}: duplicate row for {dict(zip(key_cols, k))}")
        out[k] = r
    return out


def check_same_keys(pred, gold, what):
    missing = set(gold) - set(pred)
    extra = set(pred) - set(gold)
    if missing:
        raise ScoreError(f"{len(missing)} {what} have no prediction (first: {sorted(missing)[0]})")
    if extra:
        raise ScoreError(f"{len(extra)} predicted {what} are not in the test split (first: {sorted(extra)[0]})")


def score_chess(pred_path, gold_path):
    cols = ("player_id", "position_id", "move_uci")
    gold = index_rows(read_csv(gold_path, cols), cols[:2], gold_path)
    pred = index_rows(read_csv(pred_path, cols), cols[:2], pred_path)
    check_same_keys(pred, gold, "positions")
    if not gold:
        raise ScoreError("the gold file has no rows")
    hit = sum(pred[k]["move_uci"].lower() == g["move_uci"].lower() for k, g in gold.items())
    per_player = defaultdict(lambda: [0, 0])
    for k, g in gold.items():
        per_player[k[0]][0] += pred[k]["move_uci"].lower() == g["move_uci"].lower()
        per_player[k[0]][1] += 1
    return {"score": 100 * hit / len(gold), "metric": "top-1 accuracy (%), micro-averaged over positions",
            "positions": len(gold), "players": len(per_player),
            "macro_over_players": 100 * sum(h / n for h, n in per_player.values()) / len(per_player)}


def score_psych101(pred_path, index_path=None, tasks=PSYCH101_TASKS):
    """Mean NLL per held-out transcript, averaged within each task, then across the track's tasks.

    The file must cover exactly `tasks` (the 36 tasks of the track): a task that is not in the
    track, or a task of the track with no transcript, is refused.
    """
    by = defaultdict(dict)
    try:
        with open(pred_path, encoding="utf-8-sig") as f:
            for n, line in enumerate(f, 1):
                if not line.strip():
                    continue
                try:
                    d = json.loads(line)
                except json.JSONDecodeError as e:
                    raise ScoreError(f"{pred_path} line {n}: not JSON ({e})") from None
                if not isinstance(d, dict):
                    raise ScoreError(f"{pred_path} line {n}: each line must be a JSON object")
                for field in ("experiment", "participant", "nll"):
                    if field not in d:
                        raise ScoreError(f"{pred_path} line {n}: missing field {field!r}")
                if isinstance(d["nll"], str):
                    raise ScoreError(f"{pred_path} line {n}: nll must be a number, not text")
                exp, part = str(d["experiment"]), str(d["participant"])
                task = exp.split("/")[0]
                if (exp, part) in by[task]:
                    raise ScoreError(f"{pred_path} line {n}: duplicate transcript {exp} / participant {part}")
                by[task][(exp, part)] = to_float(d["nll"], f"{pred_path} line {n} nll", lo=0)
    except OSError as e:
        raise ScoreError(f"cannot read {pred_path}: {e}") from e
    except UnicodeError as e:
        raise ScoreError(f"{pred_path} is not a UTF-8 text file ({e}); save it as UTF-8 and try again") from e
    if not by:
        raise ScoreError("the predictions file has no rows")
    unknown = sorted(set(by) - set(tasks))
    if unknown:
        raise ScoreError(f"{len(unknown)} task(s) in the file are not part of this track (first: {unknown[0]}). "
                         f"The track scores {len(tasks)} tasks, listed in tracks/psych101.md; leave the others out.")
    absent = sorted(set(tasks) - set(by))
    if absent:
        raise ScoreError(f"{len(absent)} of the track's {len(tasks)} tasks have no transcript in the file "
                         f"(first: {absent[0]})")
    if index_path:
        idx = index_rows(read_csv(index_path, ("experiment", "participant")), ("experiment", "participant"), index_path)
        got = {k: None for v in by.values() for k in v}
        check_same_keys(got, idx, "transcripts")
    per = {t: sum(v.values()) / len(v) for t, v in sorted(by.items())}
    return {"score": sum(per.values()) / len(per),
            "metric": "mean NLL per transcript, averaged within each experiment, then across experiments",
            "experiments": len(per), "transcripts": sum(len(v) for v in by.values()),
            "checked_against_index": bool(index_path), "per_experiment": per}


def score_time_to_know(pred_path, gold_path):
    gold = index_rows(read_csv(gold_path, ("participant_id", "trial_index", "choice")),
                      ("participant_id", "trial_index"), gold_path)
    rows = read_csv(pred_path, ("participant_id", "K", "trial_index", "predicted_choice", "p_actual"))
    pred = index_rows(rows, ("participant_id", "K", "trial_index"), pred_path)
    if not gold:
        raise ScoreError("the gold file has no rows")
    bad_k = sorted({k[1] for k in pred} - set(TTK_KS))
    if bad_k:
        raise ScoreError(f"K must be one of {', '.join(TTK_KS)}; found {bad_k[0]!r}")
    out, nll = {}, {}
    for K in TTK_KS:
        at_k = {(p, t): r for (p, k, t), r in pred.items() if k == K}
        check_same_keys(at_k, gold, f"test trials at K={K}")
        out[f"K{K}"] = 100 * sum(at_k[k]["predicted_choice"] == g["choice"] for k, g in gold.items()) / len(gold)
        nll[f"K{K}"] = sum(-math.log(max(to_float(at_k[k]["p_actual"], "p_actual", 0, 1), 1e-9)) for k in gold) / len(gold)
    return {"score": sum(out.values()) / len(out), "metric": "accuracy (%), mean over K = 1, 5, 10, 20",
            "accuracy": out, "nll": nll, "mean_nll": sum(nll.values()) / len(nll),
            "test_trials": len(gold), "participants": len({k[0] for k in gold})}


def auroc(labels, scores):
    """Area under the ROC curve with tied scores given the average rank (Mann-Whitney U)."""
    pos = sum(1 for y in labels if y == 1)
    neg = len(labels) - pos
    if pos == 0 or neg == 0:
        raise ScoreError("AUROC needs at least one positive and one negative example")
    order = sorted(range(len(scores)), key=lambda i: scores[i])
    rank_sum, i = 0.0, 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        avg_rank = (i + j) / 2 + 1
        rank_sum += avg_rank * sum(1 for k in range(i, j + 1) if labels[order[k]] == 1)
        i = j + 1
    return (rank_sum - pos * (pos + 1) / 2) / (pos * neg)


def score_eyebench(pred_path, gold_path, index_path=None, n_folds=EYEBENCH_FOLDS):
    """EyeBench's "Average AUROC": for each fold, one AUROC over all of that fold's test trials
    (the three evaluation regimes pooled), then the mean over folds. Per-regime AUROCs are
    reported alongside. The +/- is the standard error over folds (population SD / sqrt(folds)),
    as in EyeBench's tables.

    A trial's label is looked up by the reader_id written in the predictions file. Only the
    index file (fold, trial_id, reader_id, regime) can check that this reader and regime are
    the trial's real ones, so a result without --index rests on those two columns being right.
    """
    lab = {}
    for r in read_csv(gold_path, ("reader_id", "label")):
        if r["label"] not in ("0", "1"):
            raise ScoreError(f"{gold_path}: label must be 0 or 1, found {r['label']!r}")
        if lab.setdefault(r["reader_id"], r["label"]) != r["label"]:
            raise ScoreError(f"{gold_path}: reader {r['reader_id']} has two different labels")
    cols = ("regime", "fold", "reader_id", "trial_id", "score")
    rows = read_csv(pred_path, cols)
    pred = index_rows(rows, ("fold", "trial_id"), pred_path)
    if not rows:
        raise ScoreError("the predictions file has no rows")
    if index_path:
        idx = index_rows(read_csv(index_path, ("fold", "trial_id", "reader_id", "regime")), ("fold", "trial_id"), index_path)
        check_same_keys(pred, idx, "test trials")
        for k, r in pred.items():
            for col in ("reader_id", "regime"):
                if r[col] != idx[k][col]:
                    raise ScoreError(f"{pred_path}: fold {k[0]} trial {k[1]} has {col} {r[col]!r}, "
                                     f"but the index says {idx[k][col]!r}")
    if len({r["fold"] for r in rows}) != n_folds:
        raise ScoreError(f"the track has {n_folds} folds; the predictions file has {len({r['fold'] for r in rows})}")
    folds, regimes = defaultdict(lambda: ([], [])), defaultdict(lambda: ([], []))
    for r in rows:
        if r["regime"] not in EYEBENCH_REGIMES:
            raise ScoreError(f"{pred_path}: regime must be one of {', '.join(EYEBENCH_REGIMES)}; found {r['regime']!r}")
        if r["reader_id"] not in lab:
            raise ScoreError(f"{pred_path}: reader {r['reader_id']} is not in the gold file")
        y, s = int(lab[r["reader_id"]]), to_float(r["score"], "score")
        for group in (folds[r["fold"]], regimes[(r["regime"], r["fold"])]):
            group[0].append(y)
            group[1].append(s)
    per_fold = {fold: 100 * auroc(y, s) for fold, (y, s) in sorted(folds.items())}
    by_regime = defaultdict(list)
    for (reg, _), (y, s) in sorted(regimes.items()):
        by_regime[reg].append(100 * auroc(y, s))
    values = list(per_fold.values())
    avg = sum(values) / len(values)
    sem = math.sqrt(sum((v - avg) ** 2 for v in values) / len(values)) / math.sqrt(len(values))
    return {"score": avg, "standard_error": sem,
            "metric": "AUROC (x100): one AUROC per fold over all its test trials, then the mean over folds",
            "per_fold": per_fold, "per_regime": {reg: sum(v) / len(v) for reg, v in by_regime.items()},
            "folds": len(per_fold), "trials": len(rows), "checked_against_index": bool(index_path)}


def main(argv=None):
    p = argparse.ArgumentParser(description="Reference scorer for the Idiolect tracks.")
    p.add_argument("--track", required=True, choices=["chess", "psych101", "time_to_know", "eyebench_dyslexia"])
    p.add_argument("--pred", required=True, help="your predictions file")
    p.add_argument("--gold", help="gold file you built from the original data (not needed for psych101)")
    p.add_argument("--index", help="list of the test rows, to check that nothing is missing or extra: psych101 CSV with "
                                   "experiment,participant; eyebench_dyslexia CSV with fold,trial_id,reader_id,regime")
    a = p.parse_args(argv)
    try:
        if a.index and a.track not in ("psych101", "eyebench_dyslexia"):
            raise ScoreError(f"--index is not used for the {a.track} track; its gold file already lists every test row")
        if a.track == "psych101":
            result = score_psych101(a.pred, a.index)
        else:
            if not a.gold:
                raise ScoreError(f"--gold is required for the {a.track} track")
            if a.track == "eyebench_dyslexia":
                result = score_eyebench(a.pred, a.gold, a.index)
            else:
                result = {"chess": score_chess, "time_to_know": score_time_to_know}[a.track](a.pred, a.gold)
    except ScoreError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if result.get("checked_against_index") is False:
        print("warning: no --index file was given, so the scorer could not check that every test row is present "
              "exactly once. See the track spec for how to build the index.", file=sys.stderr)
    print(json.dumps({"track": a.track, **result}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
