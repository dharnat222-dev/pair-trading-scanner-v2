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



def test_price_panel_flags_only_symbol_with_non_positive_prices():
    import pandas as pd
    from nse_data import _find_price_anomaly_symbols

    panel = pd.DataFrame(
        {"GOOD": [100.0, 101.0], "BAD": [100.0, 0.0]},
        index=pd.date_range("2026-01-01", periods=2),
    )
    assert _find_price_anomaly_symbols(panel) == {"BAD"}


def test_price_panel_flags_large_daily_jump_per_symbol():
    import pandas as pd
    from nse_data import _find_price_anomaly_symbols

    panel = pd.DataFrame(
        {"GOOD": [100.0, 101.0], "CORP_ACTION_OR_BAD_DATA": [100.0, 140.0]},
        index=pd.date_range("2026-01-01", periods=2),
    )
    assert _find_price_anomaly_symbols(panel) == {"CORP_ACTION_OR_BAD_DATA"}


def test_price_panel_allows_normal_moves_and_sparse_listing_history():
    import pandas as pd
    from nse_data import _find_price_anomaly_symbols

    panel = pd.DataFrame(
        {"ABC": [100.0, 101.0, 102.0], "NEW": [None, 50.0, 50.5]},
        index=pd.date_range("2026-01-01", periods=3),
    )
    assert _find_price_anomaly_symbols(panel) == set()



def test_unsafe_roll_symbols_are_excluded_without_dropping_valid_symbols():
    import pandas as pd
    from nse_data import _exclude_unsafe_roll_symbols

    selected = pd.DataFrame({
        "Symbol": ["GOOD", "BAD", "GOOD"],
        "Close": [100.0, 50.0, 101.0],
    })
    result = _exclude_unsafe_roll_symbols(selected, {"BAD"})
    assert result["Symbol"].tolist() == ["GOOD", "GOOD"]


def test_unsafe_roll_filter_fails_when_every_symbol_is_unsafe():
    import pandas as pd
    from nse_data import _exclude_unsafe_roll_symbols

    selected = pd.DataFrame({"Symbol": ["BAD"], "Close": [50.0]})
    with pytest.raises(RuntimeError, match="No symbols remain"):
        _exclude_unsafe_roll_symbols(selected, {"BAD"})


def test_price_panel_does_not_treat_multi_session_gap_as_one_day_jump():
    import pandas as pd
    from nse_data import _find_price_anomaly_symbols

    panel = pd.DataFrame(
        {"GAPPED": [100.0, None, 140.0], "NORMAL": [100.0, 101.0, 102.0]},
        index=pd.date_range("2026-01-01", periods=3),
    )
    assert _find_price_anomaly_symbols(panel) == set()



def test_expected_nse_fo_sessions_excludes_weekends_and_official_holidays():
    from datetime import date
    from nse_data import _expected_nse_fo_sessions

    sessions = _expected_nse_fo_sessions(date(2024, 1, 25), date(2024, 1, 29))
    assert sessions == [date(2024, 1, 25), date(2024, 1, 29)]


def test_expected_nse_fo_sessions_fails_for_unconfigured_year():
    from datetime import date
    from nse_data import _expected_nse_fo_sessions

    with pytest.raises(RuntimeError, match="calendar is not configured"):
        _expected_nse_fo_sessions(date(2027, 1, 1), date(2027, 1, 4))


def test_bhavcopy_coverage_fails_when_expected_session_is_missing():
    from datetime import date
    from nse_data import _validate_bhavcopy_session_coverage

    available = {date(2024, 1, 25)}
    with pytest.raises(RuntimeError, match="Missing NSE F&O Bhavcopy"):
        _validate_bhavcopy_session_coverage(
            date(2024, 1, 25), date(2024, 1, 29), available
        )


def test_bhavcopy_coverage_accepts_official_holiday_without_archive():
    from datetime import date
    from nse_data import _validate_bhavcopy_session_coverage

    available = {date(2024, 1, 25), date(2024, 1, 29)}
    _validate_bhavcopy_session_coverage(
        date(2024, 1, 25), date(2024, 1, 29), available
    )



def test_bhavcopy_embedded_trade_date_must_match_requested_date():
    import pandas as pd
    from datetime import date
    from nse_data import _validate_bhavcopy_trade_date

    frame = pd.DataFrame({"TradDt": ["2026-12-24", "2026-12-24"]})
    _validate_bhavcopy_trade_date(frame, date(2026, 12, 24))


def test_bhavcopy_embedded_trade_date_mismatch_fails_closed():
    import pandas as pd
    from datetime import date
    from nse_data import _validate_bhavcopy_trade_date

    frame = pd.DataFrame({"TradDt": ["2026-12-23"]})
    with pytest.raises(RuntimeError, match="date mismatch"):
        _validate_bhavcopy_trade_date(frame, date(2026, 12, 24))


def test_expected_nse_fo_sessions_includes_special_weekend_and_muhurat_sessions():
    from datetime import date
    from nse_data import _expected_nse_fo_sessions

    assert _expected_nse_fo_sessions(date(2024, 1, 19), date(2024, 1, 22)) == [
        date(2024, 1, 19), date(2024, 1, 20), date(2024, 1, 22)
    ]
    assert _expected_nse_fo_sessions(date(2025, 1, 31), date(2025, 2, 3)) == [
        date(2025, 1, 31), date(2025, 2, 1), date(2025, 2, 3)
    ]


def test_muhurat_session_is_not_treated_as_a_missing_holiday():
    from datetime import date
    from nse_data import _validate_bhavcopy_session_coverage

    available = {date(2024, 11, 1)}
    _validate_bhavcopy_session_coverage(date(2024, 11, 1), date(2024, 11, 1), available)
