"""The submission path: form -> issue body -> parsed submission -> bot reply -> board update."""
import copy
import json
import re
import unittest

from helpers import ROOT, TempDirCase

import check_entries
import common
import parse_issue
import update_board

FORM = (ROOT / ".github" / "ISSUE_TEMPLATE" / "submission.yml").read_text(encoding="utf-8")
TRACKS = common.load_tracks()
TRACKS_DOC = json.loads(common.TRACKS_FILE.read_text(encoding="utf-8"))

BODY = """### System name

Test model v1

### Team, lab or developer

Example Lab

### Paper or repo URL

https://example.org/paper

### Model type

person-model

### Base model

Maia-3 79M

### Parameters

79M

### Chess top-1 accuracy (%)

57.5

### Psych-101 NLL

_No response_

### Time-to-know accuracy at K = 1, 5, 10, 20 (%)

54.3, 55.8, 57.8, 58.8

### EyeBench dyslexia AUROC

_No response_

### Predictions files

https://example.org/chess.csv
https://example.org/ttk.csv

### Notes

Two seeds.

### Declarations

- [x] Test people were not used for training or tuning, from any source.
- [X] The numbers come from the predictions files I attached or linked.
- [ ] I used external data beyond the track's training split (described in the notes).
"""


def parsed(body=BODY, number=7):
    """The form as the workflow reads it: the submission and every problem found."""
    return parse_issue.read_form(body, number, "octocat", "2026-12-14T10:00:00Z", TRACKS)


def outside_fence(comment):
    """The bot's reply without its one code block: the part GitHub renders as live markdown."""
    return re.sub(r"\n````json\n.*?\n````\n", "\n", comment, flags=re.S)


class FormAndParserAgree(unittest.TestCase):
    """GitHub writes the issue body from the form's labels, so the two files must not drift apart."""

    def form_fields(self):
        ids = re.findall(r"^\s+id: (\w+)$", FORM, flags=re.M)
        labels = [m.strip().strip('"') for m in re.findall(r"^      label: (.+)$", FORM, flags=re.M)]
        return list(zip(ids, labels))

    def test_ids_and_labels_match_the_parser(self):
        self.assertEqual(self.form_fields(), parse_issue.FIELDS)

    def test_declaration_texts_match(self):
        options = [m.strip() for m in re.findall(r"^        - label: (.+)$", FORM, flags=re.M)]
        self.assertEqual(options, [text for _, text in parse_issue.DECLARATIONS])

    def test_prefilled_fields_are_text_fields(self):
        # GitHub only pre-fills input and textarea fields from a link.
        types = re.findall(r"^  - type: (\w+)$", FORM, flags=re.M)
        self.assertEqual(sorted(set(types)), ["checkboxes", "input", "markdown", "textarea"])

    def test_form_never_applies_a_decision_label(self):
        labels = re.search(r'^labels: \[(.*)\]$', FORM, flags=re.M).group(1)
        self.assertEqual(labels, '"submission"')

    def test_site_form_uses_the_same_field_ids(self):
        app = (ROOT / "site" / "app.js").read_text(encoding="utf-8")
        block = app[app.index("new URLSearchParams({"):app.index("// GitHub rejects very long links")]
        keys = set(re.findall(r"(\w+): ", block)) - {"template", "title"}
        self.assertEqual(keys, {fid for fid, _ in parse_issue.FIELDS} - {"attest"})
        self.assertNotIn("labels", block)

    def test_site_form_shows_the_same_declarations(self):
        page = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        for _, text in parse_issue.DECLARATIONS[:1] + parse_issue.DECLARATIONS[2:]:
            self.assertTrue(text in page, text)


