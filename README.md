<img src="docs/images/cover.jpg" alt="NHS Waiting Times Analysis: Analysing Referral to Treatment Waiting Times Data, by Emmanuel Kianda" width="100%">

# NHS Waiting Times Analysis

### Analysing Referral to Treatment Waiting Times Data

**Data analysis and visualisation project** | Python • pandas • Tableau Public • real public data • automated testing

> **Interactive dashboard:** [NHS Waiting Times Analysis on Tableau Public](https://public.tableau.com/app/profile/emmanuel.kianda/viz/NHSWaitingTimesAnalysis/HowWeGotHere)

## Overview

The NHS Constitution sets a standard: **92% of patients should wait less than 18 weeks** from referral to the start of consultant-led treatment. This project analyses NHS England's official Referral to Treatment (RTT) statistics to answer:

**How far is England from the 18-week standard, how did it get there, and which hospital trusts and specialties are furthest away?**

The data is real, published by NHS England under the Open Government Licence. A Python pipeline combines three NHS England files, recalculates every figure from the raw weekly counts, and checks the results against NHS England's own published numbers and against each other. The dashboards are built in Tableau Public.

## Key findings

### England, September 2026 (all providers)

| Measure | Result |
| --- | ---: |
| Patients waiting | **7.38 million** |
| Waiting under 18 weeks | **65.8%** (standard: 92%) |
| Median wait | **12.2 weeks** |
| Waiting over 52 weeks | **116,353** |

### How we got here (August 2007 to September 2026)

1. **The standard was last met in September 2015** (92.3%). England has missed it every month since.
2. **The waiting list tripled.** It was 2.47 million in September 2009 and peaked at **7.77 million in September 2023**.
3. **COVID turned a slow decline into a collapse.** 84.5% of patients were within 18 weeks in September 2019, and 60.8% a year later. Year-long waits rose from 1,845 in February 2020 to **436,127 in March 2021**.
4. **Recovery is real but slow.** Since the 2023 peak, the list has fallen 5% to 7.38 million, the share within 18 weeks has risen from 57.6% to 65.8%, and year-long waits are down 70%.
5. **The list is not shrinking because of treatment alone.** In the last 12 months, 22.0 million people were referred and 18.8 million treated. The list still fell slightly, because NHS England records **3.2 million other removals**: patients who no longer needed treatment, were treated elsewhere, or were found to be listed in error.

### Hospital trusts, September 2026 (143 NHS trusts, 6.57 million waiting)

6. **No general hospital trust meets the standard.** Only 4 of 134 trusts with 1,000 or more patients waiting reach 92%: two specialist cancer centres (The Royal Marsden, The Christie), a community trust and a mental health trust. Half of all trusts sit between 63% and 70%.
7. **No specialty meets it either.** Oral Surgery is furthest away (54.2%), followed by Ear, Nose and Throat (56.6%) and Trauma and Orthopaedics (59.6%). Trauma and Orthopaedics also has the most patients waiting over a year (18,363).
8. **Trust matters more than region.** Regions range only from 61.0% (East of England) to 68.3% (London); trusts range from 51.6% to 98.7%.
9. **Long waits are concentrated.** Mid and South Essex NHS Foundation Trust has 13,131 patients waiting over a year (8.1% of its list), the highest count and rate in England.
10. **A typical trust's list holds about 3.8 months of referrals.** The range runs from about 1 month to 5.4 months.

## Dashboard

### How we got here

![How We Got Here dashboard](docs/images/dashboard_trend.png)

The waiting list and 18-week performance every month since 2007, year-long waits since 2018, and where patients go when they leave the list.

### England at a glance

![England at a Glance dashboard](docs/images/dashboard_england.png)

Headline numbers, the full distribution of waits, and every specialty and region against the 92% standard.

### Trust explorer

![Trust Explorer dashboard](docs/images/dashboard_trusts.png)

Every trust plotted by list size and performance, filterable by region. Click a trust, or pick one from the dropdown, to see its specialties.

## Data

All from NHS England, *Consultant-led Referral to Treatment Waiting Times*, September 2026 release (published 12 November 2026).

| File | Contents | Used for |
| --- | --- | --- |
| RTT Overview Timeseries Including Estimates for Missing Trusts | England totals every month, August 2007 to September 2026 | Trend, national headline |
| Waiting Times by Hospital Trust | Patients waiting and treated, by trust × specialty, in 105 weekly bands | Trust and specialty analysis |
| New Periods Provider | New referrals by trust × specialty, plus 383 independent providers | Demand |

**Two levels of coverage.** National figures include all providers, with NHS England's estimates for trusts that didn't report. Trust-level figures cover the 143 NHS trusts in the trust workbook (6.57 million waiting), which excludes independent sector providers. Each chart says which it uses.

## Data preparation

`src/prepare_data.py` turns the three workbooks into ten Tableau-ready CSVs.

| Step | What it does | Why |
| --- | --- | --- |
| Check column headers | Confirms each timeseries column carries the expected label before reading it | If NHS England changes the layout, the pipeline stops instead of reading the wrong column |
| Keep the series-break row | Parses `* Feb-24` (NHS England's asterisk for a series break) and flags it | A plain date conversion silently drops February 2024 |
| Treat `-` as missing | Turns placeholders into blanks, not zeros | `-` means "not collected yet", not "no patients" |
| Drop padding and England rows | Removes 624 blank rows and the trust workbook's England rows | The England rows hold formulas with no saved values |
| Separate total rows | Each trust has a "Total" row plus one row per specialty | Summing everything would count every patient twice |
| Recalculate every figure | Totals, % within 18 weeks, 52/65/78/104-week waits, median and 92nd percentile from weekly counts | One consistent method, rolled up correctly to any level |
| Roll up correctly | Rates = sum within 18 weeks ÷ sum of patients | Averaging percentages gives a trust of 100 the same weight as one of 100,000 |
| Fair ranking | Rank only trusts with 1,000+ patients waiting | Small community trusts would otherwise top a % ranking at 100% |
| No misleading flow measure | "Referrals minus treated" is not published per trust | It ignores other removals, so it would wrongly suggest every list is growing |

## Validation

| Check | Result |
| --- | --- |
| Weekly bands add up to NHS England's totals | 3,432 of 3,432 rows, in each of 3 sheets |
| % within 18 weeks matches NHS England | 2,443 of 2,443 published values |
| Median matches NHS England | 2,345 of 2,345 published values, largest difference 0.0 weeks |
| Trust total rows = sum of specialties | 143 of 143 trusts, in both workbooks |
| Referrals: trusts + independent providers = national timeseries | 1,715,161 + 181,479 = 1,896,640, exact match |
| Monthly flows balance: referred = treated + removed + change in list | All 132 months, within 1 patient |
| Timeseries complete | 230 months, none missing |

`tests/test_data.py` runs **22 automated tests** covering these checks, double counting, value ranges and the calculation functions. They run on every push via GitHub Actions.

## Run locally (macOS)

Requires Python 3.10 to 3.13 (3.12 recommended).

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python src/prepare_data.py
python -m unittest discover -s tests -v
```

To update to a newer month, download the three files from NHS England's RTT data page into `data/raw/`, named `rtt_trust_YYYY-MM.xls`, `rtt_overview_timeseries_YYYY-MM.xlsx` and `rtt_new_periods_provider_YYYY-MM.xlsx`, and rerun. The pipeline uses the newest of each.

The Tableau build steps are in [`docs/tableau_build_guide.md`](docs/tableau_build_guide.md).

## Repository structure

```text
data/raw/                              → the three NHS England workbooks, as downloaded
data/processed/                        → Tableau-ready CSVs
data/quality/validation.json           → every validation result
src/prepare_data.py                    → cleaning, recalculation and validation
tests/test_data.py                     → 22 automated tests
docs/tableau_build_guide.md            → step-by-step Tableau Public build
docs/images/                           → cover and dashboard screenshots
.github/workflows/tests.yml            → CI: runs the pipeline and tests on every push
```

## Conclusion

This project shows how data analysis and visualisation can be used to investigate healthcare performance and communicate complex findings clearly. Using Python, pandas and Tableau, I built a data processing pipeline and three interactive dashboards analysing NHS England's Referral to Treatment (RTT) waiting times, covering national trends, hospital trust performance and specialty level differences.

The analysis shows how far the NHS is from its 18-week standard. In September 2026, 7.38 million patients were waiting for treatment and only 65.8% had waited under 18 weeks, against a target of 92%. The waiting list has fallen from its 7.77 million peak in September 2023, but only 4 of 134 trusts meet the standard and no specialty does, with wide gaps between regions, trusts and specialties.

Beyond visualisation, the project strengthened my practical skills in data cleaning, transformation, validation and dashboard design. 22 automated tests, run on every push through GitHub Actions, check that the processed data stays accurate, consistent and reproducible. The Tableau dashboards let users explore trends, compare trusts and drill into the specialties behind each result.

Overall, this project reinforced the importance of turning complex datasets into accurate, accessible and actionable insights, and showed how reliable analysis combined with clear visualisation can support better decisions.

## Limitations

- Trust and specialty detail is for one month (September 2026); the trend is national only.
- Trust-level figures exclude independent sector providers.
- Waiting time measures how long patients **have waited so far**, not their total wait.
- February 2024 is a break in the series: community services were removed from RTT data.
- Early months (2007 to 2008) cover the introduction of 18-week recording and aren't directly comparable.
- Specialty groups starting "Other" combine several services.

## Licence and attribution

Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Source: NHS England. This project is independent and not affiliated with or endorsed by NHS England.
