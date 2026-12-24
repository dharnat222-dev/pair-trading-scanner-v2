from datetime import date

import pandas as pd
import pytest

from futures_validation import (
    IncompleteFuturesDataError,
    expected_daily_dates,
    retry_incomplete_chunk,
    validate_contract_identity,
    validate_coverage,
    validate_rollover_overlap,
)


def test_expected_sessions_exclude_weekends_and_supplied_exchange_holidays():
    sessions = expected_daily_dates(
        date(2024, 1, 1),
        date(2024, 1, 7),
        holidays=[date(2024, 1, 2)],
    )

    assert sessions == [
        date(2024, 1, 1),
        date(2024, 1, 3),
        date(2024, 1, 4),
        date(2024, 1, 5),
    ]


def test_incomplete_chunk_is_retried_until_all_expected_sessions_are_present():
    expected = [date(2024, 1, 1), date(2024, 1, 2), date(2024, 1, 3)]
    responses = iter([
        [date(2024, 1, 1), date(2024, 1, 3)],
        expected,
    ])
    calls = []

    result = retry_incomplete_chunk(
        lambda: calls.append(True) or next(responses),
        expected,
        attempts=2,
    )

    assert result == expected
    assert len(calls) == 2


def test_incomplete_chunk_fails_closed_after_retries():
    expected = [date(2024, 1, 1), date(2024, 1, 2)]

    with pytest.raises(IncompleteFuturesDataError, match="remained incomplete"):
        retry_incomplete_chunk(lambda: [date(2024, 1, 1)], expected, attempts=2)


def test_contract_identity_requires_nfo_futstk_underlying_symbol_and_valid_expiry():
    contract = {
        "symbol": "RELIANCE26JANFUT",
        "token": "123",
        "underlying": "RELIANCE",
        "expiry": "2026-01-29",
        "exchange": "NFO",
        "instrumenttype": "FUTSTK",
    }

    assert validate_contract_identity(contract, "RELIANCE", "2025-12-01")
    assert not validate_contract_identity(
        {**contract, "exchange": "NSE"}, "RELIANCE"
    )
    assert not validate_contract_identity(
        {**contract, "instrumenttype": "OPTSTK"}, "RELIANCE"
    )
    assert not validate_contract_identity(
        {**contract, "underlying": "TCS"}, "RELIANCE"
    )
    assert not validate_contract_identity(
        {**contract, "expiry": "2026-02-26"}, "RELIANCE"
    )
    assert not validate_contract_identity(
        contract, "RELIANCE", "2026-02-01"
    )


def test_coverage_reports_missing_internal_session_and_honors_holidays():
    observed = pd.to_datetime(["2024-01-01", "2024-01-03", "2024-01-04"])

    assert validate_coverage(
        observed,
        "2024-01-01",
        "2024-01-04",
        holidays=["2024-01-02"],
    ) == []
    assert validate_coverage(
        observed,
        "2024-01-01",
        "2024-01-04",
    ) == [date(2024, 1, 2)]


def test_rollover_requires_overlap_and_rejects_large_basis():
    with pytest.raises(IncompleteFuturesDataError, match="no rollover overlap"):
        validate_rollover_overlap(
            {date(2024, 1, 1): 100.0},
            {date(2024, 1, 2): 101.0},
        )
    with pytest.raises(IncompleteFuturesDataError, match="exceeds"):
        validate_rollover_overlap(
            {date(2024, 1, 2): 100.0},
            {date(2024, 1, 2): 120.0},
        )

    day, factor = validate_rollover_overlap(
        {date(2024, 1, 2): 100.0},
        {date(2024, 1, 2): 102.0},
    )
    assert day == date(2024, 1, 2)
    assert factor == pytest.approx(1.02)


def test_backtest_rejects_unverified_data(monkeypatch):
    import backtest

    class FakeAngelAPI:
        def get_historical_data(self, *args, **kwargs):
            return pd.DataFrame(
                {"close": [100.0], "volume": [1.0]},
                index=pd.to_datetime(["2024-01-01"]),
            )

    monkeypatch.setattr(backtest, "AngelAPI", FakeAngelAPI)

    with pytest.raises(IncompleteFuturesDataError, match="unverified"):
        backtest.fetch_historical_data(
            ["RELIANCE"], "2024-01-01", "2024-01-01"
        )


