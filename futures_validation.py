"""Validation helpers for daily NFO stock-futures history."""

from datetime import date, datetime, timedelta


class IncompleteFuturesDataError(ValueError):
    """Raised when futures history cannot be proven complete and continuous."""


def normalize_underlying(value):
    return str(value or "").replace(".NS", "").replace("-EQ", "").strip().upper()


def as_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.fromisoformat(str(value)[:10]).date()


def expected_daily_dates(start_date, end_date, holidays=()):
    """Return weekday sessions, excluding an optional exchange holiday set."""
    start = as_date(start_date)
    end = as_date(end_date)
    if end < start:
        raise ValueError("end_date must not be earlier than start_date")
    holiday_dates = {as_date(day) for day in holidays}
    result = []
    day = start
    while day <= end:
        if day.weekday() < 5 and day not in holiday_dates:
            result.append(day)
        day += timedelta(days=1)
    return result


def missing_dates(observed_dates, expected_dates):
    observed = {as_date(day) for day in observed_dates}
    return sorted({as_date(day) for day in expected_dates} - observed)


def retry_incomplete_chunk(fetch, expected_dates, attempts=3):
    """Retry a successful but incomplete chunk, returning only complete data."""
    last_missing = []
    for _ in range(attempts):
        result = fetch()
        if result is None:
            last_missing = list(expected_dates)
            continue
        result_index = getattr(result, "index", None)
        observed = result_index if result_index is not None and not callable(
            result_index
        ) else result
        last_missing = missing_dates(observed, expected_dates)
        if not last_missing:
            return result
    missing = ", ".join(day.isoformat() for day in last_missing[:10])
    suffix = "..." if len(last_missing) > 10 else ""
    raise IncompleteFuturesDataError(
        f"Historical chunk remained incomplete after {attempts} attempts; "
        f"missing dates: {missing}{suffix}"
    )


def validate_contract_identity(contract, underlying, as_of_date=None):
    """Require a genuine NFO FUTSTK for this underlying and a valid expiry."""
    symbol = str(contract.get("symbol", "")).strip().upper()
    token = str(contract.get("token", "")).strip()
    contract_underlying = normalize_underlying(contract.get("underlying"))
    expected_underlying = normalize_underlying(underlying)
    exchange = str(contract.get("exchange", "")).strip().upper()
    instrument_type = str(contract.get("instrumenttype", "")).strip().upper()
    try:
        expiry = as_date(contract.get("expiry"))
    except (TypeError, ValueError):
        return False

    expiry_code = expiry.strftime("%y%b").upper()
    contract_code = symbol[len(expected_underlying):]
    if (
        exchange != "NFO"
        or instrument_type != "FUTSTK"
        or not expected_underlying
        or not token
        or not symbol
        or contract_underlying != expected_underlying
        or not symbol.startswith(expected_underlying)
        or not contract_code.endswith("FUT")
        or expiry_code not in contract_code
    ):
        return False

    return as_of_date is None or expiry >= as_date(as_of_date)


def validate_coverage(observed_dates, start_date, end_date, holidays=()):
    """Return missing daily sessions across the requested inclusive range."""
    expected = expected_daily_dates(start_date, end_date, holidays)
    observed = {as_date(day) for day in observed_dates}
    return missing_dates(observed, expected)


def validate_rollover_overlap(older, newer, max_basis_pct=15.0):
    """Require an overlapping session and a plausible FUTSTK price basis."""
    overlap = sorted(set(older) & set(newer))
    if not overlap:
        raise IncompleteFuturesDataError(
            "Adjacent futures contracts have no rollover overlap"
        )
    day = overlap[-1]
    old_close = float(older[day])
    new_close = float(newer[day])
    if old_close <= 0 or new_close <= 0:
        raise IncompleteFuturesDataError(
            f"Invalid rollover close on {as_date(day).isoformat()}"
        )
    basis_pct = abs(new_close - old_close) / old_close * 100
    if basis_pct > max_basis_pct:
        raise IncompleteFuturesDataError(
            f"Rollover basis {basis_pct:.2f}% exceeds "
            f"{max_basis_pct:.2f}% on {as_date(day).isoformat()}"
        )
    return day, new_close / old_close
