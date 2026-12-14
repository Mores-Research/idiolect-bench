# Track: eyebench_dyslexia

**Task.** Tell from the eye movements of one reading trial whether the reader has dyslexia.

This track re-uses an existing public benchmark, EyeBench, and its protocol unchanged. It is here because it
asks an individual-level question from behaviour: what can a short sample of one person's reading tell a model
about that person?

## Data

- Benchmark: the CopCo dyslexia task (`CopCo_TYP`) of [EyeBench](https://eyebench.github.io/eyebench/) v1.0
  (Shubi, Reich et al., NeurIPS 2025 Datasets and Benchmarks).
- 4,782 trials from 57 readers of Danish, 19 of them with dyslexia. The other 38 include 10 second-language
  readers, so the task is dyslexia against everyone else, not against typical first-language readers only.
  One trial is one reader reading one paragraph.
- CopCo is published on OSF under CC BY 4.0. EyeBench's own scripts download it and build the folds.
- **Nothing from CopCo is redistributed here.** Labels and folds come from EyeBench's repository:
  <https://github.com/EyeBench/eyebench>.

## Protocol

EyeBench's protocol, as is:

- 4 folds, defined by EyeBench. Readers and texts are each split into four groups; in each fold one group is
  the test group and one the validation group. The test set has three regimes: unseen reader (a test-group
  reader on a text outside the test group), unseen text (a reader outside the test group on a test-group text),
  and unseen reader and text. "Outside the test group" means in the training or the validation part.
- The model scores each test trial on its own. Pooling a reader's trials before scoring is a different,
  reader-level task with much higher scores, and it is not part of this track.
- Train and tune only on the fold's training and validation parts.

## Predictions file

CSV with a header and one row per test trial per fold:

```
regime,fold,reader_id,trial_id,score
unseen_reader,0,P07,P07_speech3_par2,0.83
```

- `regime` is one of `unseen_reader`, `unseen_text`, `unseen_reader_and_text`.
- `fold` is EyeBench's fold number; all 4 folds must be in the file.
- `score` is any real number that is higher when the model thinks the reader has dyslexia.

## Metric

EyeBench's "Average" AUROC, times 100:

1. For each fold, one AUROC over all of its test trials (the three regimes pooled).
2. The mean over the 4 folds. This is the score. Higher is better.

The scorer also prints the standard error over folds (the population standard deviation divided by 2, as in
EyeBench's tables) and the AUROC of each regime. The board shows the unseen-reader regime as its own column: it
is the one where the person is new to the model.

```bash
python3 scripts/score.py --track eyebench_dyslexia --pred my_copco.csv --gold copco_labels.csv
```

The gold file has the columns `reader_id,label` (1 = dyslexia), built from EyeBench's data.

The scorer takes each trial's label from the `reader_id` you wrote in the predictions file. To check that
column, pass `--index`: a CSV with the columns `fold,trial_id,reader_id,regime`, one row per test trial per
fold, built from EyeBench's folds. The scorer then also checks that every test trial appears once and that
each row's reader and regime are the trial's real ones. Without `--index` it says that none of this was checked.

## Known limits

- **The average is not a pure new-person score.** Dyslexia is a property of the reader, and 40 to 45% of each
  fold's test trials are in the unseen-text regime, where the reader was available during training or model
  selection. A model can score there by recognising the reader. For how well a model does on a new person, read
  the unseen-readers column.
- **Small test set.** 57 readers and 4 folds. The top four published models (83.4, 82.9, 80.6, 80.2) have
  standard errors of 1.1 to 2.3, so gaps under about 2 points are ties.
- **Not an official EyeBench result.** EyeBench ran its 12 models itself and has no submission route for
  outside models. An entry here is self-evaluated on EyeBench's folds.
- **The maintainers' own entry is not ranked.** Its per-trial predictions were not kept, so it could not be
  re-scored with the definition above. It will be re-run.
- Rival numbers are copied from EyeBench's results page and repository (commit `ce87f38`), read on
  14 December 2026.

## Responsible use

A score on this track is a research measurement on 57 volunteers. It is not a screening or diagnostic tool, and
nothing here should be used to label a person without their consent and a qualified assessment.

## Cite

- Shubi, Reich, Gruteke Klein, Angel, Prasse, Jäger and Berzak, "EyeBench: Predictive Modeling from Eye
  Movements in Reading", Advances in Neural Information Processing Systems 38 (NeurIPS 2025), Datasets and
  Benchmarks Track, [doi:10.52202/085713-3749](https://doi.org/10.52202/085713-3749).
- Hollenstein, Barrett and Björnsdóttir, "The Copenhagen Corpus of Eye Tracking Recordings from Natural Reading
  of Danish Texts", LREC 2022.
- Björnsdóttir, Hollenstein and Barrett, "Dyslexia Prediction from Natural Reading of Danish Texts", NoDaLiDa 2023.
