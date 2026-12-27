import numpy as np
import pandas as pd
import pytest

import pair_engine


def _run_analyzer(monkeypatch, z_direction, entry_threshold=2.0):
    n = 80
    steps = 0.01 + np.sin(np.arange(n)) * 0.001
    x = 100.0 * np.cumprod(1.0 + steps)

    reference = np.sin(np.arange(n - 1) * 1.7) * 0.0005
    target_window = reference[-30:]  # analyze_pair uses the latest 30 prior residuals
    target = float(target_window.mean())
    if z_direction > 0:
        final = target + 3.0 * float(target_window.std())
    elif z_direction < 0:
        final = target - 3.0 * float(target_window.std())
    else:
        final = target
    residual = np.concatenate([reference, [final]])

    class FakeOLSResult:
        params = np.array([0.0, 1.0])
        resid = residual

    class FakeOLS:
        def fit(self):
            return FakeOLSResult()

    monkeypatch.setattr(pair_engine.sm, "OLS", lambda *_args, **_kwargs: FakeOLS())
    monkeypatch.setattr(pair_engine, "coint", lambda *_args, **_kwargs: (-3.0, 0.01, None))
    monkeypatch.setattr(pair_engine, "adfuller", lambda *_args, **_kwargs: (-3.0, 0.01, None, None, None, None))
    monkeypatch.setattr(pair_engine, "calculate_hurst", lambda *_args, **_kwargs: 0.30)
    monkeypatch.setattr(pair_engine, "calculate_half_life", lambda *_args, **_kwargs: 5.0)

    analyzer = pair_engine.PairAnalyzer()
    analyzer.zscore_entry = entry_threshold
    monkeypatch.setattr(analyzer, "calculate_net_score", lambda *_args, **_kwargs: 60)

    prices = pd.DataFrame({"X": x, "Y": x + residual})
    result, reason = analyzer.analyze_pair("X", "Y", prices, volume_data=None)
    return result, reason


def test_positive_z_buys_ticker1_and_sells_ticker2(monkeypatch):
    result, reason = _run_analyzer(monkeypatch, 1)
    assert reason == "Pass"
    assert result["Z_Score"] >= 2.0
    assert (result["Action1"], result["Action2"]) == ("BUY", "SELL")


def test_negative_z_sells_ticker1_and_buys_ticker2(monkeypatch):
    result, reason = _run_analyzer(monkeypatch, -1)
    assert reason == "Pass"
    assert result["Z_Score"] <= -2.0
    assert (result["Action1"], result["Action2"]) == ("SELL", "BUY")


def test_zero_z_score_is_no_trade(monkeypatch):
    result, reason = _run_analyzer(monkeypatch, 0)
    assert reason == "Pass"
    assert result["Z_Score"] == pytest.approx(0.0, abs=1e-12)
    assert result["Entry_Status"] == "⛔ NO TRADE"
    assert (result["Action1"], result["Action2"]) == ("NO TRADE", "NO TRADE")



def test_hurst_uses_increment_scaling_exponent_without_doubling(monkeypatch):
    monkeypatch.setattr(
        pair_engine.np,
        "polyfit",
        lambda *_args, **_kwargs: np.array([0.25, 0.0]),
    )
    assert pair_engine.calculate_hurst(np.arange(40, dtype=float), max_lag=10) == pytest.approx(0.25)


def test_cointegration_receives_y_then_x_to_match_residual_regression(monkeypatch):
    captured = {}
    original_coint = pair_engine.coint

    def capture_coint(y, x, *args, **kwargs):
        captured["y"] = np.asarray(y).copy()
        captured["x"] = np.asarray(x).copy()
        return original_coint(y, x, *args, **kwargs)

    monkeypatch.setattr(pair_engine, "coint", capture_coint)
    n = 100
    x = 100 + np.cumsum(np.random.default_rng(7).normal(0, 0.2, n))
    y = 2.0 * x + np.random.default_rng(8).normal(0, 0.05, n)
    # The test checks argument orientation even if the real statistical gate rejects the sample.
    analyzer = pair_engine.PairAnalyzer()
    analyzer.correlation_threshold = -1.0
    analyzer.cointegration_threshold = 1.0
    analyzer.half_life_min = 0
    analyzer.half_life_max = 999
    analyzer.volatility_threshold = 10.0
    analyzer.beta_min = -100.0
    analyzer.beta_max = 100.0
    analyzer.min_data_points = 60
    analyzer.analyze_pair("X", "Y", pd.DataFrame({"X": x, "Y": y}), None)
    np.testing.assert_allclose(captured["y"], y)
    np.testing.assert_allclose(captured["x"], x)


def test_subthreshold_z_score_is_wait_not_buy_sell(monkeypatch):
    result, reason = _run_analyzer(monkeypatch, 1, entry_threshold=4.0)
    assert reason == "Pass"
    assert result["Entry_Status"] == "⏳ WAIT"
    assert (result["Action1"], result["Action2"]) == ("WAIT", "WAIT")


def test_net_score_threshold_preserves_existing_setting_without_backtest():
    analyzer = pair_engine.PairAnalyzer()
    assert analyzer.min_net_score == 3


def test_mean_reversion_metric_is_explicitly_a_score():
    row = {"CADF_Confidence": 0.9, "ZScore_Percentile": 0.5}
    score = pair_engine.get_mean_reversion_score(row)
    assert 0 <= score <= 100
    assert pair_engine.get_mean_reversion_probability(row) == pytest.approx(score)


def test_pair_with_missing_session_is_not_compressed_into_daily_series(monkeypatch):
    result, reason = _run_analyzer(monkeypatch, 1)
    # Insert a missing common session late enough that no 60-session
    # uninterrupted sample remains after it.
    n = 80
    steps = 0.01 + np.sin(np.arange(n)) * 0.001
    x = 100.0 * np.cumprod(1.0 + steps)
    residual = np.sin(np.arange(n) * 1.7) * 0.0005
    prices = pd.DataFrame({"X": x, "Y": x + residual})
    prices.iloc[40, prices.columns.get_loc("X")] = np.nan
    analyzer = pair_engine.PairAnalyzer()
    result, reason = analyzer.analyze_pair("X", "Y", prices, volume_data=None)
    assert result is None
    assert reason == "Length"