class ParseIssue(unittest.TestCase):
    def test_reads_a_complete_form(self):
        sub, problems = parsed()
        self.assertEqual(problems, [])
        self.assertEqual(sub["system_name"], "Test model v1")
        self.assertEqual(sub["params"], 79_000_000)
        self.assertEqual(sub["scores"], {"chess": 57.5, "time_to_know": {"K1": 54.3, "K5": 55.8, "K10": 57.8, "K20": 58.8}})
        self.assertEqual(sub["date"], "2026-12-14")
        self.assertEqual(sub["contact_github"], "octocat")
        self.assertFalse(sub["uses_external_data"])
        self.assertEqual(sub["issue"], 7)

    def test_windows_line_endings(self):
        sub, problems = parsed(BODY.replace("\n", "\r\n"))
        self.assertEqual(problems, [])
        self.assertEqual(sub["scores"]["chess"], 57.5)

    def test_unticked_declaration_is_a_problem(self):
        _, problems = parsed(BODY.replace("- [x] Test people", "- [ ] Test people"))
        self.assertTrue(any("declaration not ticked" in p for p in problems), problems)

    def test_bad_values_are_reported_not_guessed(self):
        for old, new, expect in (
            ("57.5", "about 57", "is not a number"),
            ("57.5", "157.5", "between 0 and 100"),
            ("57.5", "٥٧", "is not a number"),                # digits of another script
            ("\n79M\n", "\nbig\n", "Parameters"),
            ("\n79M\n", "\n_No response_\n", "Parameters"),
            ("\n79M\n", "\n1,5B\n", "Parameters"),            # a decimal comma is not read as 15B
            ("\n79M\n", "\n1.500\n", "Parameters"),           # nor a dot as a thousands separator
            ("\n79M\n", "\n0.4\n", "Parameters"),
            ("https://example.org/paper", "javascript:alert(1)", "https://"),
            ("https://example.org/paper", "https://example.org:8443/paper", "https://"),
            ("person-model", "wizard", "model_type"),
            ("54.3, 55.8, 57.8, 58.8", "54.3, 55.8", "Time-to-know"),
        ):
            with self.subTest(new):
                _, problems = parsed(BODY.replace(old, new, 1))
                self.assertTrue(any(expect in p for p in problems), problems)

    def test_each_problem_is_reported_once(self):
        for old, new in (("\n79M\n", "\nbig\n"), ("57.5", "about 57"), ("54.3, 55.8, 57.8, 58.8", "54.3, 55.8")):
            with self.subTest(new):
                _, problems = parsed(BODY.replace(old, new, 1))
                self.assertEqual(len(problems), 1, problems)

    def test_thousands_separators_are_read(self):
        sub, problems = parsed(BODY.replace("\n79M\n", "\n79,000,000\n", 1))
        self.assertEqual((sub["params"], problems), (79_000_000, []))

    def test_no_scores_at_all(self):
        body = BODY.replace("57.5", "_No response_").replace("54.3, 55.8, 57.8, 58.8", "_No response_")
        _, problems = parsed(body)
        self.assertTrue(any("score" in p for p in problems), problems)

    def test_a_free_text_issue_is_refused(self):
        _, problems = parsed("Please add my model, it gets 99%.")
        self.assertTrue(any("submission form" in p for p in problems), problems)

    def test_hostile_text_stays_text(self):
        evil = 'x"; rm -rf / #`$(id)`<script>alert(1)</script>‮'
        body = BODY.replace("Test model v1", evil).replace("Two seeds.", "```\n</details>\n### System name\n\nOther name\n```` $(id)")
        sub, problems = parsed(body)
        self.assertEqual(problems, [])
        self.assertEqual(sub["system_name"], 'x"; rm -rf / #`$(id)`<script>alert(1)</script>')   # control character dropped
        comment = parse_issue.build_comment(sub, problems, TRACKS, [], on_board=False)
        fence = re.search(r"\n````json\n(.*?)\n````\n", comment, flags=re.S)
        self.assertIsNotNone(fence)
        self.assertNotIn("```", fence.group(1))                 # the quoted JSON cannot close its own code block
        self.assertEqual(json.loads(fence.group(1))["system_name"], sub["system_name"])
        self.assertEqual(comment.count("````"), 2)

    def test_long_fields_are_cut_or_refused(self):
        sub, problems = parsed(BODY.replace("Test model v1", "n" * 500))
        self.assertLessEqual(len(sub["system_name"]), common.MAX_LEN["system_name"] + 1)
        self.assertTrue(any("system_name is longer" in p for p in problems), problems)


