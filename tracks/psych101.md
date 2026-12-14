# Track: psych101

**Task.** Predict the responses of held-out participants in the Psych-101 collection of psychology experiments.

## Data

- Source: Psych-101 (Binz et al., Nature 2025). Training split:
  [marcelbinz/Psych-101](https://huggingface.co/datasets/marcelbinz/Psych-101) (Apache-2.0, open).
- Test split: [marcelbinz/Psych-101-test](https://huggingface.co/datasets/marcelbinz/Psych-101-test). It is
  **gated** by its authors under CC BY-ND 4.0, with a condition not to redistribute it. Request access on
  Hugging Face with your own account.
- **This repository contains no part of the test split**: no transcripts, no responses, no reformatted copies.
  Please do not attach any of it to a submission or a pull request.

The track uses the held-out participants of the 36 tasks that Centaur's evaluation code scores with its standard
metric. The 10 tasks with longer, multi-token responses are left out. By the maintainers' count this is 5,795
transcripts. The 36 tasks, by the name before the first `/` in the `experiment` field:

```
badham2017deficits, bahrami2020four, enkavi2019adaptivenback, enkavi2019digitspan, enkavi2019gonogo,
enkavi2019recentprobes, feng2021dynamics, flesch2018comparing, frey2017cct, frey2017risk,
gershman2018deconstructing, gershman2020reward, hebart2023things, hilbig2014generalized, kool2016when,
kool2017cost, lefebvre2017behavioural, levering2020revisiting, ludwig2023human, peterson2021using,
plonsky2018when, ruggeri2022globalizability, sadeghiyeh2020temporal, schulz2020finding,
somerville2017charting, speekenbrink2008learning, steingroever2015data, tomov2020discovery,
tomov2021multitask, waltz2020differential, wilson2014humans, wu2023chunking, wulff2018description,
wulff2018sampling, xiong2023neural, zorowitz2023data
```

## Protocol

- Each test transcript is one participant in one experiment, written as text. The participant's responses are
  marked with `<<` and `>>`.
- The model reads the transcript from the start. For each response, it is scored on the probability it gives
  to the tokens the participant actually produced, given everything before them. The participant's own earlier
  responses in the transcript are allowed context.
- The model may be trained on the Psych-101 training split. It may not be trained or tuned on the test split.
  Choosing a setting by its test score counts as tuning; if you did so, say it in the notes.
- **Held-out participants must not be in the training data from any source.** At least some of them also appear
  in ungated per-study datasets published by the Psych-101 authors, and in the original studies' own data. Do
  not train on those for held-out participants. A predictions file cannot show whether this rule was kept, so
  the declaration in a submission is taken on trust.
- Use a context limit of at least 32,768 tokens. A shorter limit drops a large share of the test trials, and
  such a run is listed as a reference, not ranked.

## Metric

Negative log-likelihood, following Centaur's evaluation code:

1. For each transcript, the mean cross-entropy (natural log) over its response tokens.
2. The mean of that over the transcripts of each task.
3. The mean over the 36 tasks. This is the score. Lower is better.

## Predictions file

JSON Lines, one line per held-out transcript, with the two identifying fields copied from the test file and
the per-transcript value from step 1:

```
{"experiment": "badham2017deficits/exp1.csv", "participant": "12", "nll": 0.5312}
```

```bash
python3 scripts/score.py --track psych101 --pred my_psych101.jsonl
```

The file holds no transcript text and no responses, so it can be shared. The scorer performs steps 2 and 3. It
refuses a file that does not cover exactly the 36 tasks: leave the other Psych-101 tasks out. With `--index` it
also checks that every test transcript appears once; without it, it says that this was not checked. Build that list from your own copy of the
test file with `python3 scripts/build_psych101_lists.py --test prompts_testing_t1.jsonl --out my_lists/`, and
keep the output on your machine.

## Known limits

- **Scores cannot be re-computed from a predictions file.** Step 1 needs the model and the gated data. A
  submission on this track is listed as Self-reported until the maintainers re-run a released checkpoint; it is
  then ranked and labelled Maintainer run. It never gets the Verified label.
- **Rows from different teams are not strictly like for like.** They were scored with different software,
  numeric precision and tokenizers. The same released Centaur-70B scores 0.4445 in its authors' files and 0.4628
  in an independent re-run with newer software. Treat gaps of about 0.01 between teams as ties.
- **Derived numbers.** The Centaur, Minitaur and Oh & Gobet rows are means over these 36 tasks, computed by the
  maintainers from the per-task results those authors released (Centaur model repository at commit `05d734a`,
  Oh & Gobet's repository at commit `5e22a0c`, read on 14 December 2026). They are not figures printed in the
  papers, which aggregate over other task sets. The board labels them "Authors' results".
- **Rank picked on the test set.** The Oh & Gobet rows use the best LoRA rank of their sweep. At the main
  setting of their paper (rank 16) the same models are all behind Centaur-70B.
- **Truncation.** Ranked rows use a context limit of 32,768 tokens, which drops about 2.5% of the test trials in
  Oh & Gobet's runs. Four of their models have limits of 8,192 or 4,096 tokens and lose 25 to 40% of the trials;
  those are listed as references.
- The count of 5,795 transcripts is the maintainers' own; the authors do not publish one for this subset.

## Cite

- Binz et al., "A foundation model to predict and capture human cognition", Nature, 2025
  ([doi:10.1038/s41586-025-09215-4](https://doi.org/10.1038/s41586-025-09215-4)); code and per-task results at
  <https://github.com/marcelbinz/Llama-3.1-Centaur-70B>.
- Oh and Gobet, "Small Foundation Models of Human Cognition and Behaviour", 2026,
  [arXiv:2608.05224](https://arxiv.org/abs/2608.05224); per-task results at
  <https://github.com/socius-org/Centauri>.
