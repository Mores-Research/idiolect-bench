"""Build the static leaderboard site into _site/ (what GitHub Pages serves).

  python scripts/build_site.py [--out _site] [--commit SHA]
  python -m http.server -d _site 8000      # then open http://localhost:8000

The site is plain HTML, CSS and JavaScript from site/. The only build steps are to copy it,
write data/leaderboard.json = tracks + entries after checking them, and stamp the links to
app.js and style.css with a hash of their contents so that browsers pick up a new version at
once. Standard library only.
"""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

from check_entries import check
from common import ENTRIES_FILE, ROOT, TRACKS_FILE


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", default=str(ROOT / "_site"))
    p.add_argument("--commit", default="", help="commit the site is built from (shown in the footer)")
    a = p.parse_args(argv)

    tracks_doc = json.loads(TRACKS_FILE.read_text(encoding="utf-8"))
    board = json.loads(ENTRIES_FILE.read_text(encoding="utf-8"))
    problems = check(tracks_doc, board)
    if problems:
        print("Not building: the data has problems.\n- " + "\n- ".join(problems), file=sys.stderr)
        return 1

    out = Path(a.out).resolve()
    src = (ROOT / "site").resolve()
    if out == ROOT or out in ROOT.parents or out == src or src in out.parents:
        print(f"Not building: {out} is the repository, a folder above it, or the site sources.", file=sys.stderr)
        return 1
    if out.exists():
        # The folder is replaced, so only an empty folder or an earlier build (marked by .nojekyll) is accepted.
        if not out.is_dir() or (any(out.iterdir()) and not (out / ".nojekyll").is_file()):
            print(f"Not building: {out} exists and is not an earlier build of this site. Choose another --out.",
                  file=sys.stderr)
            return 1
        shutil.rmtree(out)
    shutil.copytree(src, out)
    (out / "data").mkdir(exist_ok=True)
    data = {"version": tracks_doc["version"], "repo": tracks_doc["repo"], "updated": board["updated"],
            "commit": a.commit[:12], "tracks": tracks_doc["tracks"], "entries": board["entries"]}
    (out / "data" / "leaderboard.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n",
                                                   encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    page = (out / "index.html").read_text(encoding="utf-8")
    for name, attr in (("style.css", "href"), ("app.js", "src")):
        link = f'{attr}="{name}"'
        if page.count(link) != 1:
            print(f"Not building: expected exactly one {link} in site/index.html.", file=sys.stderr)
            return 1
        digest = hashlib.sha256((out / name).read_bytes()).hexdigest()[:10]
        page = page.replace(link, f'{attr}="{name}?v={digest}"')
    (out / "index.html").write_text(page, encoding="utf-8")
    print(f"Built {out} ({len(board['entries'])} entries, updated {board['updated']}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
