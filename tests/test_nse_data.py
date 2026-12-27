from datetime import date, timedelta

import pytest

from nse_data import _validate_history_freshness


def test_history_older_than_ten_days_raises():
    today = date(2026, 12, 27)
    latest_trade_date = today - timedelta(days=11)
    with pytest.raises(RuntimeError, match="stale"):
        _validate_history_freshness(latest_trade_date, today=today)


def test_history_exactly_ten_days_old_is_allowed():
    today = date(2026, 12, 27)
    latest_trade_date = today - timedelta(days=10)
    assert _validate_history_freshness(latest_trade_date, today=today) == 10


def test_future_trade_date_is_rejected():
    today = date(2026, 12, 27)
    with pytest.raises(RuntimeError, match="future TradeDate"):
        _validate_history_freshness(today + timedelta(days=1), today=today)
