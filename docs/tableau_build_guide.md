# Tableau Public build guide

Step-by-step instructions for building the dashboard in **Tableau Public** on a Mac. Allow about 3 to 4 hours the first time.

You will build **three dashboards**:

1. **How we got here:** England's waiting list and 18-week performance every month since 2007, and where patients go when they leave the list.
2. **England at a glance:** headline numbers, how long people wait, and which specialties and regions are furthest from the 18-week standard.
3. **Trust explorer:** every hospital trust compared, and the specialty breakdown for any trust you click.

---

## 0. Setup

1. Download **Tableau Public** (free) from public.tableau.com and create a free account.
2. Run the pipeline first so the CSVs exist: `python3 src/prepare_data.py`
3. Everything you need is in `data/processed/`.

| File | One row per | Used for |
| --- | --- | --- |
| `england_timeseries.csv` | Month, Aug 2007 to Sep 2026 (230 rows) | Trend dashboard |
| `timeline_events.csv` | Key event (6 rows) | Annotations on the trend |
| `england_summary.csv` | England (1 row) | Headline numbers |
| `england_wait_distribution.csv` | Week band (105 rows) | How long people wait (histogram) |
| `specialty_waiting_england.csv` | Specialty (23 rows) | Specialty chart |
| `region_waiting.csv` | NHS region (7 rows) | Region chart |
| `trust_waiting.csv` | Trust (143 rows) | Trust scatter and ranking |
| `trust_specialty_waiting.csv` | Trust × specialty | Trust drill-down |

**Golden rule for every chart:** never average percentages. Always calculate a rate as `SUM(within_18_weeks) / SUM(patients)`. Averaging 65% and 90% from a trust of 100,000 and a trust of 100 gives 77.5%, which is wrong; the real figure is about 65%.

---

## 1. Connect the data

1. Open Tableau Public → **Connect → To a File → Text file** → choose `england_summary.csv`.
2. Add the others as separate data sources: **Data menu → New Data Source → Text file**, once for each file in the table above.
3. Rename each data source (right-click → Rename) to something short: `Timeseries`, `England`, `Distribution`, `Specialty`, `Region`, `Trust`, `Trust x Specialty`.
4. Check the data types. In each source, these should be:
   - `patients`, `within_18_weeks`, `over_*_weeks`: **Number (whole)**, as Measures
   - `pct_within_18_weeks`, `median_weeks`: **Number (decimal)**
   - `trust_code`, `specialty_code`, `region_code`: **String** (click the `#` icon and change to `Abc` if Tableau guessed a number)
5. In **Timeseries**, make sure `Month` is a **Date** (calendar icon). If not, click the icon → Date.

---

## 2. Calculated fields

Create these by right-clicking in the Data pane → **Create Calculated Field**. Make each in the data source named.

**In every source that has `within_18_weeks` and `patients`** (Specialty, Region, Trust, Trust x Specialty):

```
// % within 18 weeks
SUM([Within 18 Weeks]) / SUM([Patients])
```
Format: right-click → Default Properties → Number Format → Percentage, 1 decimal place.

```
// Gap to standard
[% within 18 weeks] - 0.92
```
Format as Percentage, 1 dp. Negative means below the standard.

```
// Meets standard
IF [% within 18 weeks] >= 0.92 THEN "Meets 92% standard" ELSE "Below standard" END
```

**In Distribution:**

```
// Wait group
IF [Weeks From] < 18 THEN "Within 18 weeks"
ELSEIF [Weeks From] < 52 THEN "18 to 52 weeks"
ELSE "Over 52 weeks" END
```

**In Trust:**

```
// Over 52 weeks per 1,000 waiting
SUM([Over 52 Weeks]) / SUM([Patients]) * 1000
```
Format: Number, 1 dp.

---

## 3. Create a parameter for the standard

So the 92% line can be changed in one place:

1. Data pane → down arrow → **Create Parameter**.
2. Name `Standard`, Data type **Float**, Current value `0.92`, Display format Percentage.
3. Update the two calculations above to use `[Standard]` instead of `0.92`.

---

## 4a. Worksheets for Dashboard 1: How we got here

### Sheet `Trend waiting list`
1. Data source **Timeseries**. Drag `Month` to **Columns** → right-click the pill → choose the green **Month** (continuous, with year).
2. `Patients Waiting` → **Rows**. Marks type **Line**, colour blue.
3. Format the axis: Number (Custom), Display units **Millions**, 1 dp, suffix " M".
4. Annotate the key moments: right-click the point for each month below → **Annotate → Mark**, and type the text from `timeline_events.csv`:
   - Sep 2015: "Last month the 92% standard was met"
   - Mar 2020: "COVID-19: first national lockdown"
   - Sep 2023: "Peak: 7.77 million"
