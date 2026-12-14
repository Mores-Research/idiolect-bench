"""The published data: it must pass its own checks, and the checks must catch broken data."""
import contextlib
import copy
import io
import json
import re
import shutil
import unittest
from unittest import mock

from helpers import ROOT, TempDirCase

import build_site
import check_entries
import common

TRACKS_DOC = json.loads(common.TRACKS_FILE.read_text(encoding="utf-8"))
BOARD = json.loads(common.ENTRIES_FILE.read_text(encoding="utf-8"))


class PublishedBoard(unittest.TestCase):
    def test_passes_the_checks(self):
        self.assertEqual(check_entries.check(TRACKS_DOC, BOARD), [])

    def test_every_track_has_a_spec_file(self):
        for t in TRACKS_DOC["tracks"]:
            self.assertTrue((ROOT / t["spec"]).is_file(), t["spec"])

    def test_maintainer_entries_are_never_marked_verified_or_published(self):
        for e in BOARD["entries"]:
            for tid, r in e["results"].items():
                if e["maintainer"]:
                    self.assertIn(r["status"], ("maintainer", "self-reported"), f"{e['id']} / {tid}")
                else:
                    self.assertNotEqual(r["status"], "maintainer", f"{e['id']} / {tid}")

    def test_a_rival_leads_or_is_listed_on_every_track(self):
        # The board must show other people's systems next to the maintainers' own.
        for t in TRACKS_DOC["tracks"]:
            rows = [e for e in BOARD["entries"] if t["id"] in e["results"]]
            self.assertTrue(any(not e["maintainer"] for e in rows), t["id"])

    def test_submission_template_is_valid(self):
        template = json.loads((ROOT / "submission" / "template.json").read_text(encoding="utf-8"))
        self.assertEqual(common.validate_submission(template), [])


class ChecksCatchBrokenData(unittest.TestCase):
    def broken(self, change):
        board = copy.deepcopy(BOARD)
        change(board["entries"])
        return check_entries.check(TRACKS_DOC, board)

    def test_examples(self):
        def first_result(entries):
            return next(iter(entries[0]["results"].values()))

        cases = {
            "score out of range": lambda es: first_result(es).update(score=1e6),
            "unknown status": lambda es: first_result(es).update(status="winner"),
            "bad date": lambda es: first_result(es).update(date="14/12/2026"),
            "duplicate id": lambda es: es.append(copy.deepcopy(es[0])),
            "unknown track": lambda es: es[0]["results"].update(checkers=copy.deepcopy(first_result(es))),
            "http link": lambda es: es[0].update(url="http://example.org"),
            "script link": lambda es: es[0].update(url="javascript:alert(1)"),
            "unknown extra column": lambda es: first_result(es).update(extra={"made_up": 1}),
            "missing name": lambda es: es[0].update(name=""),
        }
        for name, change in cases.items():
            with self.subTest(name):
                self.assertNotEqual(self.broken(change), [])

    def test_maintainers_cannot_verify_themselves(self):
        def change(entries):
            own = next(e for e in entries if e["maintainer"])
            next(iter(own["results"].values()))["status"] = "verified"
        self.assertTrue(any("maintainer entry cannot" in p for p in self.broken(change)))

    def test_time_to_know_score_must_be_the_mean_of_its_k_values(self):
        def change(entries):
            row = next(e for e in entries if "time_to_know" in e["results"])
            row["results"]["time_to_know"]["score"] += 1
        self.assertTrue(any("not the mean" in p for p in self.broken(change)))


class Helpers(unittest.TestCase):
    def test_parse_params(self):
        for text, value in (("79M", 79_000_000), ("1.5B", 1_500_000_000), ("452k", 452_000), ("23,300,000", 23_300_000),
                            ("", None), ("none", None), (8e9, 8_000_000_000), ("12", 12), (" 79 m ", 79_000_000)):
            self.assertEqual(common.parse_params(text), value, text)
        # A comma is only a thousands separator, and the count must be a whole number of at least 1.
        for bad in ("lots", "-5", "1e99", "79 million", True, "1,5B", "1,5M", "1.500", "0.4", "0", "0.0004k", "2,00",
                    "١٢٣", 0.4, 0, float("nan"), float("inf"), 5e13):
            with self.subTest(bad), self.assertRaises(ValueError) as cm:
                common.parse_params(bad)
            self.assertEqual(str(cm.exception), common.PARAMS_HELP)   # the message never repeats the input

    def test_https_only(self):
        self.assertTrue(common.is_https_url("https://arxiv.org/abs/2410.20268"))
        for bad in ("http://arxiv.org", "javascript:alert(1)", "https://", "https://a b.org", 'https://x.org/"onmouseover', "",
                    "https://example.org:8443/paper", None, 123, ["https://example.org"]):
            self.assertFalse(common.is_https_url(bad), bad)

    def test_dates(self):
        self.assertTrue(common.is_date("2028-02-29"))
        for bad in ("2026-02-30", "2026-13-01", "26-12-14", "2026-12-14T00:00", None, "٢٠٢٦-١٢-١٤", 20261214):
            self.assertFalse(common.is_date(bad), bad)

    def test_scores_round_half_up_like_the_page(self):
        for value, dec, text in ((56.675, 2, "56.68"), (57.125, 2, "57.13"), (0.44965, 4, "0.4497"), (83.45, 1, "83.5"),
                                 (0.4466, 4, "0.4466"), (58.03, 2, "58.03"), (80.3, 1, "80.3"), (2.5, 0, "3")):
            self.assertEqual(common.fmt_score(value, dec), text)

    def test_clean_text(self):
        self.assertEqual(common.clean_text("  a\n\tb\u0000c‮  ", 10), "a b c")
        self.assertEqual(common.clean_text("abcdef", 3), "abc")


