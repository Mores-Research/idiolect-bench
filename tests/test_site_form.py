"""The Submit tab of the page and the bot must agree: an entry the page accepts is one the bot accepts.

The page's script (site/app.js) is run in Node with a small stand-in for the browser, the form is
filled in and submitted, and the same raw values are put through the bot's reader. Skipped where
Node is not installed; the CI runner has it.
"""
import json
import shutil
import subprocess
import unittest
from urllib.parse import parse_qs, urlsplit

from helpers import ROOT

import common
import parse_issue

TRACKS = common.load_tracks()

HARNESS = r"""
const fs = require('fs');
const [app, dataFile, casesFile] = process.argv.slice(2);
const DATA = JSON.parse(fs.readFileSync(dataFile, 'utf8'));
const cases = JSON.parse(fs.readFileSync(casesFile, 'utf8'));
const els = {};
const mk = id => ({ id, value: '', checked: false, textContent: '', innerHTML: '', hidden: false, href: '', dataset: {}, children: [],
  classList: { toggle() {}, add() {}, remove() {} }, on: {}, addEventListener(t, f) { this.on[t] = f; },
  setAttribute() {}, removeAttribute() {}, getAttribute() { return null; }, focus() {}, scrollIntoView() {}, clientWidth: 900 });
global.document = { getElementById: id => els[id] || (els[id] = mk(id)), querySelectorAll: () => [], title: '',
  documentElement: { className: 'js', classList: { add() {}, remove() {} } } };
global.window = global;
window.addEventListener = () => {};
window.scrollTo = () => {};
global.location = { hash: '#submit' };
global.fetch = () => Promise.resolve({ ok: true, json: () => Promise.resolve(DATA) });
(0, eval)(fs.readFileSync(app, 'utf8'));
setTimeout(() => {
  const out = cases.map(c => {
    for (const [id, v] of Object.entries(c)) { const el = document.getElementById(id); if (typeof v === 'boolean') el.checked = v; else el.value = v; }
    const E = id => document.getElementById(id);
    E('json').textContent = ''; E('ghlink').href = ''; E('ferr').textContent = ''; E('out').hidden = true;
    E('form').on.submit({ preventDefault() {} });
    return { error: E('ferr').textContent, json: E('out').hidden ? '' : E('json').textContent, link: E('out').hidden ? '' : E('ghlink').href };
  });
  process.stdout.write(JSON.stringify(out));
  process.exit(0);
}, 50);
"""

GOOD = {"f_name": "Test model v1", "f_team": "Example Lab", "f_url": "https://example.org/paper", "f_type": "person-model",
        "f_base": "Maia-3 79M", "f_params": "79M", "f_chess": "57.5", "f_psych101": "", "f_ttk": "54.3, 55.8, 57.8, 58.8",
        "f_eye": "", "f_preds": "https://example.org/chess.csv", "f_notes": "Two seeds.", "f_a1": True, "f_a2": True, "f_ext": False}
VARIANTS = [
    {}, {"f_params": "79,000,000"}, {"f_params": "1.5B"}, {"f_params": "12"}, {"f_chess": "57.5%"}, {"f_eye": "81.2"},
    {"f_psych101": "0.4466", "f_chess": "", "f_ttk": ""}, {"f_base": "", "f_notes": ""},
    # each of the following must be refused by both
    {"f_params": "1,5B"}, {"f_params": "0.4"}, {"f_params": "1.500"}, {"f_params": "big"}, {"f_params": ""}, {"f_params": "0"},
    {"f_url": "https://example.org:8443/paper"}, {"f_url": "http://example.org"}, {"f_url": "javascript:alert(1)"}, {"f_url": ""},
    {"f_chess": "about 57"}, {"f_chess": "157.5"}, {"f_chess": "0x10"}, {"f_chess": "-1"},
    {"f_ttk": "54.3, 55.8"}, {"f_ttk": "0x10, 1, 2, 3"}, {"f_ttk": "1, 2, 3, 400"},
    {"f_psych101": "11"}, {"f_eye": "101"}, {"f_chess": "", "f_ttk": ""}, {"f_name": ""}, {"f_team": ""}, {"f_preds": ""},
    {"f_a1": False}, {"f_a2": False},
]
FIELD_OF = {"system_name": "f_name", "team": "f_team", "url": "f_url", "model_type": "f_type", "base_model": "f_base",
            "params": "f_params", "chess": "f_chess", "psych101": "f_psych101", "time_to_know": "f_ttk", "eyebench": "f_eye",
            "predictions": "f_preds", "notes": "f_notes"}


