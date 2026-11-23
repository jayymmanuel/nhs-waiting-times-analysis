"""Prepare NHS England RTT waiting times for Tableau.

Inputs (data/raw/, as downloaded from NHS England's RTT data page, renamed):
  rtt_trust_<yyyy-mm>.xls                    "Waiting Times by Hospital Trust" workbook
  rtt_overview_timeseries_<yyyy-mm>.xlsx     "RTT Overview Timeseries Including Estimates for Missing Trusts"
  rtt_new_periods_provider_<yyyy-mm>.xlsx    "New Periods Provider"
Output: data/processed/*.csv              tidy tables for Tableau
        data/quality/validation.json      checks against NHS England's own published figures

Run from the project root:  python3 src/prepare_data.py
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data' / 'raw'
OUT = ROOT / 'data' / 'processed'
QA = ROOT / 'data' / 'quality'
OUT.mkdir(parents=True, exist_ok=True)
QA.mkdir(parents=True, exist_ok=True)

# NHS England region codes used in the "Provider SHA Code" column.
REGIONS = {'Y56': 'London', 'Y58': 'South West', 'Y59': 'South East', 'Y60': 'Midlands',
           'Y61': 'East of England', 'Y62': 'North West', 'Y63': 'North East and Yorkshire'}
STANDARD_18_WEEKS = 0.92          # NHS constitutional standard: 92% of patients waiting under 18 weeks
MIN_PATIENTS_FOR_MEDIAN = 20      # NHS England suppresses medians for groups smaller than this
MIN_LIST_FOR_RANKING = 1000       # community and mental health trusts with tiny lists would top any % ranking
SHEETS = {'IncompProv': 'waiting', 'AdmProv': 'admitted', 'NonAdmProv': 'non_admitted'}

# Words kept lower case or as acronyms when converting trust names from UPPER CASE.
SMALL_WORDS = {'and', 'of', 'the', 'for', 'in', 'on', 'at', 'by'}
ACRONYMS = {'NHS', 'UCLH', 'ENT', 'UK', 'ICB', 'II'}


def tidy_name(name: str) -> str:
    """'BARTS HEALTH NHS TRUST' -> 'Barts Health NHS Trust'; "ALDER HEY CHILDREN'S" -> "Alder Hey Children's"."""
    words = []
    for i, w in enumerate(str(name).strip().split()):
        if w.upper() in ACRONYMS:
            words.append(w.upper())
        elif i > 0 and w.lower() in SMALL_WORDS:
            words.append(w.lower())
        else:
            words.append('-'.join(p[:1].upper() + p[1:].lower() for p in w.split('-')))
    return ' '.join(words)


def find_file(pattern: str, description: str) -> Path:
    """Newest file matching the pattern (names end in yyyy-mm, so alphabetical order is date order)."""
    files = sorted(RAW.glob(pattern))
    if not files:
        sys.exit(f'Missing {pattern} in {RAW}. Download "{description}" from NHS England\'s RTT data page.')
    return files[-1]


# ----------------------------------------------------------------------------------------- time series
# Column positions in the "Full Time Series" sheet, with the sub-header text each must carry. Checking the
# headers means a layout change by NHS England stops the pipeline instead of silently reading wrong columns.
# Series "with estimates for missing data" are used wherever offered: they are NHS England's headline figures.
TS_COLUMNS = {
    3: ('median_weeks', 'Median wait (weeks)'),
    4: ('p92_weeks', '92nd percentile (weeks)'),
    8: ('pct_within_18_weeks', '% within 18 weeks with estimates for missing data'),
    10: ('over_18_weeks', 'No. > 18 weeks with estimates for missing data'),
    12: ('over_52_weeks', 'No. > 52 weeks with estimates for missing data'),
    16: ('over_65_weeks', 'No. > 65 weeks with estimates for missing data'),
    18: ('over_78_weeks', 'No. > 78 weeks with estimates for missing data'),
    20: ('over_104_weeks', 'No. > 104 weeks with estimates for missing data'),
    21: ('patients_waiting_reported', 'Total waiting (mil)'),
    22: ('patients_waiting', 'Total waiting (mil) with estimates for missing data'),
    37: ('new_referrals_reported', 'No. of new RTT periods'),
    38: ('new_referrals', 'No. of new RTT periods with estimates for missing data'),
    41: ('treated', 'Total completed pathways with estimates'),
    43: ('other_removals', 'Total unreported completed pathways and removals with estimates'),
}


def parse_month(v):
    """Month cells are dates, except where NHS England marks a series break with an asterisk: '* Feb-24'."""
    if hasattr(v, 'year'):
        return pd.Timestamp(v), False
    if isinstance(v, str) and re.fullmatch(r'\*?\s*[A-Z][a-z]{2}-\d{2}', v.strip()):
        return pd.to_datetime(v.replace('*', '').strip(), format='%b-%y'), '*' in v
    return pd.NaT, False


def build_timeseries(path: Path):
    d = pd.read_excel(path, header=None)
    header_row = d.index[d[1].astype(str).str.strip() == 'Year'][0]
    sub = d.iloc[header_row + 1]
    for col, (_, label) in TS_COLUMNS.items():
        if str(sub[col]).strip() != label:
            sys.exit(f'Timeseries layout changed: column {col} is "{sub[col]}", expected "{label}"')
    body = d.iloc[header_row + 2:].copy()
    parsed = body[2].map(parse_month)
    body['month'] = parsed.map(lambda t: t[0])
    body['series_break'] = parsed.map(lambda t: t[1])
    body['financial_year'] = body[1].where(body[1].astype(str).str.fullmatch(r'\d{4}/\d{2}')).ffill()
    body = body[body.month.notna()]
    ts = pd.DataFrame({'month': body.month.dt.date, 'financial_year': body.financial_year,
                       'series_break': body.series_break})
    for col, (name, _) in TS_COLUMNS.items():
        ts[name] = pd.to_numeric(body[col], errors='coerce').values           # '-' (not collected yet) becomes NaN
    ts = ts[ts.patients_waiting.notna()].reset_index(drop=True)                         # drop future, empty months
    # Counts "with estimates" are modelled, so they carry fractions of a patient. Round to whole patients.
    counts = [n for n, _ in TS_COLUMNS.values() if n not in ('median_weeks', 'p92_weeks', 'pct_within_18_weeks')]
    ts[counts] = ts[counts].round().astype('Int64')
    ts['standard'] = STANDARD_18_WEEKS
    # Patients join the list by referral and leave by treatment OR by other removals (no longer needed, treated
    # elsewhere, validated off the list). NHS England derives the third flow, so: change = in - treated - removed.
    ts['list_change'] = ts.patients_waiting.diff().astype('Int64')
    return ts


def timeline_events(ts: pd.DataFrame) -> pd.DataFrame:
    """Annotations for the trend chart: three derived from the data, three from NHS England's own notes."""
    met = ts[ts.pct_within_18_weeks >= STANDARD_18_WEEKS]
    peak = ts.loc[ts.patients_waiting.idxmax()]
    low = ts.loc[ts.patients_waiting.idxmin()]
    events = [
        (met.month.max(), f'Last month the 92% standard was met ({met.pct_within_18_weeks.iloc[-1]:.1%})', 'data'),
        (peak.month, f'Waiting list peaks at {peak.patients_waiting / 1e6:.2f} million', 'data'),
        (low.month, f'Lowest waiting list: {low.patients_waiting / 1e6:.2f} million', 'data'),
        (pd.Timestamp('2020-03-01').date(), 'COVID-19: first national lockdown', 'context'),
        (pd.Timestamp('2021-04-01').date(), 'Data return extended to 104+ week bands', 'NHS note'),
    ]
    for m in ts.loc[ts.series_break, 'month']:
        events.append((m, 'Community services removed from RTT data (series break)', 'NHS note'))
    return pd.DataFrame(events, columns=['month', 'event', 'source']).sort_values('month')