5. Title: **"The waiting list tripled from 2.5 million in 2009 to a peak of 7.8 million in 2023"**.

### Sheet `Trend 18 weeks`
1. Data source **Timeseries**. `Month` (continuous) → Columns, `Pct Within 18 Weeks` → Rows, Line, blue.
2. Format the axis as Percentage, 0 dp. Edit the axis range: fixed 0.5 to 1.0.
3. Analytics → Reference Line → Value: `Standard` parameter, label "92% standard", dashed grey.
4. Title: **"England has missed the 18-week standard every month since September 2015"**.

### Sheet `Trend long waits`
1. `Month` (continuous) → Columns, `Over 52 Weeks` → Rows. Marks type **Area**, grey, with the line in blue.
2. Filter `Month` to **January 2018 onwards** (the early years are the start of 18-week recording and not comparable).
3. Title: **"Year-long waits rose from under 2,000 before COVID to 436,000 in March 2021; now 116,000"**.

### Sheet `Flows last 12 months`
Shows where the list goes: why 3.2 million more people were referred than treated, but the list did not grow.
1. Data source **Timeseries**. Drag `Month` to **Filters** → Relative date → **Last 12 months** (anchor: Sep 2026).
2. Drag **Measure Values** to Columns. In the Measure Values card keep only `New Referrals`, `Treated`, `Other Removals`.
3. Drag **Measure Names** to Rows and to Color. Marks type **Bar**. Use SUM.
4. Colours: New Referrals = blue, Treated = dark grey, Other Removals = light grey.
5. Show labels in millions, 1 dp.
6. Title: **"In 12 months, 22.0M joined the list: 18.8M were treated and 3.2M removed for other reasons"**.
7. Caption (Worksheet → Show Caption): "Other removals: patients who no longer need treatment, were treated elsewhere, or were found on validation to be listed in error. Derived by NHS England."

## 4b. Worksheets for Dashboard 2: England at a glance

Create each as a new sheet (bottom tab bar → New Worksheet). Name the sheet as shown.

The headline numbers use NHS England's **national** figures (all providers, with estimates for missing trusts), so they match what the news reports. The charts underneath use the trust-level detail.

### Sheet `KPI Waiting` (headline number)
1. Data source **England**. Drag `National Patients Waiting` to **Text** on the Marks card.
2. Marks type: **Text**. Click Text → edit → make the number 36 pt bold and add a second line, "patients waiting", at 11 pt.
3. Format the number: right-click the pill → Format → Numbers → Number (Custom), Display units: Millions (M), 2 dp → shows **7.38M**.

### Sheets `KPI 18 weeks`, `KPI 52 weeks`, `KPI Median`
Repeat for:
- `National Pct Within 18 Weeks` (Percentage, 1 dp): second line "within 18 weeks (standard 92%)"
- `National Over 52 Weeks` (Number, thousands separator): second line "waiting over a year"
- `National Median Weeks` (Number, 1 dp): second line "median wait, weeks"

### Sheet `Wait distribution` (histogram)
1. Data source **Distribution**.
2. `Weeks From` → **Columns** (right-click → Dimension, Continuous). `Patients` → **Rows**.
3. Marks type **Bar**. `Wait group` → **Color**. Colours: Within 18 weeks = blue, 18 to 52 = light grey, Over 52 = dark grey (or muted red).
4. Analytics pane → drag **Reference Line** onto the chart → Table, Value: Constant **18**, Label: "18-week standard". Add another at **52** labelled "1 year".
5. Title: **"Most patients wait under 18 weeks, but a long tail waits over a year"**.

### Sheet `Specialties`
1. Data source **Specialty**. `Specialty` → **Rows**, `% within 18 weeks` → **Columns**.
2. Sort: click the sort icon on the axis so the worst specialty is at the top.
3. `Meets standard` → **Color**: below standard = grey, meets = blue.
4. Analytics pane → **Reference Line** → Entire table → Value: `Standard` parameter → Label "92% standard".
5. Show values: drag `% within 18 weeks` to **Label**.
6. Title: **"No specialty meets the 18-week standard; Oral Surgery is furthest away"**.

### Sheet `Regions`
Same as Specialties, but using the **Region** source and `Region` on Rows.
Title: **"East of England has the lowest share seen within 18 weeks"**.

---

## 5a. Dashboard 1: How we got here

1. New Dashboard, Fixed 1200 × 900.
2. Title text: **"NHS Waiting Times: How We Got Here"**, subtitle "Consultant-led referral to treatment, England, August 2007 to September 2026. Source: NHS England."
3. Layout: `Trend waiting list` full width at the top; below it `Trend 18 weeks` and `Trend long waits` side by side; `Flows last 12 months` full width at the bottom.
4. Footer text: "February 2024: community services removed from RTT data, a break in the series. Not affiliated with NHS England."

