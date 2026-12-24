# pair-trading-scanner-v2

## Verified futures history

Backtests use only Angel One `NFO` `FUTSTK` candles. The scrip-master
contract archive is stored in `cache/futures_contract_history.json` and is
built prospectively as valid contracts are observed. A requested historical
range is rejected unless archived contract tokens provide complete coverage
and validated rollover overlap; a fresh installation cannot reconstruct
expired contract tokens that were never archived.

To exclude exchange holidays from daily-session coverage checks, maintain
`cache/nfo_trading_holidays.json` as a JSON array of ISO dates (for example,
`["2026-01-26", "2026-03-03"]`). Without this file, every weekday is treated
as an expected trading session, so unlisted market holidays fail validation
rather than being silently accepted as gaps.
