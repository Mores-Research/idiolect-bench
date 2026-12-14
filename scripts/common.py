"""Shared rules for the Idiolect leaderboard scripts (standard library only).

Everything that decides whether a number may appear on the board lives here, so the
submission validator, the issue parser, the board updater and the data checks agree.
"""
import json
import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRACKS_FILE = ROOT / "leaderboard" / "tracks.json"
ENTRIES_FILE = ROOT / "leaderboard" / "entries.json"

MODEL_TYPES = ("person-model", "population-model", "llm", "other")
# Statuses that take part in ranking, and those that are shown but never ranked.
RANKED_STATUSES = ("verified", "paper", "author-results", "maintainer-run", "maintainer")
UNRANKED_STATUSES = ("self-reported", "reference")
STATUSES = RANKED_STATUSES + UNRANKED_STATUSES
TTK_KS = ("K1", "K5", "K10", "K20")

MAX_LEN = {"system_name": 80, "team": 120, "base_model": 120, "url": 300,
           "predictions_files": 2000, "notes": 1000}

# ASCII digits only: \d would also match digits of other scripts, which the page cannot read.
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_URL = re.compile(r"https://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?:[/?#][^\s<>\"'`\\]*)?")
_PARAMS = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*([kKmMbB])?")
_THOUSANDS = re.compile(r"[0-9]{1,3}(?:,[0-9]{3})+")
PARAMS_HELP = "write the parameter count like 79M or 1.5B, or as a whole number"


def load_tracks():
    """Return {track_id: track_dict} from leaderboard/tracks.json, in file order."""
    data = json.loads(TRACKS_FILE.read_text(encoding="utf-8"))
    return {t["id"]: t for t in data["tracks"]}


def clean_text(value, limit):
    """Normalise untrusted text: one line, no control characters, bounded length."""
    text = unicodedata.normalize("NFC", str(value or ""))
    text = "".join(" " if unicodedata.category(c)[0] == "C" else c for c in text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit].rstrip()


def is_https_url(value):
    return isinstance(value, str) and 0 < len(value) <= MAX_LEN["url"] and _URL.fullmatch(value) is not None


def is_date(value):
    if not isinstance(value, str) or not _DATE.fullmatch(value):
        return False
    y, m, d = (int(x) for x in value.split("-"))
    if not (2000 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31):
        return False
    if m in (4, 6, 9, 11) and d > 30:
        return False
    if m == 2:
        leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
        return d <= (29 if leap else 28)
    return True


