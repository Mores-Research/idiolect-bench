"""The reference scorer, on small made-up files whose right answer is known by hand."""
import json
import math
import subprocess
import sys
import unittest

from helpers import ROOT, TempDirCase

import score


class Auroc(unittest.TestCase):
    def test_perfect_and_reversed(self):
        self.assertEqual(score.auroc([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9]), 1.0)
        self.assertEqual(score.auroc([1, 1, 0, 0], [0.1, 0.2, 0.8, 0.9]), 0.0)

    def test_known_value(self):
        # positives 0.8 and 0.4 against negatives 0.6 and 0.2: three of four pairs are in order
        self.assertAlmostEqual(score.auroc([1, 0, 1, 0], [0.8, 0.6, 0.4, 0.2]), 0.75)

    def test_ties_count_half(self):
        self.assertAlmostEqual(score.auroc([0, 1], [0.5, 0.5]), 0.5)
        self.assertAlmostEqual(score.auroc([0, 0, 1, 1], [0.5, 0.5, 0.5, 0.9]), 0.75)

    def test_needs_both_classes(self):
        with self.assertRaises(score.ScoreError):
            score.auroc([1, 1], [0.2, 0.3])


class Chess(TempDirCase):
    HEAD = ["player_id", "position_id", "move_uci"]
    GOLD = [["a", "1", "e2e4"], ["a", "2", "g1f3"], ["b", "1", "d2d4"], ["b", "2", "c2c4"]]

    def test_accuracy(self):
        gold = self.write_csv("gold.csv", self.HEAD, self.GOLD)
        pred = self.write_csv("pred.csv", self.HEAD, [["a", "1", "E2E4"], ["a", "2", "g1f3"], ["b", "1", "d2d4"], ["b", "2", "e2e4"]])
        out = score.score_chess(pred, gold)
        self.assertAlmostEqual(out["score"], 75.0)
        self.assertEqual((out["positions"], out["players"]), (4, 2))

    def test_refuses_missing_extra_and_duplicate_rows(self):
        gold = self.write_csv("gold.csv", self.HEAD, self.GOLD)
        for name, rows in (("missing", self.GOLD[:3]),
                           ("extra", self.GOLD + [["c", "1", "e2e4"]]),
                           ("duplicate", self.GOLD + [self.GOLD[0]])):
            with self.subTest(name), self.assertRaises(score.ScoreError):
                score.score_chess(self.write_csv(name + ".csv", self.HEAD, rows), gold)

    def test_refuses_wrong_columns(self):
        gold = self.write_csv("gold.csv", self.HEAD, self.GOLD)
        with self.assertRaises(score.ScoreError):
            score.score_chess(self.write_csv("bad.csv", ["player", "position", "move"], self.GOLD), gold)


