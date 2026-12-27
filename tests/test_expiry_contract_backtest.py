import unittest
import numpy as np
import pandas as pd
import statsmodels.api as sm

from expiry_contract_backtest import (\n    _scanner_residual_zscore,\n    _scanner_residual_zscore_series,\n)


class ScannerResidualZScoreTests(unittest.TestCase):
    def test_matches_pair_analyzer_ols_residual_definition(self):
        rng = np.random.default_rng(20261227)
        x = np.linspace(100.0, 180.0, 95) + rng.normal(0, 1.0, 95)
        noise = rng.normal(0, 0.8, 95)
        y = 12.0 + 1.08 * x + noise
        frame = pd.DataFrame({"AAA": x, "BBB": y})

        actual = _scanner_residual_zscore(frame, "AAA", "BBB", 30)

        design = sm.add_constant(x)
        residuals = sm.OLS(y, design).fit().resid
        reference = residuals[-31:-1]
        expected = (residuals[-1] - np.mean(reference)) / np.std(reference)
        self.assertAlmostEqual(actual, float(expected), places=10)

    def test_vectorized_walk_forward_series_matches_statsmodels_each_day(self):
        rng = np.random.default_rng(991)
        x = np.linspace(70.0, 150.0, 110) + rng.normal(0, 0.7, 110)
        y = 9.0 + 1.12 * x + rng.normal(0, 0.9, 110)
        frame = pd.DataFrame({"AAA": x, "BBB": y})
        actual = _scanner_residual_zscore_series(frame, "AAA", "BBB", 30)

        for end in range(59, len(frame)):
            history = frame.iloc[:end + 1]
            residuals = sm.OLS(
                history["BBB"].to_numpy(),
                sm.add_constant(history["AAA"].to_numpy())
            ).fit().resid
            reference = residuals[-31:-1]
            expected = (residuals[-1] - np.mean(reference)) / np.std(reference)
            self.assertAlmostEqual(float(actual.iloc[end]), float(expected), places=8)

    def test_future_rows_do_not_change_historical_signal(self):
        rng = np.random.default_rng(77)
        x = np.linspace(50.0, 100.0, 90) + rng.normal(0, 0.4, 90)
        y = 5.0 + 0.95 * x + rng.normal(0, 0.5, 90)
        history = pd.DataFrame({"AAA": x[:75], "BBB": y[:75]})
        full = pd.DataFrame({"AAA": x, "BBB": y})

        past_value = _scanner_residual_zscore(history, "AAA", "BBB", 30)
        truncated_full_value = _scanner_residual_zscore(full.iloc[:75], "AAA", "BBB", 30)
        self.assertAlmostEqual(past_value, truncated_full_value, places=12)

    def test_rejects_insufficient_history(self):
        frame = pd.DataFrame({"AAA": np.arange(59.0), "BBB": np.arange(59.0) * 1.1})
        self.assertIsNone(_scanner_residual_zscore(frame, "AAA", "BBB", 30))

    def test_handles_missing_rows_like_pair_analyzer(self):
        x = np.linspace(100.0, 170.0, 85)
        y = 7.0 + 1.1 * x + np.sin(np.arange(85)) * 0.5
        frame = pd.DataFrame({"AAA": x, "BBB": y})
        frame.loc[[4, 12, 21], "AAA"] = np.nan
        frame.loc[[8, 18], "BBB"] = np.nan
        self.assertIsNotNone(_scanner_residual_zscore(frame, "AAA", "BBB", 30))


if __name__ == "__main__":
    unittest.main()
