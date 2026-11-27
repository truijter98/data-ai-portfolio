from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

SEASON = 52
LAGS = (1, 2, 3, 4, 52)


def seasonal_naive(history: pd.Series, horizon: int) -> np.ndarray:
    if len(history) < SEASON:
        return np.repeat(history.iloc[-1], horizon).astype(float)
    last_season = history.iloc[-SEASON:].to_numpy()
    return np.resize(last_season, horizon).astype(float)


def moving_average(history: pd.Series, horizon: int, window: int = 8) -> np.ndarray:
    return np.repeat(history.iloc[-window:].mean(), horizon).astype(float)


def _features(units: pd.Series, weeks: pd.Series, promo: pd.Series) -> pd.DataFrame:
    df = pd.DataFrame({"units": units.to_numpy(), "promo": promo.astype(int).to_numpy()})
    woy = weeks.dt.isocalendar().week.astype(int).to_numpy()
    df["woy_sin"] = np.sin(2 * np.pi * woy / SEASON)
    df["woy_cos"] = np.cos(2 * np.pi * woy / SEASON)
    df["t"] = np.arange(len(df))
    for lag in LAGS:
        df[f"lag_{lag}"] = df["units"].shift(lag)
    df["roll_8"] = df["units"].shift(1).rolling(8).mean()
    return df


class GradientBoostingForecaster:
    def __init__(self, random_state: int = 0):
        self.model = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=random_state)
        self.columns: list[str] = []

    def fit(self, frame: pd.DataFrame) -> "GradientBoostingForecaster":
        feats = _features(frame.units, frame.week, frame.promo).dropna()
        self.columns = [c for c in feats.columns if c != "units"]
        self.model.fit(feats[self.columns], feats["units"])
        return self

    def predict(self, frame: pd.DataFrame, horizon: int, future_promo: np.ndarray | None = None) -> np.ndarray:
        units = frame.units.astype(float).tolist()
        weeks = list(frame.week)
        promo = list(frame.promo.astype(int))
        future_promo = np.zeros(horizon, dtype=int) if future_promo is None else future_promo
        out = []
        for h in range(horizon):
            weeks.append(weeks[-1] + pd.Timedelta(weeks=1))
            promo.append(int(future_promo[h]))
            units.append(np.nan)
            feats = _features(pd.Series(units), pd.Series(weeks), pd.Series(promo)).iloc[[-1]]
            feats = feats.fillna(np.nanmean(units[-8:]))
            yhat = max(0.0, float(self.model.predict(feats[self.columns])[0]))
            units[-1] = yhat
            out.append(yhat)
        return np.array(out)


def interval_forecast(frame: pd.DataFrame, horizon: int, future_promo: np.ndarray | None = None, holdout: int = 52, coverage: float = 0.8) -> pd.DataFrame:
    fit_part, check_part = frame.iloc[:-holdout], frame.iloc[-holdout:]
    check_pred = GradientBoostingForecaster().fit(fit_part).predict(fit_part, holdout, check_part.promo.to_numpy())
    residuals = check_part.units.to_numpy(float) - check_pred
    lo, hi = np.quantile(residuals, [(1 - coverage) / 2, 1 - (1 - coverage) / 2])
    point = GradientBoostingForecaster().fit(frame).predict(frame, horizon, future_promo)
    weeks = pd.date_range(frame.week.iloc[-1] + pd.Timedelta(weeks=1), periods=horizon, freq="W-MON")
    return pd.DataFrame({"week": weeks, "forecast": point, "lower": np.maximum(point + lo, 0), "upper": point + hi})


def wape(actual: np.ndarray, forecast: np.ndarray) -> float:
    return float(np.abs(actual - forecast).sum() / max(actual.sum(), 1e-9))


def bias(actual: np.ndarray, forecast: np.ndarray) -> float:
    return float((forecast - actual).sum() / max(actual.sum(), 1e-9))


def backtest(sales: pd.DataFrame, sku: str, horizon: int = 4, folds: int = 6) -> pd.DataFrame:
    s = sales[sales.sku == sku].sort_values("week").reset_index(drop=True)
    rows = []
    for k in range(folds, 0, -1):
        cut = len(s) - k * horizon
        train, test = s.iloc[:cut], s.iloc[cut : cut + horizon]
        actual = test.units.to_numpy(dtype=float)
        preds = {
            "seasonal_naive": seasonal_naive(train.units, horizon),
            "moving_average": moving_average(train.units, horizon),
            "gradient_boosting": GradientBoostingForecaster().fit(train).predict(train, horizon, test.promo.to_numpy()),
        }
        for model, p in preds.items():
            rows.append(
                {
                    "sku": sku,
                    "fold": folds - k + 1,
                    "model": model,
                    "wape": wape(actual, p),
                    "bias": bias(actual, p),
                    "abs_error_units": float(np.abs(actual - p).sum()),
                    "actual_units": float(actual.sum()),
                }
            )
    return pd.DataFrame(rows)
