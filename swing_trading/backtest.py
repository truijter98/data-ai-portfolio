from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd

TICKERS = [f"T{i:02d}" for i in range(30)]


@dataclass
class Config:
    risk_per_trade: float = 0.01
    max_positions: int = 5
    stop_atr: float = 1.5
    target_r: float = 2.0
    max_hold_days: int = 10
    slippage_bps: float = 5.0
    commission: float = 0.0
    regime_filter: bool = True
    drawdown_stop: float | None = None
    variant: str = "A"
    seed: int = 0


@dataclass
class Trade:
    ticker: str
    entry_date: pd.Timestamp
    entry: float
    stop: float
    target: float
    shares: int
    exit_date: pd.Timestamp | None = None
    exit: float | None = None
    reason: str = ""

    @property
    def r_multiple(self) -> float:
        return (self.exit - self.entry) / (self.entry - self.stop)


def synthetic_prices(days: int = 2600, seed: int = 1) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2016-01-04", periods=days)
    regime = np.where((np.arange(days) // 250) % 4 == 2, -0.0006, 0.0005)
    market = np.cumsum(regime + rng.normal(0, 0.011, days))
    out = {"INDEX": _ohlc(dates, 100 * np.exp(market), rng, 0.006)}
    for t in TICKERS:
        beta = rng.uniform(0.7, 1.4)
        idio = np.cumsum(rng.normal(0.0001, 0.016, days))
        out[t] = _ohlc(dates, rng.uniform(20, 300) * np.exp(beta * market + idio), rng, 0.012)
    return out


def _ohlc(dates, close, rng, spread) -> pd.DataFrame:
    open_ = close * (1 + rng.normal(0, spread / 2, len(close)))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, spread, len(close))))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, spread, len(close))))
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close}, index=dates)


def indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["sma200"] = df.close.rolling(200).mean()
    df["sma50"] = df.close.rolling(50).mean()
    tr = pd.concat([df.high - df.low, (df.high - df.close.shift()).abs(), (df.low - df.close.shift()).abs()], axis=1).max(axis=1)
    df["atr"] = tr.rolling(14).mean()
    delta = df.close.diff()
    gain = delta.clip(lower=0).rolling(2).mean()
    loss = (-delta.clip(upper=0)).rolling(2).mean()
    df["rsi2"] = 100 - 100 / (1 + gain / loss.replace(0, np.nan))
    df["signal"] = (df.close > df.sma200) & (df.sma50 > df.sma200) & (df.rsi2 < 10)
    return df


