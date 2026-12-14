"""Turn a GitHub submission issue (made with .github/ISSUE_TEMPLATE/submission.yml) into a
submission JSON, check it, and write the bot's reply. Standard library only.

In GitHub Actions:
  python scripts/parse_issue.py --event "$GITHUB_EVENT_PATH" --out submission.json --comment comment.md

Locally:
  python scripts/parse_issue.py --body-file issue_body.md --number 1 --author octocat \
      --created 2026-12-14 --out submission.json --comment comment.md

Everything in the issue is untrusted text. It is only ever parsed as data: nothing from
the issue is executed. The reply shows text from the issue only inside one code block; every
line outside that block has fixed wording, so the issue cannot add mentions, links, images
or headings to the bot's reply.

The submission JSON also carries "form_problems", the full list of problems found. The board
updater refuses a submission whose list is not empty.
"""
import argparse
import json
import os
import re
import sys

from common import (ENTRIES_FILE, MAX_LEN, RANKED_STATUSES, TTK_KS, clean_text, entered_tracks, fmt_score,
                    load_tracks, mean, parse_params, round_score, validate_submission)

MARKER = "<!-- idiolect-bot:validation -->"
# Form field labels, in form order. tests/test_submission_flow.py checks these against the form.
FIELDS = [
    ("system_name", "System name"),
    ("team", "Team, lab or developer"),
    ("url", "Paper or repo URL"),
    ("model_type", "Model type"),
    ("base_model", "Base model"),
    ("params", "Parameters"),
    ("chess", "Chess top-1 accuracy (%)"),
    ("psych101", "Psych-101 NLL"),
    ("time_to_know", "Time-to-know accuracy at K = 1, 5, 10, 20 (%)"),
    ("eyebench", "EyeBench dyslexia AUROC"),
    ("predictions", "Predictions files"),
    ("notes", "Notes"),
    ("attest", "Declarations"),
]
DECLARATIONS = [
    ("no_test_people_in_training", "Test people were not used for training or tuning, from any source."),
    ("numbers_from_predictions_files", "The numbers come from the predictions files I attached or linked."),
    ("uses_external_data", "I used external data beyond the track's training split (described in the notes)."),
]
EMPTY = {"", "_no response_", "none"}
NUMBER = re.compile(r"[-+]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?")   # ASCII digits only
COMMENT_LIMIT = 60000   # GitHub refuses comments over 65,536 characters


