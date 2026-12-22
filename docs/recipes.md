# Recipes

Short answers to common questions. Each assumes `import crimepy` and
`from crimepy import analyze`. Tables are `amos` datasets: their `data` is
the `pandas` data frame.

## Load many years without running out of memory

Load only the states and columns you need. Both are applied while the files
are read:

```python
victims = crimepy.nibrs.load(
    'victims', '2010-2023', states = ['OH', 'MI'],
    columns = ['data_year', 'state_code', 'ori', 'incident_number',
               'victim_age_code', 'victim_sex', 'offense_1'])
```

## Graph violent crime since 1985

NIBRS covered too few agencies before 2021 for national trends, so use the
FBI's [SRS estimates](srs/estimates.md), which run from 1979 to the latest
year. This loads every year, so it draws through the latest year that the
CDE has:

```python
nation = crimepy.srs.load(states = 'US')
recent = nation.data[nation.data['data_year'] >= 1985]
rates = analyze.rates(
    recent, 'population', count = 'violent_crime',
    name = 'violent_crime_rate')
last = int(rates['data_year'].max())
figure = crimepy.plot.series(
    rates, y = 'violent_crime_rate',
    ylabel = 'Violent crimes per 100,000 people',
    title = f'U.S. violent crime rate, 1985-{last}', width = 6.5,
    height = 3.6)
```

That is the whole figure. To label the peak and the latest year, mark when
the FBI began to estimate crime from NIBRS data, and name the source, draw on
its axes with `matplotlib`:

```python
axes = figure.axes[0]
rate = rates.set_index('data_year')['violent_crime_rate'].astype(float)
peak = int(rate.idxmax())
axes.set_xlim(1984.5, last + 0.5)
axes.set_ylim(0, rate.max() * 1.12)
for year, offset, ha, va in (
        (peak, (0, 6), 'center', 'bottom'),
        (last, (-3, -8), 'right', 'top')):
    axes.plot([year], [rate[year]], 'o', markersize = 3, color = 'C0')
    axes.annotate(
        f'{year}: {rate[year]:,.0f}', (year, rate[year]), xytext = offset,
        textcoords = 'offset points', ha = ha, va = va, fontsize = 'small')
axes.axvline(2021, color = 'gray', linestyle = ':', linewidth = 0.8)
axes.annotate(
    'NIBRS-based\nestimates', (2021, axes.get_ylim()[1] * 0.97),
    xytext = (-3, 0), textcoords = 'offset points', ha = 'right',
    va = 'top', fontsize = 'x-small', color = 'gray')
axes.set_xlabel(
    'Source: FBI Summary Reporting System estimates, Crime Data Explorer',
    fontsize = 'x-small', color = 'gray', loc = 'left')
figure.savefig('violent_crime.png', dpi = 200)
```

![The U.S. violent crime rate from 1985 to 2025, which peaked at 758 per
100,000 people in 1991 and fell to 328 in 2025](images/violent_crime_1985_2025.png)

