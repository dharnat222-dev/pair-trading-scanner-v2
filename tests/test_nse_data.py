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
        date(2024, 1, 19), date(2024, 1, 20)
    ]
    assert _expected_nse_fo_sessions(date(2025, 1, 31), date(2025, 2, 3)) == [
        date(2025, 1, 31), date(2025, 2, 1), date(2025, 2, 3)
    ]


def test_muhurat_session_is_not_treated_as_a_missing_holiday():
    from datetime import date
    from nse_data import _validate_bhavcopy_session_coverage

    available = {date(2024, 11, 1)}
    _validate_bhavcopy_session_coverage(date(2024, 11, 1), date(2024, 11, 1), available)



def test_legacy_bhavcopy_is_normalized_without_inventing_lot_size():
    import pandas as pd
    from datetime import date
    from nse_data import _normalize_legacy_bhavcopy

    raw = pd.DataFrame({
        "INSTRUMENT": ["FUTSTK"],
        "SYMBOL": ["ABC"],
        "EXPIRY_DT": ["25-JAN-2024"],
        "CLOSE": [123.45],
        "CONTRACTS": [100],
        "OPEN_INT": [5000],
        "TIMESTAMP": ["28-DEC-2023"],
    })
    result = _normalize_legacy_bhavcopy(raw, date(2023, 12, 28))
    assert result.loc[0, "FinInstrmTp"] == "STF"
    assert result.loc[0, "TckrSymb"] == "ABC"
    assert result.loc[0, "ClsPric"] == 123.45
    assert result.loc[0, "NewBrdLotQty"] != result.loc[0, "NewBrdLotQty"]


def test_legacy_and_udiff_bhavcopy_filename_cutover():
    from datetime import date
    from nse_data import _filename

    assert _filename(date(2023, 12, 28)) == "fo28DEC2023bhav.csv.zip"
    assert _filename(date(2024, 7, 8)) == "BhavCopy_NSE_FO_0_0_0_20240708_F_0000.csv.zip"


def test_verified_2024_election_and_special_holidays_are_not_expected_sessions():
    from datetime import date
    from nse_data import _expected_nse_fo_sessions

    sessions = _expected_nse_fo_sessions(date(2024, 1, 19), date(2024, 1, 23))
    assert date(2024, 1, 22) not in sessions
    sessions = _expected_nse_fo_sessions(date(2024, 5, 17), date(2024, 5, 21))
    assert date(2024, 5, 20) not in sessions
    sessions = _expected_nse_fo_sessions(date(2024, 11, 19), date(2024, 11, 21))
    assert date(2024, 11, 20) not in sessions


def test_verified_2026_municipal_election_holiday_is_not_expected_session():
    from datetime import date
    from nse_data import _expected_nse_fo_sessions

    sessions = _expected_nse_fo_sessions(date(2026, 1, 14), date(2026, 1, 16))
    assert date(2026, 1, 15) not in sessions


def test_december_2023_dates_remain_expected_trading_sessions():
    from datetime import date
    from nse_data import _expected_nse_fo_sessions

    sessions = _expected_nse_fo_sessions(date(2023, 12, 27), date(2024, 1, 2))
    assert date(2023, 12, 28) in sessions
    assert date(2023, 12, 29) in sessions


def test_roll_gap_uses_latest_prior_overlap_when_previous_session_leg_missing():
    import pandas as pd
    from nse_data import _find_roll_gap

    contracts = pd.DataFrame({
        "Symbol": ["ABC", "ABC"],
        "TradeDate": pd.to_datetime(["2026-12-22", "2026-12-22"]),
        "ExpiryDate": pd.to_datetime(["2026-12-31", "2027-01-28"]),
        "Close": [100.0, 102.5],
    })
    result = _find_roll_gap(
        contracts, "ABC", pd.Timestamp("2026-12-31"),
        pd.Timestamp("2027-01-28"), pd.Timestamp("2026-12-24"),
        max_lookback_days=7,
    )
    assert result is not None
    gap, overlap_date = result
    assert gap == 2.5
    assert overlap_date == pd.Timestamp("2026-12-22")


def test_roll_gap_never_uses_future_overlap_or_unverified_prices():
    import pandas as pd
    from nse_data import _find_roll_gap

    contracts = pd.DataFrame({
        "Symbol": ["ABC", "ABC"],
        "TradeDate": pd.to_datetime(["2026-12-25", "2026-12-25"]),
        "ExpiryDate": pd.to_datetime(["2026-12-31", "2027-01-28"]),
        "Close": [100.0, 102.5],
    })
    result = _find_roll_gap(
        contracts, "ABC", pd.Timestamp("2026-12-31"),
        pd.Timestamp("2027-01-28"), pd.Timestamp("2026-12-24"),
        max_lookback_days=7,
    )
    assert result is None

 
def test_truncate_before_unsafe_roll_keeps_only_contiguous_post_roll_segment():
    import pandas as pd
    from nse_data import _truncate_before_unsafe_roll

    selected = pd.DataFrame({
        "Symbol": ["ABC", "ABC", "ABC", "XYZ", "XYZ"],
        "TradeDate": pd.to_datetime([
            "2026-12-21", "2026-12-22", "2026-12-23",
            "2026-12-21", "2026-12-22",
        ]),
        "AdjustedClose": [100.0, 101.0, 102.0, 50.0, 51.0],
    })
    result = _truncate_before_unsafe_roll(
        selected, {"ABC": pd.Timestamp("2026-12-22")}
    )
    assert result.loc[result["Symbol"] == "ABC", "TradeDate"].tolist() == [
        pd.Timestamp("2026-12-22"), pd.Timestamp("2026-12-23")
    ]
    assert result.loc[result["Symbol"] == "XYZ", "TradeDate"].tolist() == [
        pd.Timestamp("2026-12-21"), pd.Timestamp("2026-12-22")
    ]


def test_truncate_before_unsafe_roll_uses_latest_unresolved_roll():
    import pandas as pd
    from nse_data import _truncate_before_unsafe_roll

    selected = pd.DataFrame({
        "Symbol": ["ABC"] * 4,
        "TradeDate": pd.to_datetime([
            "2026-12-18", "2026-12-19", "2026-12-22", "2026-12-23"
        ]),
    })
    result = _truncate_before_unsafe_roll(
        selected, {"ABC": pd.Timestamp("2026-12-22")}
    )
    assert result["TradeDate"].tolist() == [
        pd.Timestamp("2026-12-22"), pd.Timestamp("2026-12-23")
    ]

def test_nse_end_date_uses_previous_day_before_bhavcopy_cutoff():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from nse_data import _latest_completed_nse_trade_date

    ist = ZoneInfo("Asia/Kolkata")
    assert _latest_completed_nse_trade_date(
        datetime(2026, 12, 28, 0, 5, tzinfo=ist)
    ) == date(2026, 12, 27)
    assert _latest_completed_nse_trade_date(
        datetime(2026, 12, 28, 15, 30, tzinfo=ist)
    ) == date(2026, 12, 27)


def test_nse_end_date_uses_today_after_bhavcopy_cutoff():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from nse_data import _latest_completed_nse_trade_date

    ist = ZoneInfo("Asia/Kolkata")
    assert _latest_completed_nse_trade_date(
        datetime(2026, 12, 28, 18, 30, tzinfo=ist)
    ) == date(2026, 12, 28)