def run(prices: dict[str, pd.DataFrame], cfg: Config, reviewer: Callable[[pd.Timestamp, list[dict]], list[str]] | None = None, capital: float = 100_000.0) -> dict:
    rng = np.random.default_rng(cfg.seed)
    data = {t: indicators(df) for t, df in prices.items() if t != "INDEX"}
    index = prices["INDEX"].assign(sma200=lambda d: d.close.rolling(200).mean())
    dates = index.index[200:]
    equity, peak, cash = capital, capital, capital
    open_trades: list[Trade] = []
    closed: list[Trade] = []
    curve = []
    halted = None
    signal_rate = np.mean([d.signal.mean() for d in data.values()])

    for i, day in enumerate(dates[:-1]):
        nxt = dates[i + 1]
        for tr in list(open_trades):
            bar = data[tr.ticker].loc[day]
            held = (day - tr.entry_date).days
            exit_px, reason = None, ""
            if bar.low <= tr.stop:
                exit_px, reason = min(bar.open, tr.stop), "stop"
            elif bar.high >= tr.target:
                exit_px, reason = max(bar.open, tr.target), "target"
            elif held >= cfg.max_hold_days * 7 / 5:
                exit_px, reason = bar.close, "time"
            if exit_px is not None:
                exit_px *= 1 - cfg.slippage_bps / 1e4
                tr.exit, tr.exit_date, tr.reason = exit_px, day, reason
                cash += tr.shares * exit_px - cfg.commission
                open_trades.remove(tr)
                closed.append(tr)

        marked = cash + sum(t.shares * data[t.ticker].loc[day].close for t in open_trades)
        peak = max(peak, marked)
        curve.append((day, marked))
        if cfg.drawdown_stop and halted is None and marked < peak * (1 - cfg.drawdown_stop):
            halted = day
        if halted is not None:
            continue
        if cfg.regime_filter and index.loc[day].close < index.loc[day].sma200:
            continue

        held = {t.ticker for t in open_trades}
        if cfg.variant == "C":
            cands = [t for t in data if t not in held and data[t].loc[day].close > 0 and rng.random() < signal_rate]
        else:
            cands = [t for t in data if t not in held and bool(data[t].loc[day].signal)]
        info = [{"ticker": t, "close": round(float(data[t].loc[day].close), 2), "rsi2": round(float(data[t].loc[day].rsi2), 1)} for t in cands]
        if reviewer is not None and info:
            approved = set(reviewer(day, info))
            cands = [t for t in cands if t in approved]
        slots = cfg.max_positions - len(open_trades)
        for t in sorted(cands, key=lambda t: data[t].loc[day].rsi2 if cfg.variant != "C" else rng.random())[: max(slots, 0)]:
            atr = data[t].loc[day].atr
            entry = data[t].loc[nxt].open * (1 + cfg.slippage_bps / 1e4)
            stop = entry - cfg.stop_atr * atr
            if stop <= 0 or not np.isfinite(atr):
                continue
            shares = int(marked * cfg.risk_per_trade / (entry - stop))
            shares = min(shares, int(cash / entry))
            if shares <= 0:
                continue
            cash -= shares * entry + cfg.commission
            open_trades.append(Trade(t, nxt, entry, stop, entry + cfg.target_r * (entry - stop), shares))

    eq = pd.Series(dict(curve))
    return {"trades": closed, "equity": eq, "halted": halted, "metrics": metrics(closed, eq, capital)}


def metrics(trades: list[Trade], equity: pd.Series, capital: float) -> dict:
    r = np.array([t.r_multiple for t in trades]) if trades else np.array([0.0])
    wins, losses = r[r > 0].sum(), -r[r < 0].sum()
    years = max((equity.index[-1] - equity.index[0]).days / 365.25, 1e-9)
    dd = (equity / equity.cummax() - 1).min()
    t_stat = r.mean() / (r.std(ddof=1) / np.sqrt(len(r))) if len(r) > 1 and r.std() > 0 else 0.0
    return {
        "trades": len(trades),
        "avg_R": round(float(r.mean()), 3),
        "t_stat": round(float(t_stat), 2),
        "profit_factor": round(float(wins / losses), 2) if losses else float("inf"),
        "total_return": round(float(equity.iloc[-1] / capital - 1), 3),
        "cagr": round(float((equity.iloc[-1] / capital) ** (1 / years) - 1), 3),
        "max_drawdown": round(float(dd), 3),
    }


def main(argv: list[str] | None = None) -> pd.DataFrame:
    parser = argparse.ArgumentParser(description="Swing trading backtest on synthetic data")
    parser.add_argument("--no-regime-filter", action="store_true")
    args = parser.parse_args(argv)
    prices = synthetic_prices()
    rows = {}
    base = Config(regime_filter=not args.no_regime_filter)
    rows["A: baseline"] = run(prices, base)["metrics"]
    for s in (1, 2, 3):
        rows[f"C: random filter (seed {s})"] = run(prices, Config(regime_filter=base.regime_filter, variant="C", seed=s))["metrics"]
    rows["A without regime filter"] = run(prices, Config(regime_filter=False))["metrics"]
    rows["A with 10% drawdown stop"] = run(prices, Config(regime_filter=base.regime_filter, drawdown_stop=0.10))["metrics"]
    rows["A with 0.25% slippage"] = run(prices, Config(regime_filter=base.regime_filter, slippage_bps=25))["metrics"]
    table = pd.DataFrame(rows).T
    print(table.to_markdown())
    return table


if __name__ == "__main__":
    main()
