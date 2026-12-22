# The SRS estimates

`crimepy.srs` loads the FBI's yearly estimates of crime for the nation, each
state, and the District of Columbia, from 1979 to the latest year. They are
the estimates of the FBI's annual "Crime in the United States" and the
longest yearly series of crime in the United States, so they are the place
to start for national or state trends, especially before 2021.

## Why estimates

Before NIBRS, agencies reported to the FBI's Uniform Crime Reporting (UCR)
Program through the Summary Reporting System (SRS), which counted eight
serious ("Part I") offenses each month. Not every agency reported every
month, so the FBI estimated the crimes of the agencies that did not report
and published totals for the nation and the states.

NIBRS reports far more about each incident, but most agencies did not use
it until the FBI retired the SRS in 2021, so counts of NIBRS incidents
across the years before then mostly show agencies joining NIBRS, not crime
changing. Use the estimates for long trends, and NIBRS (with
`crimepy.analyze.crime_rates`, which counts only agencies that reported all
year) for the details of incidents.

## Loading the estimates

```python
import crimepy

estimates = crimepy.srs.load()
nation = crimepy.srs.load('1985-2025', states = 'US')
states = crimepy.srs.load(2025, states = ['DE', 'MD', 'PA'])
crimepy.srs.load_frame(columns = ['population', 'homicide'])
```

`load` returns an `amos.Dataset` and `load_frame` a `pandas` data frame,
with one row for each year and place. Both take:

* `years`: a year, years, or a range ("1985-2025"). Defaults to every year.
* `states`: postal abbreviations, with "US" for the nation. Defaults to the
  nation and every state, so leave out "US" (or keep only it) before adding
  up rows.
* `columns`: the columns to keep besides "data_year" and "state".
* `folder`: the data folder.
* `fetch`: whether to download the CDE's latest file. Defaults to `True`.
  With `False`, the latest file that was downloaded before is loaded without
  asking the CDE. If the CDE cannot be reached, that file is also used, with
  a warning.

A year, state, or column that the estimates do not have is an error, so a
typo does not quietly return nothing.

From the command line, `crimepy srs export` writes them to a csv or parquet
file:

```sh
crimepy srs export 1985-2025 --states US DE --output estimates.csv
```

## The columns

| Column | What it is |
| --- | --- |
| `data_year` | the year |
| `state` | the postal abbreviation of the state, or "US" for the nation |
| `state_name` | the name of the state, or "United States" |
| `population` | the population that the FBI estimated for the place |
| `violent_crime` | homicide, rape, robbery, and aggravated assault |
| `homicide` | murder and nonnegligent manslaughter |
| `rape_legacy` | forcible rape, as defined until 2013 |
| `rape_revised` | rape, as defined since 2013 |
| `robbery` | robbery |
| `aggravated_assault` | aggravated assault |
| `property_crime` | burglary, larceny, and motor vehicle theft |
| `burglary` | burglary |
| `larceny` | larceny-theft |
| `motor_vehicle_theft` | motor vehicle theft |
| `caveats` | the FBI's notes about how an estimate was made |

The counts are whole numbers (`Int64`), and a count that the FBI did not
estimate (such as `rape_revised` before 2013) is missing (`pd.NA`). Arson is
not estimated.

## Rates

The estimates are counts, so use `crimepy.analyze.rates` for rates per
100,000 people:

```python
rates = crimepy.analyze.rates(
    nation, 'population', count = 'violent_crime',
    name = 'violent_crime_rate')
```

## Figures

`crimepy.plot.series` draws values that a table already has over the years,
as a line for each column or for each value of `by`:

```python
crimepy.plot.series(rates, y = 'violent_crime_rate')
crimepy.plot.series(nation, y = ['robbery', 'aggravated_assault'])
crimepy.plot.series(states, y = 'homicide', by = 'state')
```

The [recipes](../recipes.md#graph-violent-crime-since-1985) show a finished
figure of the violent crime rate since 1985.

## The file and its quirks

The CDE offers the estimates as one file, which it replaces each year and
names for its years (such as "estimated_crimes_1979_2025.csv").
`crimepy.srs.download` finds the latest file that the CDE has and saves it in
the "srs/raw" folder of the data folder, beside "nibrs" (see
[where the data are saved](../advanced.md#where-the-data-are-saved)). A file
for later years is downloaded when the CDE has one, and earlier files are
kept, so an analysis can be repeated with the file it used.

`crimepy` handles these quirks of the file:

* **It is not a csv file.** Despite its name, the CDE sends an Excel
  workbook. `crimepy` reads either, from the file's first bytes.
* **The nation has no abbreviation.** The file leaves the state of the
  nation's rows blank (and names it "United States Total" since 2021).
  `crimepy` calls it "US" and "United States".
* **Some years have no nation.** The file has no row for the nation in 2017
  to 2020. Since 1999, the FBI's estimate for the nation has been the sum of
  its estimates for the states and the District of Columbia, so `crimepy`
  adds those sums as the nation's rows, with a caveat saying so. (A sum is
  missing if any state's count is.)

* **Names have blanks.** The names of the states begin with blanks since
  2022, which `crimepy` removes.

These are the FBI's choices, which `crimepy` leaves as they are:

* **Rape was redefined in 2013.** The revised definition counts more
  crimes. The states' `violent_crime` counts rape by the revised definition
  from 2013 (but for a state or two whose data could not be), while the
  nation's counts it by the legacy definition until 2015 and the revised one
  from 2016. So the nation's `violent_crime` in 2013 to 2015 is less than the
  sum of the states', and part of its rise from 2015 to 2016 (about 35,000
  crimes, or 11 per 100,000 people) is the new definition.
* **The estimates come from NIBRS since 2021.** When the FBI retired the
  SRS, it began estimating the same offenses from NIBRS data. Treat a change
  at 2021 with care.

## In an amos project

The `load_srs` technique loads the estimates as the first step of a
project, with `years`, `states`, `columns`, and `folder` parameters, and the
`series_plot` technique draws them:

```ini
[general]
seed = 43

[trend_project]
trend_workers = wrangler

[wrangler]
techniques = load_srs

[load_srs_parameters]
years = 1985-2025
states = US
```
