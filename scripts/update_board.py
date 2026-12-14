"""Apply a maintainer's decision on a submission to leaderboard/entries.json.

  python scripts/update_board.py accept --submission submission.json --issue-url URL
  python scripts/update_board.py verify --submission submission.json --issue-url URL [--tracks eyebench_dyslexia]
  python scripts/update_board.py reject --issue 12

accept  lists the submission as Self-reported (shown, not ranked) and stores a copy of it in
        submissions/<issue>.json. A track that was Verified before stays Verified only if its
        score and model size did not change.
verify  marks tracks as Verified (ranked). Only tracks that can be re-scored from a predictions
        file can be verified (see "verifiable" in leaderboard/tracks.json); the other tracks of
        the submission stay Self-reported. Without --tracks, every verifiable track of the
        submission is marked: use --tracks when you re-scored only some of them. If the
        submission was accepted before, nothing shown on the board may have changed since;
        otherwise accept it again first.
reject  removes the entry and its stored copy.

A submission that the form check marked as not valid is always refused.
Standard library only. Run scripts/check_entries.py afterwards.
"""
import argparse
import copy
import datetime
import json
import sys

from common import ENTRIES_FILE, ROOT, TTK_KS, entered_tracks, fmt_score, load_tracks, mean, validate_submission

SUBMISSIONS = ROOT / "submissions"


def entry_id(issue):
    return f"sub-{int(issue)}"


def results_from(sub, status, issue_url):
    params = sub.get("params")
    out = {}
    for tid in entered_tracks(sub):
        value = sub["scores"][tid]
        res = {"score": value, "status": status, "date": sub["date"],
               "params": params.get(tid) if isinstance(params, dict) else params}
        if tid == "time_to_know":
            res["score"] = round(mean(value[k] for k in TTK_KS), 4)
            res["extra"] = {k: value[k] for k in TTK_KS}
        notes = sub.get("notes") or ""
        if sub.get("uses_external_data"):
            notes = (notes + " " if notes else "") + "Uses external data."
        if notes:
            res["notes"] = notes
        if issue_url:
            res["source"] = issue_url
        out[tid] = res
    return out


def entry_from(sub, status, issue_url):
    e = {"id": entry_id(sub["issue"]), "name": sub["system_name"], "team": sub["team"], "maintainer": False,
         "type": sub["model_type"], "url": sub["paper_or_repo_url"]}
    if sub.get("base_model"):
        e["base_model"] = sub["base_model"]
    e["results"] = results_from(sub, status, issue_url)
    return e


def same_numbers(a, b):
    """Two results of one track carry the same score, per-K values and model size."""
    return all(a.get(k) == b.get(k) for k in ("score", "extra", "params"))


def changed_fields(old, new):
    """Names of everything shown on the board that differs between two entries (status and date apart)."""
    out = [label for key, label in (("name", "system name"), ("team", "team"), ("type", "model type"),
                                    ("url", "link"), ("base_model", "base model")) if old.get(key) != new.get(key)]
    if set(old["results"]) != set(new["results"]):
        out.append("the tracks entered")
    for tid in sorted(set(old["results"]) & set(new["results"])):
        a, b = old["results"][tid], new["results"][tid]
        out += [f"{tid} {label}" for key, label in (("score", "score"), ("extra", "per-K scores"), ("params", "parameters"),
                                                    ("notes", "notes")) if a.get(key) != b.get(key)]
    return out


def listed(entry, tracks, status):
    """'Chess (57.50), EyeBench (81.2)' for the entry's results with the given status."""
    return ", ".join(f"{tracks[tid]['name']} ({fmt_score(r['score'], tracks[tid]['decimals'])})"
                     for tid, r in entry["results"].items() if r["status"] == status)