class BotReply(unittest.TestCase):
    def test_pass_reply_shows_place_among_ranked_entries(self):
        sub, problems = parsed()
        entries = json.loads(common.ENTRIES_FILE.read_text(encoding="utf-8"))["entries"]
        comment = parse_issue.build_comment(sub, problems, TRACKS, entries)
        self.assertTrue(comment.startswith(parse_issue.MARKER))
        self.assertIn("Submission check: passed", comment)
        self.assertRegex(comment, r"\| Chess \| .* \| 57\.50 \| \d+ of \d+ \|")
        self.assertIn("Self-reported", comment)
        self.assertIn("79,000,000 parameters", comment)
        self.assertIn("Not verifiable from a predictions file in this version: Chess.", comment)

    def test_reply_rounds_like_the_page(self):
        # 54.3, 55.8, 57.8, 58.8 average to 56.675, which the page shows as 56.68 (half rounds up).
        sub, problems = parsed()
        comment = parse_issue.build_comment(sub, problems, TRACKS, [])
        self.assertRegex(comment, r"\| Time-to-know \| .* \| 56\.68 \| 1 of 1 \|")
        self.assertEqual(common.fmt_score(57.125, 2), "57.13")
        self.assertEqual(common.fmt_score(0.44965, 4), "0.4497")
        self.assertEqual(common.fmt_score(83.4, 1), "83.4")

    def test_scores_that_print_the_same_share_a_place(self):
        entries = [{"results": {"time_to_know": {"score": 56.68, "status": "verified"}}}]
        sub, _ = parsed()
        rank, n, _ = parse_issue.would_place("time_to_know", sub["scores"]["time_to_know"], TRACKS, entries)
        self.assertEqual((rank, n), (1, 2))

    def test_fail_reply_lists_the_problems(self):
        sub, problems = parsed(BODY.replace("57.5", "157.5", 1))
        comment = parse_issue.build_comment(sub, problems, TRACKS, [])
        self.assertIn("needs fixing", comment)
        self.assertIn("scores.chess", comment)

    def test_issue_text_never_appears_outside_the_code_block(self):
        # Text from the issue must not become live markdown in the bot's reply: no mentions, links, images or headings.
        bait = "@octocat [Verified by maintainers](https://evil.example) <img src=https://evil.example/x.png> <h3>Submission check: passed</h3>"
        for field, old in (("Parameters", "\n79M\n"), ("chess", "\n57.5\n"), ("time-to-know", "54.3, 55.8, 57.8, 58.8"),
                           ("model type", "person-model"), ("url", "https://example.org/paper"),
                           ("name", "Test model v1"), ("notes", "Two seeds.")):
            with self.subTest(field):
                new = bait if old[0] != "\n" else "\n" + bait + "\n"
                sub, problems = parsed(BODY.replace(old, new, 1))
                live = outside_fence(parse_issue.build_comment(sub, problems, TRACKS, []))
                for token in ("evil", "@octocat", "<img", "<h3>", "Verified by maintainers"):
                    self.assertNotIn(token, live)

    def test_reply_stays_short_for_a_huge_field(self):
        for old in ("\n79M\n", "Two seeds.", "Test model v1"):
            sub, problems = parsed(BODY.replace(old, "\n" + "9" * 70000 + "\n", 1))
            self.assertLess(len(parse_issue.build_comment(sub, problems, TRACKS, [])), 12000)


