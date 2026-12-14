# Track: time_to_know

**Task.** Show the model the first K trials of a held-out person, then predict that person's later
choices. Repeat for K = 1, 5, 10 and 20. The track asks how quickly a model gets to know someone.

**Status: experimental.** All current entries were run by the maintainers. No outside team has reproduced the
track yet.

## Data

Built from the held-out participants of Psych-101 (see [psych101.md](psych101.md) for the source and its
licence). The test split is gated and may not be redistributed, so nothing derived from it is in this
repository. You rebuild the list of test trials from your own copy:

```bash
python3 scripts/build_psych101_lists.py --test prompts_testing_t1.jsonl --out my_lists/
```

This writes `ttk_trials.csv` and `ttk_gold.csv` on your machine. They contain participants' responses, so keep
them local. The selection it makes:

- For each of the 36 tasks of the psych101 track, up to 30 held-out participants are drawn at random with a
  fixed seed. A participant with fewer than 30 trials is dropped. Only the first 200 trials of a transcript
  are used.
- Test trials: 10 per participant, spread evenly from trial index 20 to the participant's last trial. Trial
  indexes start at 0, so the first 20 trials are never test trials.
- Expected total: 6,680 test trials. If the script reports another count, your file or Python version differs
  from the maintainers'; please open an issue rather than submitting.

The script is a port of the code behind the board's numbers and has not yet been checked end to end by an
outside team. A submission is verified by re-scoring its predictions file against the maintainers' own list of
test trials. A file built from a different list is refused, so that check also tests the script.

## Protocol

For each participant and each K in {1, 5, 10, 20}:

1. The context is the start of the transcript up to and including the participant's K-th response: the task
   instructions and the first K trials.
2. Each test trial is then shown on its own, straight after that context. The model predicts the participant's
   response. It never sees the participant's other later responses, so it cannot copy them.

The test trials are the same at every K and for every model.

The model may be trained on the Psych-101 training split. It may not be trained or tuned on the test split, or
on held-out participants from any other source (see [psych101.md](psych101.md)).

## Predictions file

CSV with a header and one row per participant, K and test trial:

```
participant_id,K,trial_index,predicted_choice,p_actual
badham2017deficits/exp1.csv|3,5,23,A,0.61
```

- `participant_id`: the experiment and participant fields of the test file, joined with `|`, as in `ttk_trials.csv`.
- `predicted_choice`: the model's most likely response.
- `p_actual`: the probability the model gave to the response the participant actually made.

## Metric

Accuracy in percent at each K over all test trials, and the mean over the four K values. The mean is the score.
Higher is better.

```bash
python3 scripts/score.py --track time_to_know --pred my_ttk.csv --gold my_lists/ttk_gold.csv
```

The mean negative log-likelihood is reported next to it but is not ranked: it rises with K for every model
tested so far, because transcripts cut short like this are unlike the training data.

How the rows on the board were computed, for language models: a prediction counts as correct when the most
likely first token of the response is the participant's; the NLL is the mean cross-entropy over the response
tokens, averaged within each task and then across tasks. The scorer in this repository averages the NLL over
trials instead, so its NLL can differ slightly from the board's column. Accuracy, the ranked number, is
computed the same way in both.

## Known limits

- **Noise.** The two Minitaur-8B rows on the board are the same released model loaded in two ways (merged
  weights and adapter). They differ by up to 0.5 points at a single K. Gaps of that size are ties.
- **One seed.** Each row is a single run.
- **Not independently reproduced**, as said above.

## Cite

- Binz et al., "A foundation model to predict and capture human cognition", Nature, 2025
  ([doi:10.1038/s41586-025-09215-4](https://doi.org/10.1038/s41586-025-09215-4)).
