# Idiolect

**A benchmark for predicting individual human behaviour.**

Leaderboard: <https://mores-research.github.io/idiolect-bench/>

Most behavioural models are scored on how well they predict people on average. Idiolect scores how well a
model predicts one person: given a short history of that person's own actions, what do they do next?

The name borrows the linguists' word for one person's own way of speaking. Here it stands for one person's
own way of acting. The benchmark is about behaviour, not writing style, and no track scores identifying people.

This repository holds everything behind the leaderboard: the results, the rules, the reference scorer, the
static site and the automation that handles submissions.

## Tracks (version 0.1)

| Track | Task | Metric | Spec |
| --- | --- | --- | --- |
| `chess` | The exact next move of one held-out Lichess player, after reading that player's first 800 positions | Top-1 accuracy (%), higher is better | [tracks/chess.md](tracks/chess.md) |
| `psych101` | The responses of held-out participants in 36 Psych-101 tasks | Negative log-likelihood, lower is better | [tracks/psych101.md](tracks/psych101.md) |
| `time_to_know` | Accuracy on later trials after seeing only the first K = 1, 5, 10, 20 trials of a held-out person | Mean accuracy over K (%), higher is better | [tracks/time_to_know.md](tracks/time_to_know.md) |
| `eyebench_dyslexia` | Dyslexia from the eye movements of one reading trial (CopCo, EyeBench protocol) | AUROC, higher is better | [tracks/eyebench_dyslexia.md](tracks/eyebench_dyslexia.md) |

Each track is ranked separately. Rival systems are listed even where they beat the maintainers' own entries,
which they do on every track today. Numbers measured on a different test sample are shown but never ranked.

## What an outside team can run today

Version 0.1 is honest about its gaps. Three tracks can be run by anyone now; chess cannot yet be reproduced exactly.

| Track | Can you run it today? | Can your entry be ranked? |
| --- | --- | --- |
| `psych101` | Yes. Request the gated test split from its authors on Hugging Face and score your own model. | Not from a predictions file: the score cannot be re-computed without the model. It is listed as Self-reported until the maintainers re-run a released checkpoint. |
| `eyebench_dyslexia` | Yes. EyeBench's code, folds and labels are public. | Yes. The maintainers re-score your predictions file; it then becomes Verified. |
| `chess` | Not exactly. The list of test players and positions is not published yet. You can follow the protocol on your own player sample. Version 0.2 will move to the public Maia4All cohort. | Not yet. A number on your own sample is listed as an unranked reference. |
| `time_to_know` | Yes, but nobody outside has done it yet. A script rebuilds the list of test trials from your own copy of the gated Psych-101 test split. | Yes. The maintainers re-score your predictions file against their own list of test trials; it then becomes Verified. |

"Held out" means held out from everything the entrant trains or tunes. On chess the frozen base models were
trained by their authors on public Lichess games from a period that covers the test games, so a base model may
have seen them; [tracks/chess.md](tracks/chess.md) explains what that does to the numbers.