class BuildSite(TempDirCase):
    def test_build_writes_the_page_and_its_data(self):
        out = self.tmp / "site"
        self.assertEqual(build_site.main(["--out", str(out), "--commit", "0123456789abcdef"]), 0)
        for name in ("index.html", "style.css", "app.js", "favicon.svg", "data/leaderboard.json"):
            self.assertTrue((out / name).is_file(), name)
        data = json.loads((out / "data" / "leaderboard.json").read_text(encoding="utf-8"))
        self.assertEqual(len(data["entries"]), len(BOARD["entries"]))
        self.assertEqual(data["commit"], "0123456789ab")
        self.assertEqual([t["id"] for t in data["tracks"]], [t["id"] for t in TRACKS_DOC["tracks"]])
        page = (out / "index.html").read_text(encoding="utf-8")
        self.assertRegex(page, r'src="app\.js\?v=[0-9a-f]{10}"')
        self.assertRegex(page, r'href="style\.css\?v=[0-9a-f]{10}"')
        # A second build into the same folder replaces the first.
        self.assertEqual(build_site.main(["--out", str(out)]), 0)

    def test_build_never_deletes_a_folder_that_is_not_an_earlier_build(self):
        # Run against a throw-away copy of the repository layout, never the real one.
        fake = self.tmp / "repo"
        shutil.copytree(ROOT / "site", fake / "site")
        keep = self.tmp / "keep"
        keep.mkdir()
        (keep / "important.txt").write_text("x", encoding="utf-8")
        with mock.patch.object(build_site, "ROOT", fake), contextlib.redirect_stderr(io.StringIO()):
            for target in (fake, fake / "site", fake / "site" / "inner", self.tmp, keep, keep / "important.txt"):
                with self.subTest(str(target)):
                    self.assertEqual(build_site.main(["--out", str(target)]), 1)
            self.assertTrue((fake / "site" / "app.js").is_file())
            self.assertTrue((keep / "important.txt").is_file())
            empty = self.tmp / "empty"
            empty.mkdir()
            self.assertEqual(build_site.main(["--out", str(empty)]), 0)
            self.assertEqual(build_site.main(["--out", str(fake / "_site")]), 0)

    def test_every_track_says_whether_it_can_be_verified(self):
        for t in TRACKS_DOC["tracks"]:
            self.assertIsInstance(t.get("verifiable"), bool, t["id"])
            self.assertTrue(t.get("verify_note"), t["id"])


class NothingPrivateOrRestricted(unittest.TestCase):
    """Guards for the things this repository must never contain."""

    TEXT = (".py", ".js", ".json", ".md", ".yml", ".yaml", ".html", ".css", ".csv", ".jsonl", ".txt", ".cff", ".svg")

    def files(self):
        skip = {"_site", ".git", "__pycache__"}
        for path in ROOT.rglob("*"):
            if path.is_file() and not (set(path.relative_to(ROOT).parts) & skip):
                yield path

    def test_no_data_files_other_than_the_board(self):
        allowed = {"leaderboard/entries.json", "leaderboard/tracks.json", "submission/template.json"}
        for path in self.files():
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith("submissions/"):   # only the stored forms the workflow writes, and the note about them
                self.assertRegex(rel, r"^submissions/(README\.md|\d{4,}\.json)$", f"unexpected file: {rel}")
                continue
            if path.suffix in (".csv", ".jsonl", ".parquet", ".zip", ".gz", ".pt", ".safetensors", ".npy", ".npz", ".pkl"):
                self.fail(f"data file in the repository: {rel}")
            if path.suffix == ".json":
                self.assertIn(rel, allowed, f"unexpected JSON file: {rel}")

    def test_no_private_strings(self):
        pattern = re.compile(r"gs://|s3://|ghp_[A-Za-z0-9]{20}|github_pat_|sk-[A-Za-z0-9]{20}|hf_[A-Za-z0-9]{20}"
                             r"|BEGIN [A-Z ]*PRIVATE KEY|\b(?:\d{1,3}\.){3}\d{1,3}\b", re.I)
        me = "test_board_data.py"
        for path in self.files():
            if path.suffix not in self.TEXT or path.name == me:
                continue
            hit = pattern.search(path.read_text(encoding="utf-8", errors="replace"))
            self.assertIsNone(hit, f"{path.relative_to(ROOT)}: {hit.group(0) if hit else ''}")


if __name__ == "__main__":
    unittest.main()