# ------------------------------------------------------------------------------------------ new referrals
def build_new_periods(path: Path) -> dict:
    out = {}
    for sheet, key in (('Provider', 'trust'), ('IS Provider', 'independent')):
        d = pd.read_excel(path, sheet_name=sheet, header=None)
        header_row = d.index[d[1].astype(str).str.strip() == 'Region Code'][0]
        df = pd.read_excel(path, sheet_name=sheet, header=header_row).dropna(axis=1, how='all')
        df.columns = ['region_code', 'trust_code', 'trust_name_raw', 'tf_code', 'specialty_raw', 'new_referrals']
        df = df[df.trust_code.notna()]
        df['specialty_code'] = df.tf_code.astype(str).str.replace('C_', '', regex=False)
        df['new_referrals'] = pd.to_numeric(df.new_referrals, errors='coerce').fillna(0).astype(int)
        out[key] = df
    return out


def week_bands(columns):
    """Map 'Gt 17 To 18 Weeks SUM' -> (17, 18) and 'Gt 104 Weeks SUM' -> (104, None). Ignores summary columns."""
    bands = {}
    for c in columns:
        m = re.fullmatch(r'Gt (\d+) To (\d+) Weeks SUM', str(c))
        if m and not (m.group(1) == '00' and m.group(2) == '18'):          # 'Gt 00 To 18' is a summary column
            bands[c] = (int(m.group(1)), int(m.group(2)))
        elif re.fullmatch(r'Gt 104 Weeks SUM', str(c)):
            bands[c] = (104, None)
    return dict(sorted(bands.items(), key=lambda kv: kv[1][0]))