## 5b. Dashboard 2

1. Bottom bar → **New Dashboard**. Size (left panel): **Fixed size, 1200 × 900**.
2. Drag a **Horizontal** container to the top. Drop the four KPI sheets into it side by side.
3. Below, add the `Wait distribution` sheet full width.
4. Below that, add a **Horizontal** container with `Specialties` (left, wider) and `Regions` (right).
5. Add a **Text** object at the top: title **"NHS Waiting Times: England, September 2026"** and a subtitle: "Consultant-led referral to treatment. Source: NHS England (published 12 Nov 2026)."
6. Add a small **Text** object at the bottom: "Headline figures: all providers in England, with NHS England estimates for missing trusts. Charts: 143 NHS acute trusts (6.57M waiting), excluding independent sector providers. Not affiliated with NHS England."
7. Hide sheet titles where the dashboard title already explains them (right-click sheet → Hide Title).

---

## 6. Worksheets for Dashboard 3: Trust explorer

### Sheet `Trust scatter`
1. Data source **Trust**. Drag `Included In Ranking` to **Filters** → keep **True** only. (Removes 9 trusts with fewer than 1,000 patients waiting, which would distort the comparison.)
2. `Patients` → **Columns**, `% within 18 weeks` → **Rows**. Drag `Trust Name` to **Detail** (one dot per trust).
3. `Region` → **Color**. `Over 52 Weeks` → **Size**.
4. Reference line on the y axis at `Standard`, labelled "92% standard".
5. Tooltip: edit to show trust name, region, patients waiting, % within 18 weeks, over 52 weeks, new referrals in September, and `List Months Of Referrals` ("list = 4.2 months of referrals").
6. Title: **"Only 4 of 134 trusts meet the 18-week standard"**.

### Sheet `Trust ranking`
1. Data source **Trust**, same `Included In Ranking = True` filter.
2. `Trust Name` → **Rows**, `% within 18 weeks` → **Columns**, sort descending.
3. `Region` → **Filters** → right-click → **Show Filter** (single value dropdown, with "All").
4. Reference line at `Standard`.

### Sheet `Trust specialties`
1. Data source **Trust x Specialty**. `Specialty` → **Rows**, `% within 18 weeks` → **Columns**, `Patients` → **Label**.
2. Drag `Low Volume` to Filters → keep **False** (hides specialties with fewer than 20 patients, as NHS England does).
3. Reference line at `Standard`.
4. Title: insert the trust name dynamically: edit title → Insert → `Trust Name`. Example: "Specialty breakdown: <Trust Name>".

---

## 7. Dashboard 3 and interactivity

1. New Dashboard, Fixed 1200 × 900. Layout: `Trust scatter` top left, `Trust ranking` right (tall), `Trust specialties` bottom left.
2. Make the scatter drive the drill-down: **Dashboard menu → Actions → Add Action → Filter**.
   - Source sheets: `Trust scatter`, `Trust ranking`. Run action on: **Select**.
   - Target sheets: `Trust specialties`.
   - Clearing the selection will: **Exclude all values** (the panel stays empty until a trust is clicked).
   - Filter: **Selected Fields** → map `Trust Code` (Trust) to `Trust Code` (Trust x Specialty). This works across data sources because the field names match.
3. Add a **Highlight** action from `Trust ranking` to `Trust scatter` on Hover, so hovering a trust in the list lights it up on the scatter.
4. Add a text hint over the drill-down: "Click a trust to see its specialties".

---

## 8. Polish checklist

- [ ] One accent colour (blue) for the main message, greys for everything else.
- [ ] Every chart title states the finding, not just the topic.
- [ ] All percentages use 1 decimal place; all counts use thousands separators.
- [ ] Tooltips are written in plain English ("Barts Health NHS Trust: 64.6% within 18 weeks").
- [ ] Dashboard titles show the data month and the coverage note.
- [ ] Test the click-through on Dashboard 2.

---

## 9. Publish

1. **File → Save to Tableau Public As…** → sign in → name it **NHS Waiting Times Analysis**.
2. It opens in the browser. Check that all three dashboards work online.
3. On the Tableau Public page: **Edit Details** → add a description and the GitHub repo link.
4. Copy the public link into the project README (see the `Dashboard` section) and onto your CV.
5. Take a screenshot of each dashboard and save them as `docs/images/dashboard_trend.png`, `docs/images/dashboard_england.png` and `docs/images/dashboard_trusts.png`.