class Psych101(TempDirCase):
    ROWS = [{"experiment": "taskA/exp1.csv", "participant": "1", "nll": 0.2},
            {"experiment": "taskA/exp1.csv", "participant": "2", "nll": 0.4},
            {"experiment": "taskB/exp1.csv", "participant": "1", "nll": 1.0}]

    TASKS = ("taskA", "taskB")

    def test_mean_within_then_across_experiments(self):
        out = score.score_psych101(self.write_jsonl("p.jsonl", self.ROWS), tasks=self.TASKS)
        self.assertAlmostEqual(out["score"], (0.3 + 1.0) / 2)
        self.assertEqual((out["experiments"], out["transcripts"]), (2, 3))
        self.assertFalse(out["checked_against_index"])

    def test_the_track_has_36_tasks(self):
        self.assertEqual(len(score.PSYCH101_TASKS), 36)
        self.assertEqual(len(set(score.PSYCH101_TASKS)), 36)

    def test_refuses_a_file_that_does_not_cover_exactly_the_tracks_tasks(self):
        # A task outside the track (such as one of the 10 multi-token tasks) would change the mean silently.
        with self.assertRaises(score.ScoreError) as cm:
            score.score_psych101(self.write_jsonl("p.jsonl", self.ROWS), tasks=("taskA",))
        self.assertIn("not part of this track", str(cm.exception))
        with self.assertRaises(score.ScoreError) as cm:
            score.score_psych101(self.write_jsonl("p.jsonl", self.ROWS[:2]), tasks=self.TASKS)
        self.assertIn("have no transcript", str(cm.exception))
        with self.assertRaises(score.ScoreError):          # the real track: two made-up tasks are not its 36
            score.score_psych101(self.write_jsonl("p.jsonl", self.ROWS))

    def test_index_catches_missing_transcript(self):
        index = self.write_csv("index.csv", ["experiment", "participant"],
                               [[r["experiment"], r["participant"]] for r in self.ROWS])
        self.assertTrue(score.score_psych101(self.write_jsonl("p.jsonl", self.ROWS), index, self.TASKS)["checked_against_index"])
        with self.assertRaises(score.ScoreError):
            score.score_psych101(self.write_jsonl("short.jsonl", [self.ROWS[0], self.ROWS[2]]), index, self.TASKS)

    def test_refuses_duplicates_negative_and_broken_lines(self):
        with self.assertRaises(score.ScoreError):
            score.score_psych101(self.write_jsonl("dup.jsonl", self.ROWS + [self.ROWS[0]]), tasks=self.TASKS)
        with self.assertRaises(score.ScoreError):
            score.score_psych101(self.write_jsonl("neg.jsonl", [dict(self.ROWS[0], nll=-1)] + self.ROWS[1:]), tasks=self.TASKS)
        bad = self.tmp / "bad.jsonl"
        bad.write_text("{not json}\n", encoding="utf-8")
        with self.assertRaises(score.ScoreError):
            score.score_psych101(str(bad), tasks=self.TASKS)

    def test_refuses_values_that_are_not_plain_numbers(self):
        for nll in (True, "0.2", None, [0.2], float("nan")):
            with self.subTest(repr(nll)), self.assertRaises(score.ScoreError):
                score.score_psych101(self.write_jsonl("v.jsonl", [dict(self.ROWS[0], nll=nll)] + self.ROWS[1:]), tasks=self.TASKS)
        for line in ("5", "null", '"text"', "[1, 2]"):
            with self.subTest(line), self.assertRaises(score.ScoreError):
                path = self.tmp / "scalar.jsonl"
                path.write_text(line + "\n", encoding="utf-8")
                score.score_psych101(str(path), tasks=self.TASKS)

    def test_byte_order_mark_and_other_encodings(self):
        text = "".join(json.dumps(r) + "\n" for r in self.ROWS)
        bom = self.tmp / "bom.jsonl"
        bom.write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
        self.assertAlmostEqual(score.score_psych101(str(bom), tasks=self.TASKS)["score"], 0.65)
        utf16 = self.tmp / "utf16.jsonl"
        utf16.write_bytes(text.encode("utf-16"))
        with self.assertRaises(score.ScoreError) as cm:
            score.score_psych101(str(utf16), tasks=self.TASKS)
        self.assertIn("UTF-8", str(cm.exception))


