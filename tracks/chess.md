# Track: chess

**Task.** Predict the exact next move of one Lichess player, after reading that player's earlier positions.
The player is held out from everything the entrant trains. The frozen base models are another matter: their
training games cover the test period (see "Known limits").

## Data

- Source: the [Lichess open database](https://database.lichess.org/) (CC0), rated blitz games with clock
  information, October to December 2023.
- Test players: 110 players drawn by the maintainers, 10 from each of 11 rating bins (under 1100, nine
  100-point bins from 1100 to 1999, and 2000 or above). They are disjoint from the players the
  maintainers' own models were trained on; the base models' training data is discussed under "Known limits".
- The protocol follows Maia4All (Tang et al., TMLR 2026).

## Protocol

For each test player, in the order the games were played:

1. Keep positions where it is the player's move. Drop the first 10 plies of every game and every position
   where either side has under 30 seconds on the clock.
2. **Context:** the player's first 800 kept positions (about 20 games). A model may read these, with the
   moves the player made.
3. **Scored:** the player's last 2,048 kept positions. 110 x 2,048 = 225,280 moves, the same rows for every model.

A model may use any public chess model as a base. It may not train or tune on the test players' scored positions.

## Predictions file

CSV with a header and one row per scored position:

```
player_id,position_id,move_uci
p001,000017,e2e4
```

## Metric

Top-1 accuracy in percent over all 225,280 positions (micro-average). Higher is better.

```bash
python3 scripts/score.py --track chess --pred my_chess.csv --gold chess_gold.csv
```

The gold file has the same three columns, with the move the player actually made.

## What is and is not public

- The list of test players and positions is **not published yet**, so this track cannot be reproduced exactly
  outside. An outside team can follow the protocol on its own sample of players; that number is listed as an
  unranked reference, because player samples differ by a point or more (Maia-2 scores 52.73 on this track's
  players, 51.46 in the Maia4All paper and 52.20 in the Maia4All authors' release).
- The Maia4All authors published their own 110 test players and checkpoints on 2 December 2026
  ([CSSLab/maia4all](https://github.com/CSSLab/maia4all), GPL-3.0). No model on this board has been run on that
  cohort yet. **Version 0.2 will move this track to that public cohort**, so that every entry can be reproduced.

## Known limits

- **Base-model overlap.** Maia-3 was trained on Lichess games from January 2023 to July 2025, and the public
  Maia-2 weights on games up to November 2023. Both windows cover this track's test games, so the base models
  may have seen them. Rows on the same base are affected alike, but the absolute numbers are optimistic. The
  board therefore also shows a 2026 column: the Maia-3 79M rows re-scored on 108 new players from August to
  October 2026, after the training window. That column is a check and is not ranked.
- **Noise.** Each number is over 225,280 moves but only 110 players. Repeats of one recipe with a new seed differ
  by about 0.1 points.
- **Size.** Parameters are counted at prediction time and include any frozen model the method needs.

## Cite

- Tang et al., "Learning to Imitate with Less: Efficient Individual Behavior Modeling in Chess" (Maia4All),
  TMLR 2026, [arXiv:2507.21488](https://arxiv.org/abs/2507.21488).
- Tang et al., "Maia-2: A Unified Model for Human-AI Alignment in Chess", NeurIPS 2024,
  [arXiv:2409.20553](https://arxiv.org/abs/2409.20553).
- Monroe et al., "Chessformer: A Unified Architecture for Chess Modeling" (Maia-3), ICLR 2026,
  [arXiv:2605.19091](https://arxiv.org/abs/2605.19091).
- The Lichess open database, <https://database.lichess.org/>.
