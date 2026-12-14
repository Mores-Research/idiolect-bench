"""Tests for scripts/build_psych101_lists.py, which rebuilds the Psych-101 test lists from a user's own
copy of the gated test file. The transcripts here are made up."""
import contextlib
import io
import json
import os
import unittest

from helpers import TempDirCase

import build_psych101_lists as B
import score


class Psych101ListsTest(TempDirCase):
    def make_file(self, people=40, trials=45):
        rows = []
        for task in ("badham2017deficits", "frey2017risk", "notatask2020"):
            for p in range(people):
                n = trials if p % 4 else 12   # every fourth person has too few trials
                text = "Instructions.\n" + "".join(f"You see {i}. You press <<{'AB'[(i + p) % 2]}>>.\n" for i in range(n))
                rows.append({"text": text, "experiment": f"{task}/exp1.csv", "participant": p})
        return self.write_jsonl("test.jsonl", rows)

    def test_lists(self):
        by = B.read_transcripts(self.make_file())
        self.assertEqual(sorted(by), ["badham2017deficits", "frey2017risk"])          # other tasks are left out
        self.assertEqual(len(B.psych101_index(by)), 80)
        rows = B.ttk_trials(by)
        self.assertEqual(rows, B.ttk_trials(B.read_transcripts(self.make_file())))    # the same list every time
        people = {r[0] for r in rows}
        self.assertTrue(0 < len(people) <= 2 * B.PER_TASK)
        self.assertEqual(len(rows), B.N_TEST * len(people))
        self.assertTrue(all(r[1] >= B.FIRST_TEST for r in rows))                      # never inside the K = 20 context
        self.assertEqual(len({r[:2] for r in rows}), len(rows))
        self.assertTrue(all(r[2] in ("A", "B") for r in rows))

    def test_short_transcripts_are_dropped(self):
        by = B.read_transcripts(self.make_file(people=8, trials=29))
        self.assertEqual(B.ttk_trials(by), [])

    def test_spread(self):
        self.assertEqual(B.spread(20, 29, 10), list(range(20, 30)))
        s = B.spread(20, 199, 10)
        self.assertEqual((s[0], s[-1], len(set(s))), (20, 199, 10))
        self.assertEqual(s, sorted(s))

    def test_cli_output_feeds_the_scorer(self):
        out = str(self.tmp / "lists")
        with contextlib.redirect_stdout(io.StringIO()) as so, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(B.main(["--test", self.make_file(), "--out", out]), 0)
        self.assertEqual(sorted(os.listdir(out)), ["psych101_index.csv", "ttk_gold.csv", "ttk_trials.csv"])
        info = json.loads(so.getvalue())
        self.assertEqual(info["transcripts"], 80)
        gold = score.read_csv(os.path.join(out, "ttk_gold.csv"), ("participant_id", "trial_index", "choice"))
        pred = self.write_csv("pred.csv", ("participant_id", "K", "trial_index", "predicted_choice", "p_actual"),
                              [(g["participant_id"], k, g["trial_index"], g["choice"], 0.5) for g in gold for k in score.TTK_KS])
        self.assertEqual(score.score_time_to_know(pred, os.path.join(out, "ttk_gold.csv"))["score"], 100.0)
        index = B.psych101_index(B.read_transcripts(self.make_file()))
        nll = self.write_jsonl("p.jsonl", [{"experiment": e, "participant": p, "nll": 0.5} for e, p in index])
        tasks = sorted({e.split("/")[0] for e, _ in index})    # the made-up file has only some of the 36 tasks
        self.assertTrue(set(tasks) <= set(B.TASKS))
        r = score.score_psych101(nll, os.path.join(out, "psych101_index.csv"), tasks)
        self.assertTrue(r["checked_against_index"])
        self.assertEqual(r["transcripts"], 80)

    def test_missing_file_is_an_error(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(B.main(["--test", str(self.tmp / "nope.jsonl"), "--out", str(self.tmp / "o")]), 2)


if __name__ == "__main__":
    unittest.main()