def percentile_weeks(counts: np.ndarray, lowers: np.ndarray, p: float) -> float:
    """Waiting time (weeks) below which a share p of patients fall, by linear interpolation inside the week band.
    This is NHS England's published method. Returns NaN if there are no patients, and 104 if the percentile
    falls in the open-ended 104+ band (its upper edge is unknown)."""
    total = counts.sum()
    if total == 0:
        return np.nan
    target = p * total
    cum = np.cumsum(counts)
    i = int(np.searchsorted(cum, target))                 # first band where the running total reaches the target
    if lowers[i] >= 104:
        return 104.0
    before = cum[i - 1] if i > 0 else 0
    return float(lowers[i] + (target - before) / counts[i])


def load_sheet(path: Path, sheet: str) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name=sheet, header=0)
    code_col = next(c for c in df.columns if str(c).endswith('TreatmentFunctionCode'))
    df = df.rename(columns={code_col: 'tf_code', 'Provider SHA Code': 'region_code', 'Provider Org Code': 'trust_code',
                            'Provider Org Name': 'trust_name_raw', 'Treatment Functions Description': 'specialty_raw'})
    # Drop blank padding rows and the England rows (their formulas have no saved values in the download).
    df = df[df.trust_code.notna() & (df.trust_code != 'ENG')].copy()
    return df