def issue_body(values, ticks):
    """The issue body GitHub writes from the form: one heading per field, '_No response_' when empty."""
    parts = []
    for fid, label in parse_issue.FIELDS:
        if fid == "attest":
            lines = [f"- [{'x' if ticks[i] else ' '}] {text}" for i, (_, text) in enumerate(parse_issue.DECLARATIONS)]
            parts.append(f"### {label}\n\n" + "\n".join(lines))
        else:
            parts.append(f"### {label}\n\n{values.get(fid) or '_No response_'}")
    return "\n\n".join(parts) + "\n"


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class PageFormAndBotAgree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        cls.cases = [{**GOOD, **v} for v in VARIANTS]
        with tempfile.TemporaryDirectory() as tmp:
            data = {"version": "0.1", "repo": "https://github.com/mores-research/idiolect-bench", "updated": "2026-12-14",
                    "commit": "", "tracks": list(TRACKS.values()),
                    "entries": json.loads(common.ENTRIES_FILE.read_text(encoding="utf-8"))["entries"]}
            for name, obj in (("data.json", data), ("cases.json", cls.cases)):
                with open(f"{tmp}/{name}", "w", encoding="utf-8") as f:
                    json.dump(obj, f)
            with open(f"{tmp}/harness.js", "w", encoding="utf-8") as f:
                f.write(HARNESS)
            done = subprocess.run(["node", f"{tmp}/harness.js", str(ROOT / "site" / "app.js"), f"{tmp}/data.json", f"{tmp}/cases.json"],
                                  capture_output=True, text=True, timeout=60)
        if done.returncode != 0:
            raise AssertionError("the page script failed in Node:\n" + done.stderr[-2000:])
        cls.results = json.loads(done.stdout)

    def bot(self, case):
        values = {fid: case[el] for fid, el in FIELD_OF.items()}
        body = issue_body(values, (case["f_a1"], case["f_a2"], case["f_ext"]))
        return parse_issue.read_form(body, 1, "octocat", "2026-12-14T10:00:00Z", TRACKS)

    def test_same_verdict_on_every_case(self):
        self.assertEqual(len(self.results), len(self.cases))
        accepted = 0
        for variant, case, res in zip(VARIANTS, self.cases, self.results):
            with self.subTest(str(variant)):
                _, problems = self.bot(case)
                self.assertEqual(res["error"] == "", problems == [], f"page said {res['error']!r}; bot said {problems}")
                accepted += res["error"] == ""
        self.assertEqual(accepted, 8)

    def test_json_preview_passes_the_validator(self):
        for variant, res in zip(VARIANTS, self.results):
            if res["error"]:
                continue
            with self.subTest(str(variant)):
                sub = json.loads(res["json"])
                self.assertEqual(common.validate_submission(sub, TRACKS), [])
                self.assertTrue(common.is_date(sub["date"]))

    def test_prefilled_link_gives_the_bot_the_same_entry(self):
        for variant, res in zip(VARIANTS, self.results):
            if res["error"]:
                continue
            with self.subTest(str(variant)):
                url = urlsplit(res["link"])
                self.assertEqual((url.scheme, url.netloc, url.path), ("https", "github.com", "/mores-research/idiolect-bench/issues/new"))
                q = {k: v[0] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
                self.assertEqual(q.pop("template"), "submission.yml")
                self.assertTrue(q.pop("title").startswith("[Submission] "))
                self.assertEqual(set(q), set(FIELD_OF))
                sub, problems = parse_issue.read_form(issue_body(q, (True, True, False)), 1, "octocat", "2026-12-14T10:00:00Z", TRACKS)
                self.assertEqual(problems, [])
                shown = json.loads(res["json"])
                self.assertEqual(sub["scores"], shown["scores"])
                self.assertEqual(sub["params"], shown["params"])


if __name__ == "__main__":
    unittest.main()
