"""Check leaderboard/tracks.json and leaderboard/entries.json before they are published.

Usage: python scripts/check_entries.py
Exit code 0 = clean, 1 = problems found. Standard library only.
"""
import json
import re
import sys

from common import (ENTRIES_FILE, MODEL_TYPES, STATUSES, TRACKS_FILE, TTK_KS, is_date, is_https_url, is_number,
                    mean, score_in_range)

ID = re.compile(r"[a-z0-9][a-z0-9-]{1,60}")
ENTRY_KEYS = {"id", "name", "team", "maintainer", "type", "url", "base_model", "results"}
RESULT_KEYS = {"score", "status", "date", "params", "extra", "notes", "source"}


def check(tracks_doc, board):
    err = []
    tracks = {}
    for t in tracks_doc.get("tracks", []):
        for key in ("id", "name", "title", "metric", "higher_is_better", "decimals", "range", "task", "data", "spec"):
            if key not in t:
                err.append(f"track {t.get('id', '?')}: missing {key}")
        if t.get("id") in tracks:
            err.append(f"track id used twice: {t['id']}")
        tracks[t.get("id")] = t
    if not tracks:
        err.append("tracks.json has no tracks")

    if not is_date(board.get("updated", "")):
        err.append("entries.json: 'updated' must be a date written YYYY-MM-DD")
    seen = set()
    for e in board.get("entries", []):
        eid = e.get("id", "?")
        where = f"entry {eid}"
        if not isinstance(eid, str) or not ID.fullmatch(eid):
            err.append(f"{where}: id must be lower-case letters, digits and dashes")
        if eid in seen:
            err.append(f"{where}: id used twice")
        seen.add(eid)
        for key in set(e) - ENTRY_KEYS:
            err.append(f"{where}: unknown field {key}")
        for key in ("name", "team"):
            if not isinstance(e.get(key), str) or not e.get(key).strip():
                err.append(f"{where}: {key} is required")
        if not isinstance(e.get("maintainer"), bool):
            err.append(f"{where}: maintainer must be true or false")
        if e.get("type") not in MODEL_TYPES:
            err.append(f"{where}: type must be one of {', '.join(MODEL_TYPES)}")
        if e.get("url") and not is_https_url(e["url"]):
            err.append(f"{where}: url must be an https:// link or empty")
        results = e.get("results")
        if not isinstance(results, dict) or not results:
            err.append(f"{where}: needs at least one result")
            continue
        for tid, r in results.items():
            w = f"{where} / {tid}"
            if tid not in tracks:
                err.append(f"{w}: unknown track")
                continue
            t = tracks[tid]
            for key in set(r) - RESULT_KEYS:
                err.append(f"{w}: unknown field {key}")
            if not score_in_range(t, r.get("score")):
                err.append(f"{w}: score must be a number between {t['range'][0]} and {t['range'][1]}")
            if r.get("status") not in STATUSES:
                err.append(f"{w}: status must be one of {', '.join(STATUSES)}")
            if r.get("status") == "maintainer" and not e.get("maintainer"):
                err.append(f"{w}: status 'maintainer' is only for maintainer entries")
            if e.get("maintainer") and r.get("status") in ("verified", "paper", "author-results"):
                err.append(f"{w}: a maintainer entry cannot be marked '{r.get('status')}' by the maintainers themselves")
            if not is_date(r.get("date", "")):
                err.append(f"{w}: date must be written YYYY-MM-DD")
            if r.get("params") is not None and not (is_number(r["params"]) and r["params"] > 0):
                err.append(f"{w}: params must be a positive number or null")
            if r.get("source") and not is_https_url(r["source"]):
                err.append(f"{w}: source must be an https:// link")
            extra = r.get("extra", {})
            if not isinstance(extra, dict):
                err.append(f"{w}: extra must be an object")
                extra = {}
            known = {c["key"] for c in t.get("extra_columns", [])}
            for k, v in extra.items():
                if k not in known:
                    err.append(f"{w}: extra.{k} is not a column of this track")
                elif v is not None and not is_number(v):
                    err.append(f"{w}: extra.{k} must be a number")
            if tid == "time_to_know" and is_number(r.get("score")):
                ks = [extra.get(k) for k in TTK_KS]
                if not all(is_number(k) for k in ks):
                    err.append(f"{w}: needs extra.K1, K5, K10 and K20")
                elif abs(mean(ks) - r["score"]) > 0.006:
                    err.append(f"{w}: score {r['score']} is not the mean of the four K accuracies ({mean(ks):.3f})")
    return err


def main():
    try:
        tracks_doc = json.loads(TRACKS_FILE.read_text(encoding="utf-8"))
        board = json.loads(ENTRIES_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"NOT OK:\n- {e}")
        return 1
    problems = check(tracks_doc, board)
    if problems:
        print("NOT OK:\n- " + "\n- ".join(problems))
        return 1
    n = sum(len(e["results"]) for e in board["entries"])
    print(f"OK: {len(board['entries'])} entries, {n} results, {len(tracks_doc['tracks'])} tracks.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