class TimeToKnow(TempDirCase):
    GOLD = [["p1", "20", "A"], ["p1", "21", "B"]]

    def preds(self, wrong_at=()):
        rows = []
        for k in ("1", "5", "10", "20"):
            rows.append(["p1", k, "20", "A", "0.5"])
            rows.append(["p1", k, "21", "A" if k in wrong_at else "B", "0.25" if k in wrong_at else "0.5"])
        return rows

    def test_accuracy_per_k_and_mean(self):
        gold = self.write_csv("gold.csv", ["participant_id", "trial_index", "choice"], self.GOLD)
        head = ["participant_id", "K", "trial_index", "predicted_choice", "p_actual"]
        out = score.score_time_to_know(self.write_csv("pred.csv", head, self.preds(wrong_at=("1", "5"))), gold)
        self.assertEqual(out["accuracy"], {"K1": 50.0, "K5": 50.0, "K10": 100.0, "K20": 100.0})
        self.assertAlmostEqual(out["score"], 75.0)
        self.assertAlmostEqual(out["nll"]["K20"], -math.log(0.5))
        self.assertAlmostEqual(out["nll"]["K1"], (-math.log(0.5) - math.log(0.25)) / 2)

    def test_refuses_a_missing_k(self):
        gold = self.write_csv("gold.csv", ["participant_id", "trial_index", "choice"], self.GOLD)
        head = ["participant_id", "K", "trial_index", "predicted_choice", "p_actual"]
        rows = [r for r in self.preds() if r[1] != "10"]
        with self.assertRaises(score.ScoreError):
            score.score_time_to_know(self.write_csv("pred.csv", head, rows), gold)

    def test_refuses_probabilities_that_are_not_plain_numbers(self):
        gold = self.write_csv("gold.csv", ["participant_id", "trial_index", "choice"], self.GOLD)
        head = ["participant_id", "K", "trial_index", "predicted_choice", "p_actual"]
        for bad in ("1_0", "nan", "1.5", "-0.1", "", "half", "٠.٥"):
            rows = self.preds()
            rows[0][4] = bad
            with self.subTest(bad), self.assertRaises(score.ScoreError):
                score.score_time_to_know(self.write_csv("pred.csv", head, rows), gold)

    def test_csv_that_is_not_utf8_gets_a_plain_error(self):
        gold = self.write_csv("gold.csv", ["participant_id", "trial_index", "choice"], self.GOLD)
        for name, data in (("utf16.csv", "participant_id,K,trial_index,predicted_choice,p_actual\n".encode("utf-16")),
                           ("latin1.csv", "participant_id,K,trial_index,predicted_choice,p_actual\np\xe9,1,20,A,0.5\n".encode("latin-1")),
                           ("nul.csv", b"participant_id,K,trial_index,predicted_choice,p_actual\np1,1,20,A\x00,0.5\n")):
            path = self.tmp / name
            path.write_bytes(data)
            with self.subTest(name), self.assertRaises(score.ScoreError):
                score.score_time_to_know(str(path), gold)