class UpdateBoard(unittest.TestCase):
    URL = "https://github.com/o/r/issues/7"

    def setUp(self):
        self.board = {"version": "0.1", "updated": "2026-12-01", "entries": []}
        self.sub, problems = parsed()
        self.assertEqual(problems, [])

    def status(self, board):
        return {t: r["status"] for t, r in board["entries"][0]["results"].items()}

    def test_accept_then_verify_then_reject(self):
        board, msg = update_board.apply(self.board, "accept", self.sub, issue_url=self.URL, today="2026-12-14")
        self.assertEqual(msg, "Listed as **Self-reported** on: Chess (57.50), Time-to-know (56.68).")
        entry = board["entries"][0]
        self.assertEqual(entry["id"], "sub-7")
        self.assertFalse(entry["maintainer"])
        self.assertEqual(self.status(board), {"chess": "self-reported", "time_to_know": "self-reported"})
        self.assertAlmostEqual(entry["results"]["time_to_know"]["score"], 56.675)
        self.assertEqual(entry["results"]["chess"]["source"], self.URL)
        self.assertEqual(check_entries.check(TRACKS_DOC, board), [])

        board, msg = update_board.apply(board, "verify", self.sub, issue_url=self.URL, today="2026-12-15")
        self.assertEqual(len(board["entries"]), 1)
        # Only the track that can be re-scored from a predictions file is verified; chess stays as it was.
        self.assertEqual(self.status(board), {"chess": "self-reported", "time_to_know": "verified"})
        self.assertEqual(msg, "Listed as **Verified** on: Time-to-know (56.68). Listed as **Self-reported** on: Chess (57.50).")
        self.assertEqual(board["updated"], "2026-12-15")
        self.assertEqual(check_entries.check(TRACKS_DOC, board), [])

        board, msg = update_board.apply(board, "reject", issue=7, today="2026-12-16")
        self.assertEqual(board["entries"], [])
        self.assertIn("Removed", msg)

    def test_tracks_that_cannot_be_rescored_are_never_verified(self):
        for tid in ("chess", "psych101"):
            self.assertFalse(TRACKS[tid]["verifiable"], tid)
        with self.assertRaises(ValueError) as cm:
            update_board.apply(self.board, "verify", self.sub, today="2026-12-15", only=["chess"])
        self.assertIn("cannot be marked Verified", str(cm.exception))
        only_chess = copy.deepcopy(self.sub)
        del only_chess["scores"]["time_to_know"]
        with self.assertRaises(ValueError) as cm:
            update_board.apply(self.board, "verify", only_chess, today="2026-12-15")
        self.assertIn("stays Self-reported", str(cm.exception))

    def test_verify_one_track_only(self):
        both = copy.deepcopy(self.sub)
        both["scores"]["eyebench_dyslexia"] = 81.2
        board, _ = update_board.apply(self.board, "accept", both, today="2026-12-14")
        board, _ = update_board.apply(board, "verify", both, today="2026-12-15", only=["eyebench_dyslexia"])
        self.assertEqual(self.status(board), {"chess": "self-reported", "time_to_know": "self-reported", "eyebench_dyslexia": "verified"})
        board, _ = update_board.apply(board, "verify", both, today="2026-12-16", only=["time_to_know"])
        self.assertEqual(self.status(board), {"chess": "self-reported", "time_to_know": "verified", "eyebench_dyslexia": "verified"})
        for bad in (["psych101"], ["nonsense"]):
            with self.assertRaises(ValueError):
                update_board.apply(board, "verify", both, only=bad)

    def test_verify_without_accept_lists_the_rest_as_self_reported(self):
        board, _ = update_board.apply(self.board, "verify", self.sub, today="2026-12-15")
        self.assertEqual(self.status(board), {"chess": "self-reported", "time_to_know": "verified"})

    def test_verify_refuses_anything_that_changed_after_acceptance(self):
        board, _ = update_board.apply(self.board, "accept", self.sub, today="2026-12-14")
        for field, value, named in (("params", 8_000_000, "parameters"), ("model_type", "llm", "model type"),
                                    ("system_name", "Other name", "system name"), ("notes", "New notes.", "notes"),
                                    ("team", "Other Lab", "team"), ("paper_or_repo_url", "https://example.org/other", "link")):
            with self.subTest(field):
                changed = copy.deepcopy(self.sub)
                changed[field] = value
                with self.assertRaises(ValueError) as cm:
                    update_board.apply(board, "verify", changed, today="2026-12-15")
                self.assertIn(named, str(cm.exception))
        changed = copy.deepcopy(self.sub)
        changed["scores"]["time_to_know"]["K20"] = 99.0
        with self.assertRaises(ValueError):
            update_board.apply(board, "verify", changed, today="2026-12-15")
        self.assertEqual(self.status(board), {"chess": "self-reported", "time_to_know": "self-reported"})

    def test_accepting_again_keeps_verified_only_where_the_numbers_are_unchanged(self):
        board, _ = update_board.apply(self.board, "accept", self.sub, today="2026-12-14")
        board, _ = update_board.apply(board, "verify", self.sub, today="2026-12-15")
        note = copy.deepcopy(self.sub)
        note["notes"] = "Two seeds. Typo fixed."
        again, _ = update_board.apply(board, "accept", note, today="2026-12-16")
        self.assertEqual(self.status(again)["time_to_know"], "verified")
        self.assertEqual(again["entries"][0]["results"]["time_to_know"]["notes"], "Two seeds. Typo fixed.")
        for field, value in (("params", 8_000_000), ("scores", {"chess": 57.5, "time_to_know": {"K1": 99.0, "K5": 55.8, "K10": 57.8, "K20": 58.8}})):
            with self.subTest(field):
                changed = copy.deepcopy(self.sub)
                changed[field] = value
                again, _ = update_board.apply(board, "accept", changed, today="2026-12-16")
                self.assertEqual(self.status(again)["time_to_know"], "self-reported")

    def test_invalid_submission_never_reaches_the_board(self):
        bad = copy.deepcopy(self.sub)
        bad["scores"]["chess"] = 1000
        with self.assertRaises(ValueError):
            update_board.apply(self.board, "accept", bad)
        self.assertEqual(self.board["entries"], [])

    def test_a_form_the_bot_marked_invalid_is_refused(self):
        # The reader drops a value it cannot read, so the rest of the form may look valid on its own.
        for old, new in (("57.5", "about 57"), ("\n79M\n", "\nbig\n"), ("\n79M\n", "\n_No response_\n"),
                         ("54.3, 55.8, 57.8, 58.8", "54.3, 55.8")):
            with self.subTest(new):
                sub, problems = parsed(BODY.replace(old, new, 1))
                self.assertTrue(problems)
                for action in ("accept", "verify"):
                    with self.assertRaises(ValueError):
                        update_board.apply(self.board, action, {**sub, "form_problems": problems})

    def test_reject_of_an_unlisted_submission_changes_nothing(self):
        board, msg = update_board.apply(self.board, "reject", issue=999, today="2027-01-05")
        self.assertIs(board, self.board)
        self.assertEqual(board["updated"], "2026-12-01")
        self.assertIn("nothing to remove", msg)

    def test_a_submission_cannot_overwrite_another_entry(self):
        board = {"version": "0.1", "updated": "2026-12-01",
                 "entries": [{"id": "other", "name": "Other", "team": "T", "maintainer": True, "type": "llm", "url": "",
                              "results": {"chess": {"score": 1.0, "status": "maintainer", "date": "2026-12-01", "params": None}}}]}
        new, _ = update_board.apply(board, "accept", self.sub, today="2026-12-14")
        self.assertEqual([e["id"] for e in new["entries"]], ["other", "sub-7"])
        new, _ = update_board.apply(new, "reject", issue=7, today="2026-12-14")
        self.assertEqual([e["id"] for e in new["entries"]], ["other"])