def apply(board, action, sub=None, issue=None, issue_url="", today=None, only=None):
    """Return (new board, message). Raises ValueError with a message for the maintainer.

    `only` is a list of track ids to verify; None means every verifiable track of the submission.
    """
    today = today or datetime.date.today().isoformat()
    entries = board["entries"]
    if action == "reject":
        eid = entry_id(issue)
        kept = [e for e in entries if e["id"] != eid]
        if len(kept) == len(entries):
            return board, "The entry was not on the board; nothing to remove."
        return {**board, "updated": today, "entries": kept}, "Removed the entry from the board."

    tracks = load_tracks()
    problems = list(sub.get("form_problems") or []) if isinstance(sub, dict) else []
    problems += [m for m in validate_submission(sub, tracks) if m not in problems]
    if isinstance(sub, dict) and not isinstance(sub.get("issue"), int):
        problems.append("submission has no issue number")
    if problems:
        raise ValueError("the submission is not valid:\n- " + "\n- ".join(str(p) for p in problems))
    eid = entry_id(sub["issue"])
    old = next((e for e in entries if e["id"] == eid), None)
    new = entry_from(sub, "self-reported", issue_url)

    if action == "accept":
        entry = new
        if old is not None:
            for tid, r in entry["results"].items():
                before = old["results"].get(tid)
                if before and before.get("status") == "verified" and same_numbers(before, r):
                    r["status"] = "verified"
    else:
        entered = list(new["results"])
        chosen = list(only) if only else [t for t in entered if tracks[t].get("verifiable")]
        for t in chosen:
            if t not in tracks:
                raise ValueError("unknown track in --tracks; use one of: " + ", ".join(tracks))
            if t not in entered:
                raise ValueError(f"the submission has no score on {tracks[t]['name']}, so it cannot be verified there.")
            if not tracks[t].get("verifiable"):
                raise ValueError(f"{tracks[t]['name']} cannot be marked Verified from a predictions file. "
                                 f"{tracks[t].get('verify_note', '')}".strip())
        if not chosen:
            names = ", ".join(tracks[t]["name"] for t in entered)
            raise ValueError(f"none of the tracks in this submission ({names}) can be verified from a predictions "
                             "file in this version, so it stays Self-reported. See \"verifiable\" in "
                             "leaderboard/tracks.json.")
        if old is not None:
            diff = changed_fields(old, new)
            if diff:
                raise ValueError("the issue was edited after it was accepted (changed: " + "; ".join(diff) + "). "
                                 "Check the form again, apply the `accepted` label again, then verify.")
            entry = copy.deepcopy(old)
        else:
            entry = new
        for t in chosen:
            entry["results"][t]["status"] = "verified"

    if old is None:
        entries = entries + [entry]
    else:
        entries = [entry if e["id"] == eid else e for e in entries]
    parts = [f"Listed as **{label}** on: {listed(entry, tracks, status)}."
             for status, label in (("verified", "Verified"), ("self-reported", "Self-reported")) if listed(entry, tracks, status)]
    return {**board, "updated": today, "entries": entries}, " ".join(parts)


def write_board(board):
    ENTRIES_FILE.write_text(json.dumps(board, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["accept", "verify", "reject"])
    p.add_argument("--submission", help="submission JSON written by parse_issue.py")
    p.add_argument("--issue", type=int, help="issue number (reject)")
    p.add_argument("--issue-url", default="")
    p.add_argument("--tracks", default="", help="verify only these tracks (comma-separated track ids)")
    a = p.parse_args(argv)

    board = json.loads(ENTRIES_FILE.read_text(encoding="utf-8"))
    sub = None
    if a.action != "reject":
        if not a.submission:
            p.error("--submission is required for accept and verify")
        with open(a.submission, encoding="utf-8") as f:
            sub = json.load(f)
        issue = sub.get("issue") if isinstance(sub, dict) else None
    else:
        issue = a.issue
        if issue is None:
            p.error("--issue is required for reject")
    only = [t.strip() for t in a.tracks.split(",") if t.strip()] or None
    if only and a.action != "verify":
        p.error("--tracks is only for verify")
    try:
        new_board, msg = apply(board, a.action, sub, issue, a.issue_url, only=only)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if new_board is not board:
        write_board(new_board)
    stored = SUBMISSIONS / f"{int(issue):04d}.json"
    if a.action == "reject":
        stored.unlink(missing_ok=True)
    else:
        SUBMISSIONS.mkdir(exist_ok=True)
        kept = {k: v for k, v in sub.items() if k != "form_problems"}
        stored.write_text(json.dumps(kept, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