There are no gold-label files in this repository, by design: see [Data and licences](#data-and-licences).

## Score your predictions

The scorer needs only Python 3.9 or later. It has no dependencies.

```bash
python3 scripts/score.py --track psych101 --pred my_psych101.jsonl
```

```bash
python3 scripts/score.py --track eyebench_dyslexia --pred my_copco.csv --gold copco_labels.csv
```

Each track's spec gives the predictions file format and how to build the gold file from the original source.
The scorer prints one JSON object; the number for the board is its `score` field.

What the scorer checks: duplicate rows are always refused. For `chess` and `time_to_know` every row is checked
against the gold file, so a missing or unknown row is refused. A `psych101` file must cover exactly the track's
36 tasks and an `eyebench_dyslexia` file exactly 4 folds. Whether every single transcript or trial is present
can only be checked against a list of the test rows, which you pass with `--index`; the specs say how to build
it. Without `--index` the scorer prints a warning and `"checked_against_index": false`.

## Submit

Use the **Submit** tab of the [leaderboard](https://mores-research.github.io/idiolect-bench/#submit). It checks
your entry in the browser and opens a GitHub issue with the form filled in. You can also open a
[submission issue](https://github.com/mores-research/idiolect-bench/issues/new?template=submission.yml) directly.

We need exact scores, the predictions files that produced them, the model size and a public paper or repository
link. We do not need model code or weights. Do not attach test data or gold labels.

What happens next:

1. A bot reads the form within about a minute and replies with what it found. Edit the issue to fix anything.
2. A maintainer lists the entry as **Self-reported** (shown, not ranked).
3. On tracks that can be re-scored from a predictions file (see the table above), maintainers re-score yours
   with `scripts/score.py`. If the numbers match, the entry becomes **Verified** on that track and is ranked.

You can check a submission before sending it:

```bash
python3 scripts/validate_submission.py my_submission.json
```

The JSON format is in [submission/template.json](submission/template.json).

## How entries are labelled

| Label | Meaning | Ranked |
| --- | --- | --- |
| Verified | An outside submission whose predictions files the maintainers re-scored, getting the same numbers | Yes |
| Published | A number printed in a paper or on a benchmark's official results page, on the same test sample and protocol | Yes |
| Authors' results | Computed by the maintainers from per-task results that the authors released; the number itself is not printed in their paper | Yes |
| Maintainer run | Someone else's model or method, run and scored by the maintainers | Yes |
| Maintainer entry (†) | The maintainers' own model, run and scored by the maintainers | Yes |
| Self-reported | A submission, or a maintainer entry, whose predictions have not been re-scored | No |
| Reference | Measured on a different sample, a subsample or a different protocol; also baselines shown for scale | No |

Mores Research maintains this board and also enters its own models. Those entries are marked †. Nobody else has
checked them, so read them as the claims of an interested party. A maintainer entry cannot be marked Verified,
Published or Authors' results by the maintainers themselves; the data checks enforce this.

## Repository layout

```
leaderboard/entries.json   every result on the board (the single source of truth)
leaderboard/tracks.json    track definitions, captions and notes
tracks/                    full specification of each track
scripts/score.py           reference scorer
scripts/                   validation, issue parsing, board updates, site build, Psych-101 list builder
site/                      the static leaderboard page (plain HTML, CSS and JavaScript)
submissions/               a stored copy of each accepted submission
tests/                     unit tests for all of the above
.github/                   submission form and the three workflows
```

Run the site locally:

```bash
python3 scripts/build_site.py && python3 -m http.server -d _site 8000
```

Run the checks:

```bash
python3 -m unittest discover -s tests && python3 scripts/check_entries.py
```

## For maintainers

The board changes only through commits to `leaderboard/entries.json`. Submissions are handled with labels on
the submission issue. Only people with write access can apply them; the workflow checks this and removes a
label applied by anyone else.

| Label | Effect |
| --- | --- |
| `accepted` | Lists the entry as Self-reported and stores a copy in `submissions/`. Refused if the form check did not pass |
| `verified:<track>` | Marks one track Verified, for example `verified:eyebench_dyslexia`. Use it after you re-scored that track's predictions file and got the same number |
| `verified` | The same for every track of the submission that can be verified. Use it only when you re-scored all of them |
| `rejected` | Removes the entry and closes the issue |

Rules the workflow enforces:

- Only tracks marked `"verifiable": true` in `leaderboard/tracks.json` can be verified (today `time_to_know`
  and `eyebench_dyslexia`). The other tracks of a submission stay Self-reported.
- A verify label is refused if anything shown on the board (name, link, model size, scores, notes) was edited
  in the issue after acceptance. Apply `accepted` again first. Re-accepting keeps a track Verified only if its
  score and model size are unchanged.
- The reply on the issue lists the tracks and scores that were put on the board. Read it: the board is built
  from the issue text as it was when the label was applied.

After a label is applied, the workflow commits the change, replies on the issue and redeploys the site.
Close the issue yourself when nothing is left to do.

A Psych-101 submission is ranked only after you re-run its released checkpoint. Then edit its result in
`leaderboard/entries.json` by hand: set `"status": "maintainer-run"` and say in the notes what was run.
Corrections to existing rows, including rival numbers, are ordinary pull requests.

## Data and licences

- **Code** in this repository: MIT, see [LICENSE](LICENSE).
- **Leaderboard data and text** (`leaderboard/`, `tracks/`, `site/`, this file): CC BY 4.0, see
  [LICENSE-DATA.md](LICENSE-DATA.md). Rival numbers are copied from the cited sources with attribution.
- **No test data and no held-out labels are redistributed here.** Each spec names the original source:
  - Lichess open database: CC0.
  - Psych-101 test split: gated by its authors on Hugging Face, CC BY-ND 4.0, with a condition not to
    redistribute it. Nothing derived from it may be committed to this repository.
  - CopCo: CC BY 4.0 on OSF, fetched by EyeBench's own scripts.
- Models used as bases keep their own licences (Maia-2 MIT, Maia-3 AGPL-3.0, Maia4All GPL-3.0,
  Centaur and Minitaur under the Llama 3.1 licence).

## Scope

Idiolect is for research on models that people choose to use on their own behaviour, in personal and clinical
settings and with consent. It does not score identifying, tracking or profiling people, and submissions built
for those uses are out of scope.

## Citation

```bibtex
@misc{idiolect2026,
  title        = {Idiolect: a benchmark for predicting individual human behaviour},
  author       = {{Mores Research}},
  year         = {2026},
  howpublished = {\url{https://github.com/mores-research/idiolect-bench}},
  note         = {Leaderboard v0.1}
}
```

Please also cite the sources each track builds on. They are listed at the end of each track spec.