def test_backtest_accepts_only_complete_verified_futures_history(monkeypatch):
    import backtest

    class FakeAngelAPI:
        def get_historical_data(self, symbol, **kwargs):
            history = pd.DataFrame(
                {
                    "close": [100.0, 101.0, 102.0],
                    "volume": [10.0, 11.0, 12.0],
                },
                index=pd.to_datetime(
                    ["2024-01-01", "2024-01-02", "2024-01-03"]
                ),
            )
            history.attrs.update({
                "verified": True,
                "source": "angel-one",
                "exchange": "NFO",
                "instrumenttype": "FUTSTK",
                "underlying": symbol,
                "start_date": "2024-01-01",
                "end_date": "2024-01-03",
                "trading_holidays": [],
                "contracts": [{
                    "symbol": "RELIANCE24JANFUT",
                    "token": "123",
                    "expiry": "2024-01-25",
                    "underlying": "RELIANCE",
                    "exchange": "NFO",
                    "instrumenttype": "FUTSTK",
                }],
            })
            return history

    monkeypatch.setattr(backtest, "AngelAPI", FakeAngelAPI)
    close, volume = backtest.fetch_historical_data(
        ["RELIANCE"], "2024-01-01", "2024-01-03"
    )

    assert close["RELIANCE"].tolist() == [100.0, 101.0, 102.0]
    assert volume["RELIANCE"].tolist() == [10.0, 11.0, 12.0]


def test_historical_api_retries_incomplete_contract_chunk_and_stitches_rollover(
    monkeypatch, tmp_path
):
    import json

    import angel_api

    older = {
        "symbol": "RELIANCE24JANFUT",
        "token": "101",
        "underlying": "RELIANCE",
        "expiry": "2024-01-25",
        "exchange": "NFO",
        "instrumenttype": "FUTSTK",
    }
    newer = {
        "symbol": "RELIANCE24FEBFUT",
        "token": "102",
        "underlying": "RELIANCE",
        "expiry": "2024-02-29",
        "exchange": "NFO",
        "instrumenttype": "FUTSTK",
    }
    archive = tmp_path / "futures_contract_history.json"
    archive.write_text(json.dumps([older, newer]))
    monkeypatch.setattr(angel_api, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(angel_api, "FUTURES_CONTRACT_ARCHIVE", str(archive))

    api = object.__new__(angel_api.AngelAPI)
    api.futures_contract_history = {}
    api.futures_token_map = {
        older["symbol"]: older,
        newer["symbol"]: newer,
    }
    calls = {"101": 0, "102": 0}

    def fake_fetch(params, _symbol):
        token = params["symboltoken"]
        calls[token] += 1
        start = pd.Timestamp(params["fromdate"][:10]).date()
        end = pd.Timestamp(params["todate"][:10]).date()
        expiry = pd.Timestamp(
            older["expiry"] if token == "101" else newer["expiry"]
        ).date()
        day = max(start, date(2024, 1, 1))
        last = min(end, expiry)
        rows = []
        while day <= last:
            if day.weekday() < 5 and not (
                token == "101"
                and calls[token] == 1
                and day == date(2024, 1, 8)
            ):
                close = 100.0 if token == "101" else 102.0
                rows.append({
                    "open": close,
                    "high": close,
                    "low": close,
                    "close": close,
                    "volume": 10.0,
                })
            day = date.fromordinal(day.toordinal() + 1)
        frame = pd.DataFrame(rows)
        frame.index = pd.to_datetime([
            day for day in pd.date_range(start, last, freq="B")
            if not (
                token == "101"
                and calls[token] == 1
                and day.date() == date(2024, 1, 8)
            )
        ])
        return frame

    monkeypatch.setattr(api, "_fetch_candle_data", fake_fetch)
    history = api.get_historical_data(
        "RELIANCE",
        start_date="2024-01-01",
        end_date="2024-02-01",
    )

    assert history.attrs["verified"] is True
    assert history.attrs["exchange"] == "NFO"
    assert len(history) == len(expected_daily_dates("2024-01-01", "2024-02-01"))
    assert calls["101"] >= 2
    assert history.loc["2024-01-12", "close"] == pytest.approx(102.0)
