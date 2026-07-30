from datetime import datetime, timedelta

from app.services.predictive import forecast_bandwidth, generate_demo_history, _fallback_forecast


def test_generate_demo_history_produces_expected_length():
    history = generate_demo_history(days=5)
    assert len(history) == 5 * 24
    assert all("timestamp" in h and "bandwidth_mbps" in h for h in history)
    assert all(h["bandwidth_mbps"] >= 0 for h in history)


def test_fallback_forecast_returns_requested_horizon():
    now = datetime.utcnow()
    timestamps = [now - timedelta(hours=i) for i in range(48, 0, -1)]
    values = [50 + (i % 24) for i in range(48)]
    forecast = _fallback_forecast(timestamps, values, horizon_days=7)
    assert len(forecast) == 7
    for point in forecast:
        assert point["yhat"] >= 0
        assert point["yhat_lower"] <= point["yhat"] <= point["yhat_upper"]


def test_forecast_bandwidth_end_to_end_uses_some_engine():
    history = generate_demo_history(days=10)
    result = forecast_bandwidth(history, horizon_days=7)
    assert result["engine"] in ("prophet", "fallback_linear")
    assert len(result["forecast"]) == 7


def test_forecast_bandwidth_handles_sparse_history():
    history = generate_demo_history(days=1)[:3]
    result = forecast_bandwidth(history, horizon_days=3)
    assert len(result["forecast"]) == 3