def split_fields(body):
    """Return {field_id: raw text} by walking the form's headings in order."""
    lines = (body or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    heads = [(i, line[4:].strip()) for i, line in enumerate(lines) if line.startswith("### ")]
    out, cursor = {}, 0
    for n, (fid, label) in enumerate(FIELDS):
        start = next((i for i, text in heads if i >= cursor and text == label), None)
        if start is None:
            continue
        later = {lab for _, lab in FIELDS[n + 1:]}
        end = next((i for i, text in heads if i > start and text in later), len(lines))
        out[fid] = "\n".join(lines[start + 1:end]).strip()
        cursor = end
    return out


def blank(text):
    return (text or "").strip().lower() in EMPTY


def read_number(text, label, problems):
    if blank(text):
        return None
    t = text.strip().rstrip("%").strip()
    if not NUMBER.fullmatch(t):
        problems.append(f"{label}: the value is not a number; write it like 57.5")
        return None
    return float(t)


def parse_body(body, number=None, author="", created=""):
    """Return (submission dict, list of problems found while reading the form)."""
    raw = split_fields(body)
    problems = []
    if "system_name" not in raw and "attest" not in raw:
        problems.append("this issue was not made with the submission form; please use the Submit tab of the "
                        "leaderboard or the 'Leaderboard submission' issue template")

    sub = {
        "system_name": clean_text(raw.get("system_name") if not blank(raw.get("system_name")) else "", MAX_LEN["system_name"] + 1),
        "team": clean_text(raw.get("team") if not blank(raw.get("team")) else "", MAX_LEN["team"] + 1),
        "contact_github": clean_text(author, 60),
        "paper_or_repo_url": clean_text(raw.get("url") if not blank(raw.get("url")) else "", MAX_LEN["url"] + 1),
        "date": (created or "")[:10],
        "model_type": clean_text(raw.get("model_type") if not blank(raw.get("model_type")) else "", 40).lower(),
        "base_model": clean_text(raw.get("base_model") if not blank(raw.get("base_model")) else "", MAX_LEN["base_model"] + 1),
        "params": None,
        "scores": {},
        "predictions_files": "" if blank(raw.get("predictions")) else clean_text(raw.get("predictions"), MAX_LEN["predictions_files"]),
        "uses_external_data": False,
        "declarations": {},
        "notes": "" if blank(raw.get("notes")) else clean_text(raw.get("notes"), MAX_LEN["notes"]),
    }
    if number is not None:
        sub["issue"] = int(number)

    try:
        sub["params"] = parse_params(None if blank(raw.get("params")) else raw.get("params"))
    except ValueError as e:
        problems.append(f"Parameters: {e}")
    if sub["params"] is None and not any(p.startswith("Parameters") for p in problems):
        problems.append("Parameters: give the total parameter count, like 79M or 1.5B")

    for fid, tid, label in (("chess", "chess", "Chess top-1 accuracy"), ("psych101", "psych101", "Psych-101 NLL"),
                            ("eyebench", "eyebench_dyslexia", "EyeBench dyslexia AUROC")):
        v = read_number(raw.get(fid), label, problems)
        if v is not None:
            sub["scores"][tid] = v

    ttk = raw.get("time_to_know")
    if not blank(ttk):
        parts = [p for p in re.split(r"[,;/\s]+", ttk.strip()) if p]
        vals = [float(p.rstrip("%")) for p in parts if NUMBER.fullmatch(p.rstrip("%"))]
        if len(parts) != 4 or len(vals) != 4:
            problems.append("Time-to-know: give exactly four accuracies, for K = 1, 5, 10 and 20, separated by commas")
        else:
            sub["scores"]["time_to_know"] = dict(zip(TTK_KS, vals))

    ticks = {}
    for line in (raw.get("attest") or "").split("\n"):
        m = re.match(r"\s*[-*]\s*\[([ xX])\]\s*(.+?)\s*$", line)
        if m:
            ticks[m.group(2)] = m.group(1).lower() == "x"
    for key, text in DECLARATIONS:
        ticked = bool(ticks.get(text))
        if key == "uses_external_data":
            sub["uses_external_data"] = ticked
        else:
            sub["declarations"][key] = ticked
    return sub, problems


def read_form(body, number=None, author="", created="", tracks=None):
    """Return (submission dict, every problem found). An empty list means the form is valid."""
    sub, problems = parse_body(body, number, author, created)
    unread = any("is not a number" in x or x.startswith("Time-to-know") for x in problems)
    for msg in validate_submission(sub, tracks or load_tracks()):
        if unread and msg in ("missing field: scores", "no track scores given"):
            continue
        if msg.startswith("missing field: params") and any(x.startswith("Parameters") for x in problems):
            continue
        if msg not in problems:
            problems.append(msg)
    return sub, problems


def would_place(tid, value, tracks, entries):
    """Rank the value would get among currently ranked entries, and how many there are.

    Scores are compared at the track's displayed precision, as on the page."""
    track = tracks[tid]
    dec = track["decimals"]
    v = round_score(round(mean(value.values()), 4) if isinstance(value, dict) else value, dec)
    ranked = [round_score(r["score"], dec) for e in entries for t, r in e.get("results", {}).items()
              if t == tid and r.get("status") in RANKED_STATUSES]
    better = sum(1 for s in ranked if (s > v if track["higher_is_better"] else s < v))
    return better + 1, len(ranked) + 1, v


def fenced_json(obj):
    text = json.dumps(obj, indent=2, ensure_ascii=False)
    text = re.sub(r"`{3,}", "'''", text)
    return "````json\n" + text + "\n````"


def build_comment(sub, problems, tracks, entries, on_board=False):
    out = [MARKER]
    if problems:
        out += ["### Submission check: needs fixing", "",
                "The form could not be accepted as it is. Please edit the issue (top right, **Edit**) and this "
                "check will run again.", ""]
        out += [f"- {p}" for p in problems]
    else:
        out += ["### Submission check: passed", "",
                "The form is complete and the numbers are in range. This check does not re-score anything; it only "
                "reads the form.", "",
                "| Track | Metric | You reported | Place among ranked entries |", "| --- | --- | ---: | ---: |"]
        for tid in entered_tracks(sub):
            t = tracks[tid]
            rank, n, v = would_place(tid, sub["scores"][tid], tracks, entries)
            out.append(f"| {t['name']} | {t['metric']} | {fmt_score(v, t['decimals'])} | {rank} of {n} |")
        if isinstance(sub.get("params"), int):
            out += ["", f"Model size read from the form: {sub['params']:,} parameters."]
        cannot = [tracks[tid]["name"] for tid in entered_tracks(sub) if not tracks[tid].get("verifiable")]
        out += ["", "**What happens next**", "",
                "1. A maintainer looks at the submission. If it is plausible and complete it is listed as "
                "**Self-reported** (shown in grey, not ranked).",
                "2. Where a track can be re-scored from a predictions file, maintainers re-score yours with "
                "`scripts/score.py`. If the numbers match, the entry becomes **Verified** on that track and is ranked.",
                "3. Changes to this issue after it is listed do not change the board until a maintainer accepts "
                "them again."]
        if cannot:
            out += ["", f"Not verifiable from a predictions file in this version: {', '.join(cannot)}. An entry there "
                        "stays Self-reported; the track's page on the leaderboard says why."]
    if on_board:
        out += ["", "> This submission is already on the board. Edits made here do not change the board until a "
                    "maintainer applies the `accepted` label again."]
    shown = fenced_json(sub)
    if len(shown) > COMMENT_LIMIT - 6000:   # cannot happen with the field limits above; a last line of defence
        shown = "The form is too long to show here."
    out += ["", "<details><summary>What the bot read from the form</summary>", "", shown, "", "</details>"]
    return "\n".join(out) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--event", help="path to the GitHub event JSON ($GITHUB_EVENT_PATH)")
    p.add_argument("--body-file", help="issue body in a file (local use)")
    p.add_argument("--number", type=int)
    p.add_argument("--author", default="")
    p.add_argument("--created", default="", help="YYYY-MM-DD")
    p.add_argument("--out", required=True, help="where to write the submission JSON")
    p.add_argument("--comment", help="where to write the bot's reply (markdown)")
    a = p.parse_args(argv)

    on_board = False
    if a.event:
        with open(a.event, encoding="utf-8") as f:
            issue = json.load(f)["issue"]
        body, number = issue.get("body") or "", issue["number"]
        author, created = (issue.get("user") or {}).get("login", ""), issue.get("created_at", "")
        labels = {(lab.get("name") or "") for lab in issue.get("labels", [])}
        on_board = bool(labels & {"accepted", "verified"})
    elif a.body_file:
        with open(a.body_file, encoding="utf-8") as f:
            body = f.read()
        number, author, created = a.number, a.author, a.created
    else:
        p.error("give --event or --body-file")

    tracks = load_tracks()
    sub, problems = read_form(body, number, author, created, tracks)

    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({**sub, "form_problems": problems}, f, indent=2, ensure_ascii=False)
        f.write("\n")
    if a.comment:
        entries = json.loads(ENTRIES_FILE.read_text(encoding="utf-8"))["entries"]
        with open(a.comment, "w", encoding="utf-8") as f:
            f.write(build_comment(sub, problems, tracks, entries, on_board))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"valid={'true' if not problems else 'false'}\n")
    print("valid" if not problems else "NOT VALID:\n- " + "\n- ".join(problems))
    return 0


if __name__ == "__main__":
    sys.exit(main())