def build(path: Path):
    period = pd.read_excel(path, sheet_name='Parameters', header=None)
    month, year = period.iloc[2, 2], int(period.iloc[3, 2])
    published = str(period.iloc[1, 2])
    period_label = f'{month} {year}'
    period_date = pd.Timestamp(f'1 {month} {year}').date().isoformat()

    checks, summaries, bands_long = {}, [], []
    for sheet, pathway in SHEETS.items():
        df = load_sheet(path, sheet)
        bands = week_bands(df.columns)
        cols, lowers = list(bands), np.array([b[0] for b in bands.values()])
        counts = df[cols].apply(pd.to_numeric, errors='coerce')
        nulls = int(counts.isna().sum().sum())
        counts = counts.fillna(0)

        out = pd.DataFrame({
            'period': period_label, 'period_date': period_date, 'pathway': pathway,
            'region_code': df.region_code.values, 'region': df.region_code.map(REGIONS).values,
            'trust_code': df.trust_code.values, 'trust_name': df.trust_name_raw.map(tidy_name).values,
            'specialty_code': df.tf_code.str.replace('C_', '', regex=False).values,
            'specialty': df.specialty_raw.str.replace(r' Service$', '', regex=True).str.replace(' - ', ': ', regex=False).values,
        })
        mat = counts.to_numpy()
        out['patients'] = mat.sum(axis=1).astype(int)
        out['within_18_weeks'] = mat[:, lowers < 18].sum(axis=1).astype(int)
        for w in (18, 52, 65, 78, 104):
            out[f'over_{w}_weeks'] = mat[:, lowers >= w].sum(axis=1).astype(int)
        out['pct_within_18_weeks'] = np.where(out.patients > 0, out.within_18_weeks / out.patients.replace(0, np.nan), np.nan)
        pct_hi = 0.92 if pathway == 'waiting' else 0.95       # NHS reports the 92nd (waiting) / 95th (completed) percentile
        out['median_weeks'] = [percentile_weeks(r, lowers, 0.5) for r in mat]
        out[f'p{int(pct_hi*100)}_weeks'] = [percentile_weeks(r, lowers, pct_hi) for r in mat]
        out['meets_18_week_standard'] = out.pct_within_18_weeks >= STANDARD_18_WEEKS
        out['low_volume'] = out.patients < MIN_PATIENTS_FOR_MEDIAN
        out['is_total_row'] = out.specialty_code == '999'
        if 'Patients Unknown Start SUM' in df.columns:
            out['unknown_clock_start'] = pd.to_numeric(df['Patients Unknown Start SUM'], errors='coerce').fillna(0).astype(int).values

        # ---- validation against NHS England's own calculated columns
        nhs_total = pd.to_numeric(df['Total All SUM' if pathway == 'waiting' else 'Total Known SUM'], errors='coerce').values
        nhs_pct = pd.to_numeric(df[next(c for c in df.columns if '%0<18' in str(c))], errors='coerce').values
        nhs_median = pd.to_numeric(df['MEDIAN'], errors='coerce').values           # '-' (suppressed) becomes NaN
        both = ~np.isnan(nhs_median) & ~np.isnan(out.median_weeks.values)
        specialty_sum = out[~out.is_total_row].groupby('trust_code').patients.sum()
        total_rows = out[out.is_total_row].set_index('trust_code').patients
        checks[pathway] = {
            'rows': int(len(out)), 'trusts': int(out.trust_code.nunique()), 'null_band_values': nulls,
            'band_sum_matches_nhs_total': int((np.abs(out.patients.values - nhs_total) < 0.5).sum()),
            'pct_within_18_matches_nhs': int((np.abs(out.pct_within_18_weeks.values - nhs_pct) < 1e-6).sum()),
            'pct_within_18_compared': int((~np.isnan(nhs_pct)).sum()),
            'median_compared': int(both.sum()),
            'median_max_abs_diff_weeks': round(float(np.nanmax(np.abs(out.median_weeks.values[both] - nhs_median[both]))), 6),
            'median_suppressed_by_nhs': int(np.isnan(nhs_median).sum()),
            'smallest_total_with_nhs_median': int(out.patients.values[~np.isnan(nhs_median)].min()),
            'total_row_equals_sum_of_specialties': int((total_rows.reindex(specialty_sum.index) == specialty_sum).sum()),
            'unmapped_regions': int(out.region.isna().sum()),
        }
        summaries.append(out)

        if pathway == 'waiting':
            long = counts.copy()
            long.columns = [f'{b[0]}-{b[1]}' if b[1] is not None else '104+' for b in bands.values()]
            long.insert(0, 'trust_code', df.trust_code.values)
            long.insert(1, 'specialty_code', out.specialty_code.values)
            long = long.melt(['trust_code', 'specialty_code'], var_name='week_band', value_name='patients')
            long['weeks_from'] = long.week_band.str.extract(r'^(\d+)').astype(int)
            long = long[long.patients > 0]
            long['patients'] = long.patients.astype(int)
            bands_long.append(long)

    allp = pd.concat(summaries, ignore_index=True)
    meta = {'period': period_label, 'period_date': period_date, 'published': published, 'source_file': path.name,
            'coverage': 'NHS acute trusts in England; excludes independent sector providers', 'checks': checks}
    return allp, pd.concat(bands_long, ignore_index=True), meta