The nation's estimates count rape by its legacy definition until 2015 and
its revised definition from 2016, which adds about 11 violent crimes per
100,000 people from 2016 (see
[the file and its quirks](srs/estimates.md#the-file-and-its-quirks)). To
leave rape out, draw the sum of the other three offenses:

```python
recent = recent.assign(
    violent_crime = recent[['homicide', 'robbery', 'aggravated_assault']]
    .sum(axis = 1))
```

Pass `by = 'state'` to `series` (with a table of several states) to draw a
line for each state.

## Count homicides by year and state

```python
offenses = crimepy.nibrs.load('offenses', '2019-2023', columns = [
    'data_year', 'state_code', 'ori', 'incident_number', 'offense_code'])
homicides = offenses.data[offenses.data['offense_code'] == 'Murder and Nonnegligent Manslaughter']
analyze.count(homicides, ['data_year', 'state']).data
```

## Find hate crimes

```python
biased = crimepy.nibrs.tables.build('bias_crimes', 2023).data
biased['bias_category'].value_counts()
biased['bias_motivation'].value_counts().head(10)
```

Each row is an offense with a bias motivation, so an incident with two such
offenses has two rows.

## Compare clearance rates by type of agency

```python
incidents = crimepy.nibrs.tables.build('incidents', 2023, states = 'TX')
analyze.clearance_rates(incidents, by = 'agency_population_group')
```

## Measure time to arrest

```python
arrestees = crimepy.nibrs.tables.build('arrestees', 2023, states = 'VA').data
arrestees.groupby('arrest_offense_category', observed = True)['days_to_arrest'].median()
```

## Use drug seizures

```python
drugs = crimepy.nibrs.tables.build('drugs', 2023, states = 'KY').data
drugs.groupby(['drug_type', 'drug_measure'], observed = True)['drug_quantity'].sum()
```

`drugs` has a row for each of the (up to three) drugs of a property segment.

## Count arrests for less serious offenses

Agencies report only arrests, not incidents, for Group "B" offenses (such as
driving under the influence):

```python
arrests = crimepy.nibrs.tables.build('group_b_arrests', 2023, states = 'KY')
analyze.count(arrests, ['arrest_offense', 'agency_population_group']).data
```

## Compare the same agencies over the years

More agencies report to NIBRS every year, so keep only those that reported
all year in every year:

```python
incidents = crimepy.nibrs.tables.build('incidents', '2015-2023', states = 'OH')
panel = analyze.consistent_agencies(incidents)
analyze.count(panel, 'data_year').data
```

For rates, keep the same agencies in the table of agencies, so that the
population is theirs too:

```python
agencies = crimepy.nibrs.load('agencies', '2015-2023', states = 'OH')
analyze.crime_rates(panel, analyze.consistent_agencies(agencies))
```

The panel is not a sample of the state or nation: the agencies that joined
NIBRS early are not like the others. With one year of data, it keeps the
agencies that reported all year. In a settings file, name the
`consistent_agencies` technique after `load_nibrs`.

## Keep the codes

```python
offenses = crimepy.nibrs.load('offenses', 2023, decode = False).data
offenses['offense_code'].value_counts().head()
crimepy.nibrs.codes.CODEBOOKS['offenses']['13B']
```

## Stack tables from different sources

`crimepy.combine.stack` keeps categories that `pandas.concat` would turn
into plain objects:

```python
early = crimepy.nibrs.load('victims', 2012, states = 'MI')
late = crimepy.nibrs.load('victims', 2022, states = 'MI')
both = crimepy.combine.stack([early, late])
```

## Read a master file you already have

```python
datasets = crimepy.nibrs.read('nibrs-2016.zip', ['offenses', 'victims'], states = 'SC')
datasets['victims'].data.head()
```

To convert it into the data folder instead, copy it to
"nibrs/raw/nibrs-2016.zip" in the data folder (such as
"data/crime/nibrs/raw/nibrs-2016.zip") and run `crimepy.nibrs.convert(2016)`.

## Model counts with amos

```python
incidents = crimepy.nibrs.tables.build('incidents', '2021-2023', states = 'DE')
counts = analyze.count(
    incidents, ['agency_population_group', 'incident_month', 'incident_weekday'])
project = crimepy.Project.create({
    'general': {'seed': 43, 'label': 'count'},
    'counts_project': {'counts_workers': ['analyst', 'critic']},
    'analyst': {
        'design': 'experiment', 'criterion': 'rmse',
        'steps': ['split', 'encode', 'model'],
        'split_techniques': ['train_test'],
        'encode_techniques': ['one_hot'],
        'model_techniques': ['random_forest']},
    'critic': {'techniques': ['scorecard']}},
    item = counts)
project.scorecard.table
```

`count` returns a dataset whose label is the counts, so it is ready to model.
Models cannot use dates or text, so count by numbers and categories (such as
`incident_month`) rather than by `freq`, or encode the periods first.
