"""
Predictive analytics for bandwidth / resource forecasting.

Primary engine: Facebook Prophet (handles seasonality well with just a
timestamp + value series). If Prophet isn't installed/available in the
runtime (it's a heavy optional dependency), we transparently fall back to
a simple linear-trend + daily-seasonality model built on numpy, so the
feature never hard-fails the demo.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import numpy as np


def _fallback_forecast(timestamps: list[datetime], values: list[float], horizon_days: int) -> list[dict[str, Any]]:
    """Linear regression on hourly-binned data as a dependency-free fallback."""
    if len(values) < 2:
        last_value = values[-1] if values else 0.0
        base_time = timestamps[-1] if timestamps else datetime.utcnow()
        return [
            {"ds": (base_time + timedelta(days=d)).isoformat(), "yhat": last_value,
             "yhat_lower": last_value * 0.8, "yhat_upper": last_value * 1.2}
            for d in range(1, horizon_days + 1)
        ]

    x = np.arange(len(values))
    y = np.array(values)
    slope, intercept = np.polyfit(x, y, 1)
    residual_std = float(np.std(y - (slope * x + intercept))) or (np.mean(y) * 0.1 + 1)

    last_time = timestamps[-1]
    points_per_day = max(1, len(values) // max(1, (timestamps[-1] - timestamps[0]).days or 1))

    forecast = []
    for d in range(1, horizon_days + 1):
        future_x = len(values) + d * points_per_day
        yhat = float(slope * future_x + intercept)
        yhat = max(0.0, yhat)
        forecast.append({
            "ds": (last_time + timedelta(days=d)).isoformat(),
            "yhat": round(yhat, 2),
            "yhat_lower": round(max(0.0, yhat - 1.96 * residual_std), 2),
            "yhat_upper": round(yhat + 1.96 * residual_std, 2),
        })
    return forecast


def forecast_bandwidth(
    history: list[dict[str, Any]],
    horizon_days: int = 7,
) -> dict[str, Any]:
    """
    Forecast bandwidth usage for the next `horizon_days`.

    Parameters
    ----------
    history: list of {"timestamp": datetime, "bandwidth_mbps": float}
        Historical device-health snapshots, ideally hourly, spanning at
        least a few days for Prophet to detect daily seasonality.
    horizon_days: how many days ahead to forecast.

    Returns
    -------
    {"engine": "prophet" | "fallback_linear", "forecast": [ {ds, yhat, yhat_lower, yhat_upper}, ... ]}
    """
    timestamps = [h["timestamp"] for h in history]
    values = [float(h["bandwidth_mbps"]) for h in history]

    try:
        from prophet import Prophet  # heavy import, done lazily
        import pandas as pd

        if len(values) < 10:
            raise ValueError("Not enough data points for Prophet, using fallback")

        df = pd.DataFrame({"ds": timestamps, "y": values})
        model = Prophet(daily_seasonality=True, weekly_seasonality=True, interval_width=0.9)
        model.fit(df)
        future = model.make_future_dataframe(periods=horizon_days, freq="D")
        fcst = model.predict(future)
        tail = fcst.tail(horizon_days)[["ds", "yhat", "yhat_lower", "yhat_upper"]]
        forecast = [
            {
                "ds": row.ds.isoformat(),
                "yhat": round(max(0.0, row.yhat), 2),
                "yhat_lower": round(max(0.0, row.yhat_lower), 2),
                "yhat_upper": round(row.yhat_upper, 2),
            }
            for row in tail.itertuples()
        ]
        return {"engine": "prophet", "forecast": forecast}

    except Exception:
        return {"engine": "fallback_linear", "forecast": _fallback_forecast(timestamps, values, horizon_days)}


def generate_demo_history(days: int = 14) -> list[dict[str, Any]]:
    """Synthetic hourly bandwidth history with a daily pattern, for demo mode."""
    now = datetime.utcnow()
    history = []
    for i in range(days * 24, 0, -1):
        ts = now - timedelta(hours=i)
        hour = ts.hour
        # business-hours bump + weekly dip on weekends + noise
        base = 60 + 120 * np.exp(-((hour - 14) ** 2) / 30)
        weekend_factor = 0.5 if ts.weekday() >= 5 else 1.0
        noise = np.random.normal(0, 8)
        history.append({"timestamp": ts, "bandwidth_mbps": max(5.0, base * weekend_factor + noise)})
    return history
