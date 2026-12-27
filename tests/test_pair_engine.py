import numpy as np
import pandas as pd
import pytest

import pair_engine


def _run_analyzer(monkeypatch, z_direction):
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
    monkeypatch.setattr(analyzer, "calculate_net_score", lambda *_args, **_kwargs: 5)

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