def main():
    path = find_file('rtt_trust_*.xls', 'Waiting Times by Hospital Trust')
    allp, bands, meta = build(path)
    ts = build_timeseries(find_file('rtt_overview_timeseries_*.xlsx', 'RTT Overview Timeseries Including Estimates for Missing Trusts'))
    np_ = build_new_periods(find_file('rtt_new_periods_provider_*.xlsx', 'New Periods Provider'))
    # Waiting lists report the 92nd percentile; completed pathways report the 95th and patients with unknown start.
    waiting = allp[allp.pathway == 'waiting'].drop(columns=['pathway', 'p95_weeks', 'unknown_clock_start'])
    completed = allp[allp.pathway != 'waiting'].drop(columns=['p92_weeks'])

    # Flow: new referrals in (New Periods) against patients treated (admitted + non-admitted, including unknown
    # start dates). Other removals (e.g. validation) are not in either file, so this is an indicator, not a balance.
    flows = completed.groupby(['trust_code', 'specialty_code'], as_index=False).agg(
        treated=('patients', 'sum'), treated_unknown_start=('unknown_clock_start', 'sum'))
    flows['treated'] = flows.treated + flows.treated_unknown_start
    flows = flows.drop(columns='treated_unknown_start').merge(
        np_['trust'][['trust_code', 'specialty_code', 'new_referrals']], on=['trust_code', 'specialty_code'], how='left')
    waiting = waiting.merge(flows, on=['trust_code', 'specialty_code'], how='left')
    waiting[['treated', 'new_referrals']] = waiting[['treated', 'new_referrals']].round().astype('Int64')
    # "Referrals minus treated" is NOT list growth (other removals are missing), so it is not published per trust.
    waiting['list_months_of_referrals'] = waiting.patients / waiting.new_referrals.replace(0, np.nan)

    trust_specialty = waiting[~waiting.is_total_row].drop(columns=['is_total_row'])
    trust_totals = waiting[waiting.is_total_row].drop(columns=['is_total_row', 'specialty_code', 'specialty'])
    trust_totals['included_in_ranking'] = trust_totals.patients >= MIN_LIST_FOR_RANKING
    ranked = trust_totals[trust_totals.included_in_ranking]
    trust_totals['rank_pct_within_18'] = ranked.pct_within_18_weeks.rank(ascending=False, method='min').astype('Int64')
    trust_totals['pct_over_52_weeks'] = trust_totals.over_52_weeks / trust_totals.patients

    # England and region figures are recalculated from the band counts, never by averaging percentages.
    def rollup(df, keys):
        g = df.groupby(keys, dropna=False)[['patients', 'within_18_weeks', 'over_18_weeks', 'over_52_weeks',
                                             'over_65_weeks', 'over_78_weeks', 'over_104_weeks',
                                             'new_referrals', 'treated']].sum().reset_index()
        g['pct_within_18_weeks'] = g.within_18_weeks / g.patients
        g['list_months_of_referrals'] = g.patients / g.new_referrals
        return g
    region = rollup(trust_totals, ['region_code', 'region'])
    specialty_england = rollup(trust_specialty, ['specialty_code', 'specialty'])
    eng_bands = bands.merge(trust_specialty[['trust_code', 'specialty_code']], on=['trust_code', 'specialty_code'])
    eng_dist = eng_bands.groupby(['week_band', 'weeks_from'], as_index=False).patients.sum().sort_values('weeks_from')
    eng_dist['patients'] = eng_dist.patients.astype(int)
    eng_dist['within_18_weeks'] = eng_dist.weeks_from < 18
    lowers, cnts = eng_dist.weeks_from.to_numpy(), eng_dist.patients.to_numpy()
    england = {
        'period': meta['period'], 'patients_waiting': int(trust_totals.patients.sum()),
        'within_18_weeks': int(trust_totals.within_18_weeks.sum()),
        'pct_within_18_weeks': round(float(trust_totals.within_18_weeks.sum() / trust_totals.patients.sum()), 5),
        'over_52_weeks': int(trust_totals.over_52_weeks.sum()), 'over_65_weeks': int(trust_totals.over_65_weeks.sum()),
        'over_78_weeks': int(trust_totals.over_78_weeks.sum()), 'over_104_weeks': int(trust_totals.over_104_weeks.sum()),
        'median_weeks': round(percentile_weeks(cnts, lowers, 0.5), 2),
        'p92_weeks': round(percentile_weeks(cnts, lowers, 0.92), 2),
        'trusts': int(trust_totals.trust_code.nunique()),
        'trusts_meeting_standard': int(trust_totals.meets_18_week_standard.sum()),
        'ranked_trusts': int(trust_totals.included_in_ranking.sum()),
        'ranked_trusts_meeting_standard': int(trust_totals[trust_totals.included_in_ranking].meets_18_week_standard.sum()),
    }
    latest = ts.iloc[-1]
    england.update({
        'new_referrals': int(trust_totals.new_referrals.sum()), 'treated': int(trust_totals.treated.sum()),
        'national_month': str(latest.month), 'national_patients_waiting': int(latest.patients_waiting),
        'national_pct_within_18_weeks': round(float(latest.pct_within_18_weeks), 5),
        'national_over_52_weeks': int(latest.over_52_weeks), 'national_median_weeks': round(float(latest.median_weeks), 2),
    })
    meta['england'] = england

    # Cross-file checks: the three NHS England files must agree with each other.
    nt, ni = np_['trust'], np_['independent']
    nt_tot = nt[nt.specialty_code == '999'].set_index('trust_code').new_referrals
    nt_spec = nt[nt.specialty_code != '999'].groupby('trust_code').new_referrals.sum()
    sep = ts[ts.month.astype(str) == period_iso(meta)].iloc[0]
    meta['checks']['new_periods'] = {
        'trusts': int(nt.trust_code.nunique()), 'independent_providers': int(ni.trust_code.nunique()),
        'trusts_matching_waiting_file': int(nt.trust_code.isin(trust_totals.trust_code).groupby(nt.trust_code).first().sum()),
        'total_row_equals_sum_of_specialties': int((nt_tot.reindex(nt_spec.index) == nt_spec).sum()),
        'trust_plus_independent_referrals': int(nt_tot.sum() + ni[ni.specialty_code == '999'].new_referrals.sum()),
        'timeseries_reported_referrals_same_month': int(sep.new_referrals_reported),
    }
    meta['checks']['timeseries'] = {
        'months': int(len(ts)), 'first_month': str(ts.month.iloc[0]), 'last_month': str(ts.month.iloc[-1]),
        'series_breaks': [str(m) for m in ts.loc[ts.series_break, 'month']],
        'missing_months': int(len(pd.date_range(ts.month.iloc[0], ts.month.iloc[-1], freq='MS')) - len(ts)),
    }

    trust_specialty.to_csv(OUT / 'trust_specialty_waiting.csv', index=False)
    trust_totals.to_csv(OUT / 'trust_waiting.csv', index=False)
    region.to_csv(OUT / 'region_waiting.csv', index=False)
    specialty_england.to_csv(OUT / 'specialty_waiting_england.csv', index=False)
    eng_dist.to_csv(OUT / 'england_wait_distribution.csv', index=False)
    bands.merge(trust_specialty[['trust_code', 'trust_name', 'region', 'specialty_code', 'specialty']],
                on=['trust_code', 'specialty_code']).to_csv(OUT / 'trust_specialty_wait_distribution.csv', index=False)
    completed[~completed.is_total_row].drop(columns=['is_total_row']).to_csv(OUT / 'completed_pathways.csv', index=False)
    pd.DataFrame([england]).to_csv(OUT / 'england_summary.csv', index=False)
    ts.to_csv(OUT / 'england_timeseries.csv', index=False)
    timeline_events(ts).to_csv(OUT / 'timeline_events.csv', index=False)
    (QA / 'validation.json').write_text(json.dumps(meta, indent=2, default=str))

    print(f"{meta['period']}: {england['patients_waiting']:,} waiting at {england['trusts']} trusts, "
          f"{england['pct_within_18_weeks']:.1%} within 18 weeks, {england['over_52_weeks']:,} over 52 weeks")


def period_iso(meta) -> str:
    return meta['period_date']


if __name__ == '__main__':
    main()
