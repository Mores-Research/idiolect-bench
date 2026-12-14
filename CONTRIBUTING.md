# Contributing

Thanks for helping. There are three kinds of contribution.

## 1. Submit a result

Use the Submit tab of the [leaderboard](https://mores-research.github.io/idiolect-bench/#submit) or open a
[submission issue](https://github.com/mores-research/idiolect-bench/issues/new?template=submission.yml).
The README explains what happens next. Please do not open a pull request that edits
`leaderboard/entries.json` to add your own result; entries are added through the issue so that every one
has a public record.

## 2. Correct a number

If a number on the board is wrong, including a rival's or one of the maintainers', open an issue or a pull
request with the source. Corrections that lower the maintainers' own standing are as welcome as any other.

## 3. Improve the code, the specs or the site

Open a pull request. Before you do, run:

```bash
python3 -m unittest discover -s tests && python3 scripts/check_entries.py
```

Keep the scripts free of third-party dependencies. The site is plain HTML, CSS and JavaScript with no build
tools, in a light, paper-like style.

## Rules for every contribution

- **No test data and no gold labels**, in any form: not in a pull request, not in an issue, not as an
  attachment. The Psych-101 test split in particular may not be redistributed, and files derived from it
  (such as the output of `scripts/build_psych101_lists.py`) fall under the same terms.
- No personal data about test participants or players beyond the public identifiers the original sources use.
- No credentials, tokens or private addresses.
- By contributing you agree that your contribution is published under this repository's licences
  (MIT for code, CC BY 4.0 for data and text).

## Scope

Idiolect is for research on models that people choose to use on their own behaviour, with consent.
Contributions aimed at identifying, tracking or profiling people are out of scope.
