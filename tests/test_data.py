"""Data tests. Run from the project root after prepare_data.py:  python3 -m unittest discover -s tests -v"""
import json
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from prepare_data import percentile_weeks, tidy_name  # noqa: E402

P = ROOT / 'data' / 'processed'


class TestAgainstNHSPublishedFigures(unittest.TestCase):
    """The pipeline recalculates every figure from the weekly counts; NHS England's own columns are the check."""

    @classmethod
    def setUpClass(cls):
        cls.meta = json.loads((ROOT / 'data' / 'quality' / 'validation.json').read_text())
        checks = cls.meta['checks']
        cls.meta = {'checks': {k: checks[k] for k in ('waiting', 'admitted', 'non_admitted')}}

    def test_band_counts_add_up_to_nhs_totals(self):
        for pathway, c in self.meta['checks'].items():
            self.assertEqual(c['band_sum_matches_nhs_total'], c['rows'], pathway)

    def test_pct_within_18_weeks_matches_nhs(self):
        for pathway, c in self.meta['checks'].items():
            self.assertEqual(c['pct_within_18_matches_nhs'], c['pct_within_18_compared'], pathway)

    def test_medians_match_nhs(self):
        for pathway, c in self.meta['checks'].items():
            self.assertLess(c['median_max_abs_diff_weeks'], 0.01, pathway)

    def test_trust_total_row_equals_sum_of_specialties(self):
        for pathway, c in self.meta['checks'].items():
            self.assertEqual(c['total_row_equals_sum_of_specialties'], c['trusts'], pathway)

    def test_every_trust_has_a_region(self):
        for pathway, c in self.meta['checks'].items():
            self.assertEqual(c['unmapped_regions'], 0, pathway)


class TestFilesAgree(unittest.TestCase):
    """The three NHS England files are published separately; they must agree with each other."""

    @classmethod
    def setUpClass(cls):
        checks = json.loads((ROOT / 'data' / 'quality' / 'validation.json').read_text())['checks']
        cls.np, cls.ts = checks['new_periods'], checks['timeseries']

    def test_referrals_reconcile_with_national_timeseries(self):
        self.assertEqual(self.np['trust_plus_independent_referrals'], self.np['timeseries_reported_referrals_same_month'])

    def test_every_trust_appears_in_both_files(self):
        self.assertEqual(self.np['trusts_matching_waiting_file'], self.np['trusts'])

    def test_referral_totals_equal_sum_of_specialties(self):
        self.assertEqual(self.np['total_row_equals_sum_of_specialties'], self.np['trusts'])

    def test_timeseries_has_no_missing_months(self):
        self.assertEqual(self.ts['missing_months'], 0)

    def test_monthly_flows_balance(self):
        # Referred in = treated + other removals + change in list size, every month (rounding tolerance).
        ts = pd.read_csv(P / 'england_timeseries.csv')
        gap = (ts.new_referrals - ts.treated - ts.other_removals - ts.list_change).dropna()
        self.assertGreater(len(gap), 100)
        self.assertLessEqual(gap.abs().max(), 5)

    def test_series_break_kept_not_dropped(self):
        self.assertIn('2024-02-01', self.ts['series_breaks'])        # the '* Feb-24' row


class TestNoDoubleCounting(unittest.TestCase):
    def setUp(self):
        self.ts = pd.read_csv(P / 'trust_specialty_waiting.csv', dtype={'specialty_code': str})
        self.trust = pd.read_csv(P / 'trust_waiting.csv')
        self.eng = pd.read_csv(P / 'england_summary.csv').iloc[0]

    def test_specialty_table_excludes_total_rows(self):
        self.assertNotIn('999', set(self.ts.specialty_code))

    def test_england_total_reconciles_three_ways(self):
        self.assertEqual(self.ts.patients.sum(), self.trust.patients.sum())
        self.assertEqual(self.trust.patients.sum(), self.eng.patients_waiting)

    def test_distribution_matches_trust_specialty_totals(self):
        dist = pd.read_csv(P / 'trust_specialty_wait_distribution.csv', usecols=['patients'])
        self.assertEqual(dist.patients.sum(), self.ts.patients.sum())

    def test_regions_sum_to_england(self):
        reg = pd.read_csv(P / 'region_waiting.csv')
        self.assertEqual(reg.patients.sum(), self.eng.patients_waiting)


class TestValues(unittest.TestCase):
    def setUp(self):
        self.ts = pd.read_csv(P / 'trust_specialty_waiting.csv')

    def test_within_plus_over_18_equals_patients(self):
        self.assertTrue((self.ts.within_18_weeks + self.ts.over_18_weeks == self.ts.patients).all())

    def test_percentages_between_0_and_1(self):
        pct = self.ts.pct_within_18_weeks.dropna()
        self.assertTrue(pct.between(0, 1).all())

    def test_long_wait_counts_are_nested(self):
        t = self.ts
        self.assertTrue(((t.over_18_weeks >= t.over_52_weeks) & (t.over_52_weeks >= t.over_65_weeks) &
                         (t.over_65_weeks >= t.over_78_weeks) & (t.over_78_weeks >= t.over_104_weeks)).all())

    def test_ranking_excludes_small_lists(self):
        trust = pd.read_csv(P / 'trust_waiting.csv')
        self.assertTrue(trust.loc[~trust.included_in_ranking, 'rank_pct_within_18'].isna().all())
        self.assertTrue((trust.loc[trust.included_in_ranking, 'patients'] >= 1000).all())


class TestFunctions(unittest.TestCase):
    def test_percentile_interpolates_inside_band(self):
        counts, lowers = np.array([10, 10, 0]), np.array([0, 1, 2])
        self.assertAlmostEqual(percentile_weeks(counts, lowers, 0.5), 1.0)      # exactly the end of the first band
        self.assertAlmostEqual(percentile_weeks(counts, lowers, 0.75), 1.5)     # halfway through the second band

    def test_percentile_handles_empty_and_open_band(self):
        self.assertTrue(np.isnan(percentile_weeks(np.array([0, 0]), np.array([0, 1]), 0.5)))
        self.assertEqual(percentile_weeks(np.array([1, 99]), np.array([0, 104]), 0.5), 104.0)

    def test_trust_names_are_tidied(self):
        self.assertEqual(tidy_name("ASHFORD AND ST PETER'S HOSPITALS NHS FOUNDATION TRUST"),
                         "Ashford and St Peter's Hospitals NHS Foundation Trust")
        self.assertEqual(tidy_name('ISLE OF WIGHT NHS TRUST'), 'Isle of Wight NHS Trust')


if __name__ == '__main__':
    unittest.main()
