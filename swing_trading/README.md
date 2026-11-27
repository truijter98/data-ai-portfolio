# 8 · Swing trading research system: rules first, agents only veto

**Question:** can LLM agents improve a simple swing trading strategy, and how do you find out honestly?

This is a research and paper-trading project, not investment advice and not a live trading system. It is in this portfolio because the method transfers directly to business AI: measure a baseline, compare against chance, and never let a language model take an action that code has not allowed.

## Architecture

```
Daily data ──► Scanner (code) ──► Candidates ──► Reviewer agent ──► Risk layer (code) ──► Orders (paper)
               trend + pullback                  may only REMOVE     position size 1% risk,
               regime filter                     candidates          max 5 positions, stop,
                                                                     target, time exit,
                                                                     drawdown stop
```

The rule that matters most: **the plan can only restrict.** The reviewer returns a list of tickers to keep; the code intersects that list with the scanner's candidates, so an agent can never add a trade, change a size or move a stop.

## The honest test: compare with a random filter

Variant C replaces the entry signal with a random draw at the same frequency. If the strategy cannot clearly beat its own random twin, there is no proven edge, however good the equity curve looks.

On the synthetic data in this repo (random-walk prices, so by construction there is *no* edge):

| Variant | Trades | Avg R | t-stat | Profit factor | Max drawdown |
|---|---|---|---|---|---|
| A: baseline | 848 | +0.04 | 0.91 | 1.07 | −30% |
| C: random filter, 3 seeds | ~910 | +0.02 to +0.05 | 0.5–1.3 | 1.04–1.10 | −32% to −45% |
| A with 0.25% slippage | 869 | −0.03 | −0.68 | 0.95 | −48% |
| A with 10% drawdown stop | 70 | +0.15 | 0.94 | 1.29 | −10% |

![Strategy versus random filter](../docs/img/trading_equity.png)

Exactly as it should: A is indistinguishable from C, and modest trading costs turn it negative. A backtest framework that "found" an edge here would be broken.

On real market data my own version found a similar picture: about +0.06R per trade over 700+ trades, barely above chance, with costs larger than the net result. The conclusion was to fix data quality and costs first, add a market regime filter, and only then spend money on agents.

## Run

```bash
python -m swing_trading.backtest     # variants A, C (3 seeds), regime filter, drawdown stop, costs
python -m swing_trading.agents       # rules only vs. rules + veto-only reviewer
```

With `ANTHROPIC_API_KEY` and `SWING_USE_LLM=1`, the reviewer is Claude; otherwise a simple rule-based reviewer shows the mechanism. On this data the reviewer does not help (avg R +0.039 → +0.027), which is the point: an agent has to earn its place against the same benchmark as everything else.

## What transfers to business AI

- A **baseline** and a **random or naive benchmark** before any claim of improvement (compare project 1).
- **Costs in the model** from day one.
- **Agents propose, code disposes:** the same pattern as the procurement agent (project 4) and the social media bot (project 7).