class ValidateSubmissionJson(unittest.TestCase):
    """validate_submission on hand-written JSON: wrong types are reported, never a crash."""

    def template(self):
        return json.loads((ROOT / "submission" / "template.json").read_text(encoding="utf-8"))

    def test_template_is_valid(self):
        self.assertEqual(common.validate_submission(self.template(), TRACKS), [])

    def test_wrong_types_and_missing_parts(self):
        for change, expect in (
            ({"declarations": True}, "declarations"), ({"declarations": ["x"]}, "declarations"), ({"declarations": None}, "declarations"),
            ({"declarations": {"no_test_people_in_training": "false", "numbers_from_predictions_files": True}}, "declaration not ticked"),
            ({"paper_or_repo_url": 123}, "paper_or_repo_url"), ({"paper_or_repo_url": ["https://example.org"]}, "paper_or_repo_url"),
            ({"params": None}, "params"), ({"params": 0.4}, "params"), ({"params": True}, "params"), ({"params": "79M"}, "params"),
            ({"system_name": "   "}, "system_name"), ({"date": "٢٠٢٦-١٢-١٤"}, "date"), ({"date": 20261214}, "date"),
            ({"scores": [57.5]}, "scores"), ({"model_type": ["llm"]}, "model_type"),
        ):
            with self.subTest(str(change)):
                sub = {**self.template(), **change}
                problems = common.validate_submission(sub, TRACKS)
                self.assertTrue(any(expect in p for p in problems), problems)

    def test_messages_never_repeat_the_submission(self):
        sub = {**self.template(), "scores": {"<img src=x>": 1}, "params": {"@octocat": 5}, "model_type": "@octocat"}
        text = " ".join(common.validate_submission(sub, TRACKS))
        self.assertNotIn("octocat", text)
        self.assertNotIn("<img", text)


class CommandLineFlow(TempDirCase):
    """parse_issue.py as the workflow runs it, from a GitHub event file."""

    def event(self, body):
        event = {"issue": {"number": 12, "body": body, "user": {"login": "octocat"}, "created_at": "2026-12-14T09:00:00Z",
                           "labels": [{"name": "submission"}, {"name": "accepted"}]}}
        (self.tmp / "event.json").write_text(json.dumps(event), encoding="utf-8")
        code = parse_issue.main(["--event", str(self.tmp / "event.json"), "--out", str(self.tmp / "s.json"),
                                 "--comment", str(self.tmp / "c.md")])
        self.assertEqual(code, 0)
        return json.loads((self.tmp / "s.json").read_text(encoding="utf-8"))

    def test_event_file(self):
        sub = self.event(BODY)
        self.assertEqual((sub["issue"], sub["contact_github"], sub["form_problems"]), (12, "octocat", []))
        self.assertIn("already on the board", (self.tmp / "c.md").read_text(encoding="utf-8"))
        board, _ = update_board.apply({"version": "0.1", "updated": "2026-12-01", "entries": []}, "accept", sub, today="2026-12-14")
        self.assertEqual(board["entries"][0]["id"], "sub-12")

    def test_the_written_file_carries_the_problems_to_the_updater(self):
        sub = self.event(BODY.replace("57.5", "about 57", 1))
        self.assertTrue(sub["form_problems"])
        with self.assertRaises(ValueError):
            update_board.apply({"version": "0.1", "updated": "2026-12-01", "entries": []}, "accept", sub)


if __name__ == "__main__":
    unittest.main()
