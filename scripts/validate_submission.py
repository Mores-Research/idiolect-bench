"""Check an Idiolect submission JSON before you open a submission issue.

Usage: python scripts/validate_submission.py my_submission.json
Exit code 0 = valid, 1 = not valid. Standard library only.
"""
import json
import sys

from common import entered_tracks, validate_submission


def main(argv):
    if len(argv) != 2:
        print(__doc__.strip())
        return 2
    try:
        with open(argv[1], encoding="utf-8") as f:
            sub = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"NOT VALID:\n- cannot read {argv[1]}: {e}")
        return 1
    problems = validate_submission(sub)
    if problems:
        print("NOT VALID:\n- " + "\n- ".join(problems))
        return 1
    tracks = entered_tracks(sub)
    print(f"Valid submission: {sub['system_name']} ({len(tracks)} track(s): {', '.join(tracks)}).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