def parse_params(value):
    """'79M' -> 79000000, '1.5B' -> 1500000000, '452k' -> 452000, '79,000,000' -> 79000000, '' -> None.

    Raises ValueError when the text is not a parameter count. The message never repeats the
    text, so it is safe to show in a public reply. A comma is read only as a thousands
    separator ('1,5B' is refused, not read as 15B), and the result must be a whole number.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(PARAMS_HELP)
    if isinstance(value, (int, float)):
        n = float(value)
    else:
        text = str(value).strip()
        if not text or text.lower() in ("none", "n/a", "na", "-", "_no response_"):
            return None
        if _THOUSANDS.fullmatch(text):
            text = text.replace(",", "")
        m = _PARAMS.fullmatch(text)
        if not m:
            raise ValueError(PARAMS_HELP)
        n = float(m.group(1)) * {"k": 1e3, "m": 1e6, "b": 1e9}.get((m.group(2) or "").lower(), 1)
    if n != n or n < 1 or n > 1e13 or abs(n - round(n)) > 1e-6:
        raise ValueError(PARAMS_HELP)
    return int(round(n))


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and abs(value) != float("inf")


def score_in_range(track, value):
    lo, hi = track["range"]
    return is_number(value) and lo <= value <= hi


def mean(values):
    values = list(values)
    return sum(values) / len(values)


def round_score(value, decimals):
    """Round half up to the track's displayed precision, the way the page does.

    Ranks and the bot's reply use the rounded value, so two scores that print the same share
    a rank. Python's own round() and format() round half to even on the binary value, which
    would show 56.675 as 56.67 where the page shows 56.68.
    """
    q = Decimal(1).scaleb(-int(decimals))
    return float((Decimal(repr(float(value))) + Decimal("1e-9")).quantize(q, rounding=ROUND_HALF_UP))


def fmt_score(value, decimals):
    return f"{round_score(value, decimals):.{int(decimals)}f}"


def _params_ok(v):
    return is_number(v) and v >= 1 and abs(v - round(v)) < 1e-6


def validate_submission(sub, tracks=None):
    """Return a list of problems with a submission dict (empty list = valid).

    The submission format is documented in submission/template.json. The messages use fixed
    wording and never repeat text from the submission, so they are safe to show in public.
    """
    tracks = tracks or load_tracks()
    err = []
    if not isinstance(sub, dict):
        return ["submission must be a JSON object"]

    def text(field):
        v = sub.get(field)
        return v.strip() if isinstance(v, str) else v

    for field in ("system_name", "team", "paper_or_repo_url", "date", "model_type", "scores"):
        if not text(field):
            err.append(f"missing field: {field}")
    for field, limit in (("system_name", MAX_LEN["system_name"]), ("team", MAX_LEN["team"]),
                         ("paper_or_repo_url", MAX_LEN["url"]), ("model_type", 40), ("date", 10),
                         ("base_model", MAX_LEN["base_model"]), ("notes", MAX_LEN["notes"])):
        v = sub.get(field)
        if v is not None and not isinstance(v, str):
            err.append(f"{field} must be text")
        elif v and len(v) > limit:
            err.append(f"{field} is longer than {limit} characters")
    if isinstance(sub.get("model_type"), str) and sub["model_type"] and sub["model_type"] not in MODEL_TYPES:
        err.append(f"model_type must be one of: {', '.join(MODEL_TYPES)}")
    if isinstance(sub.get("date"), str) and sub["date"] and not is_date(sub["date"]):
        err.append("date must be a real date written YYYY-MM-DD")
    if isinstance(sub.get("paper_or_repo_url"), str) and sub["paper_or_repo_url"] and not is_https_url(sub["paper_or_repo_url"]):
        err.append("paper_or_repo_url must be a full https:// link")

    params = sub.get("params")
    if params is None:
        err.append("missing field: params (the parameter count at prediction time)")
    elif isinstance(params, dict):
        for k, v in params.items():
            if k not in tracks:
                err.append("params names a track that does not exist")
            elif v is not None and not _params_ok(v):
                err.append(f"params.{k} must be a whole number of at least 1, or null")
    elif not _params_ok(params):
        err.append("params must be a whole number of at least 1, or an object with one number per track")

    scores = sub.get("scores")
    preds = sub.get("predictions_files")
    entered = []
    if scores is not None and not isinstance(scores, dict):
        err.append("scores must be an object with one entry per track")
        scores = {}
    for tid, value in (scores or {}).items():
        if tid not in tracks:
            err.append("scores names a track that does not exist")
            continue
        track = tracks[tid]
        if value is None:
            continue
        if tid == "time_to_know":
            if isinstance(value, dict) and all(value.get(k) is None for k in TTK_KS):
                continue
            ok = isinstance(value, dict) and all(is_number(value.get(k)) and 0 <= value[k] <= 100 for k in TTK_KS)
            if not ok:
                err.append("scores.time_to_know needs K1, K5, K10 and K20 accuracies, each between 0 and 100")
                continue
        elif not score_in_range(track, value):
            lo, hi = track["range"]
            err.append(f"scores.{tid} must be a number between {lo} and {hi}")
            continue
        entered.append(tid)
        if isinstance(params, dict) and params.get(tid) is None:
            err.append(f"params.{tid} is required for a scored track")
        if isinstance(preds, dict) and not preds.get(tid):
            err.append(f"predictions_files.{tid} is required for a scored track")
    if scores is not None and not entered and "missing field: scores" not in err:
        err.append("no track scores given")
    if not preds:
        err.append("predictions_files is required: one link or attachment per scored track")
    elif isinstance(preds, str):
        if len(preds) > MAX_LEN["predictions_files"]:
            err.append(f"predictions_files is longer than {MAX_LEN['predictions_files']} characters")
    elif not isinstance(preds, dict):
        err.append("predictions_files must be text or an object with one link per track")

    decl = sub.get("declarations")
    if not isinstance(decl, dict):
        err.append("declarations is required: an object with the two declarations set to true")
    else:
        for key, what in (("no_test_people_in_training", "test people were not used for training or tuning"),
                          ("numbers_from_predictions_files", "the numbers come from the predictions files")):
            if decl.get(key) is not True:
                err.append(f"declaration not ticked: {what}")
    return err


def entered_tracks(sub):
    """Track ids with a usable score in a (valid) submission."""
    out = []
    for tid, value in (sub.get("scores") or {}).items():
        if value is None:
            continue
        if tid == "time_to_know" and isinstance(value, dict) and all(value.get(k) is None for k in TTK_KS):
            continue
        out.append(tid)
    return out