class EyeBench(TempDirCase):
    HEAD = ["regime", "fold", "reader_id", "trial_id", "score"]

    def files(self):
        gold = self.write_csv("gold.csv", ["reader_id", "label"], [["r1", "1"], ["r2", "0"], ["r3", "1"], ["r4", "0"]])
        rows = [
            # fold 0: perfect when pooled, and perfect inside each regime
            ["unseen_reader", "0", "r1", "t1", "0.9"], ["unseen_reader", "0", "r2", "t2", "0.1"],
            ["unseen_text", "0", "r3", "t3", "0.8"], ["unseen_text", "0", "r4", "t4", "0.2"],
            # fold 1: each regime is perfect on its own, but pooling them is not (0.3 < 0.4)
            ["unseen_reader", "1", "r1", "t5", "0.3"], ["unseen_reader", "1", "r2", "t6", "0.1"],
            ["unseen_text", "1", "r3", "t7", "0.9"], ["unseen_text", "1", "r4", "t8", "0.4"],
        ]
        return gold, rows

    INDEX_HEAD = ["fold", "trial_id", "reader_id", "regime"]

    def test_pooled_per_fold_then_mean_over_folds(self):
        gold, rows = self.files()
        out = score.score_eyebench(self.write_csv("pred.csv", self.HEAD, rows), gold, n_folds=2)
        self.assertEqual(out["per_fold"], {"0": 100.0, "1": 75.0})
        self.assertAlmostEqual(out["score"], 87.5)          # not 100, which a mean over regimes would give
        self.assertEqual(out["per_regime"], {"unseen_reader": 100.0, "unseen_text": 100.0})
        self.assertAlmostEqual(out["standard_error"], 12.5 / math.sqrt(2))
        self.assertFalse(out["checked_against_index"])

    def test_refuses_the_wrong_number_of_folds(self):
        gold, rows = self.files()
        with self.assertRaises(score.ScoreError) as cm:      # the track has 4 folds; this file has 2
            score.score_eyebench(self.write_csv("pred.csv", self.HEAD, rows), gold)
        self.assertIn("4 folds", str(cm.exception))
        with self.assertRaises(score.ScoreError):            # one fold alone would score 100 with no error bar
            score.score_eyebench(self.write_csv("one.csv", self.HEAD, rows[:4]), gold, n_folds=2)

    def test_index_and_bad_rows(self):
        gold, rows = self.files()
        index = self.write_csv("index.csv", self.INDEX_HEAD, [[r[1], r[3], r[2], r[0]] for r in rows])
        self.assertTrue(score.score_eyebench(self.write_csv("pred.csv", self.HEAD, rows), gold, index, 2)["checked_against_index"])
        with self.assertRaises(score.ScoreError):
            score.score_eyebench(self.write_csv("short.csv", self.HEAD, rows[:-1]), gold, index, 2)
        with self.assertRaises(score.ScoreError):   # reader without a label
            score.score_eyebench(self.write_csv("who.csv", self.HEAD, rows + [["unseen_text", "1", "r9", "t9", "0.5"]]), gold, n_folds=2)
        with self.assertRaises(score.ScoreError):   # same trial twice in a fold
            score.score_eyebench(self.write_csv("dup.csv", self.HEAD, rows + [rows[0]]), gold, n_folds=2)
        with self.assertRaises(score.ScoreError):   # a regime name the track does not have
            score.score_eyebench(self.write_csv("reg.csv", self.HEAD, [["new_regime"] + rows[0][1:]] + rows[1:]), gold, n_folds=2)

    def test_index_catches_a_trial_given_to_the_wrong_reader_or_regime(self):
        # The label comes from the reader_id column of the predictions, so a shifted column must not pass.
        gold, rows = self.files()
        index = self.write_csv("index.csv", self.INDEX_HEAD, [[r[1], r[3], r[2], r[0]] for r in rows])
        swapped = [list(r) for r in rows]
        swapped[4][2], swapped[5][2] = "r2", "r1"            # fold 1: the two unseen-reader trials swap readers
        with self.assertRaises(score.ScoreError) as cm:
            score.score_eyebench(self.write_csv("swap.csv", self.HEAD, swapped), gold, index, 2)
        self.assertIn("reader_id", str(cm.exception))
        moved = [list(r) for r in rows]
        moved[0][0] = "unseen_text"
        with self.assertRaises(score.ScoreError) as cm:
            score.score_eyebench(self.write_csv("moved.csv", self.HEAD, moved), gold, index, 2)
        self.assertIn("regime", str(cm.exception))


class CommandLine(TempDirCase):
    def run_score(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "score.py"), *args], capture_output=True, text=True)

    def test_prints_json_with_score_and_warns_without_an_index(self):
        rows = [{"experiment": f"{task}/exp1.csv", "participant": "1", "nll": 0.5} for task in score.PSYCH101_TASKS]
        pred = self.write_jsonl("p.jsonl", rows)
        done = self.run_score("--track", "psych101", "--pred", pred)
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        self.assertAlmostEqual(out["score"], 0.5)
        self.assertEqual((out["experiments"], out["checked_against_index"]), (36, False))
        self.assertIn("warning: no --index", done.stderr)
        index = self.write_csv("index.csv", ["experiment", "participant"], [[r["experiment"], r["participant"]] for r in rows])
        done = self.run_score("--track", "psych101", "--pred", pred, "--index", index)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_partial_file_is_refused(self):
        done = self.run_score("--track", "psych101", "--pred", self.write_jsonl("p.jsonl", Psych101.ROWS))
        self.assertEqual(done.returncode, 1)
        self.assertIn("error:", done.stderr)

    def test_error_exit_code(self):
        done = self.run_score("--track", "chess", "--pred", str(self.tmp / "nope.csv"), "--gold", str(self.tmp / "nope.csv"))
        self.assertEqual(done.returncode, 1)
        self.assertIn("error:", done.stderr)


if __name__ == "__main__":
    unittest.main()
