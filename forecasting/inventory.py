from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.stats import norm


@dataclass(frozen=True)
class MinMax:
    sku: str
    weekly_demand: float
    safety_stock: float
    reorder_point: float
    max_level: float
    order_qty: int


def safety_stock(error_std_weekly: float, lead_time_days: float, service_level: float = 0.97) -> float:
    z = norm.ppf(service_level)
    return float(z * error_std_weekly * math.sqrt(lead_time_days / 7))


def min_max(
    sku: str,
    weekly_forecast: float,
    error_std_weekly: float,
    lead_time_days: float,
    review_weeks: float,
    position: float,
    moq: int,
    service_level: float = 0.97,
) -> MinMax:
    ss = safety_stock(error_std_weekly, lead_time_days, service_level)
    rop = weekly_forecast * lead_time_days / 7 + ss
    max_level = rop + weekly_forecast * review_weeks
    qty = 0
    if position <= rop:
        qty = int(max(moq, math.ceil((max_level - position) / moq) * moq))
    return MinMax(sku, weekly_forecast, ss, rop, max_level, qty)


def stock_value_at_service(error_std_weekly: float, lead_time_days: float, unit_cost: float, service_level: float = 0.97) -> float:
    return safety_stock(error_std_weekly, lead_time_days, service_level) * unit_cost


def simulate_policy(demand: np.ndarray, forecast: np.ndarray, error_std: float, lead_time_days: float, moq: int, review_weeks: int = 1, service_level: float = 0.97) -> dict:
    lt = max(1, round(lead_time_days / 7))
    ss = safety_stock(error_std, lead_time_days, service_level)
    on_hand = forecast[0] * (lt + review_weeks) + ss
    pipeline = [0.0] * lt
    stockouts = lost = 0
    levels = []
    for week, d in enumerate(demand):
        on_hand += pipeline.pop(0)
        served = min(on_hand, d)
        lost += d - served
        stockouts += d > on_hand
        on_hand -= served
        levels.append(on_hand)
        f = forecast[min(week, len(forecast) - 1)]
        target = f * (lt + review_weeks) + ss
        position = on_hand + sum(pipeline)
        order = 0.0
        if position < target:
            order = max(moq, math.ceil((target - position) / moq) * moq)
        pipeline.append(order)
    return {
        "avg_stock_units": float(np.mean(levels)),
        "fill_rate": float(1 - lost / max(demand.sum(), 1e-9)),
        "stockout_weeks": int(stockouts),
    }
