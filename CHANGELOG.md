# Changelog

All notable changes to this project will be documented in this file.

<!-- insertion marker -->

## 0.4.0

### Changes to the CDE

* The CDE removed the lists of files (`masters.json` and `downloads.json`)
  that `crimepy` used to find the years of master files and the latest SRS
  estimates, so earlier versions can no longer download NIBRS data or load
  SRS estimates (even ones that were saved, unless `fetch = False`).
  `crimepy` now asks the CDE for each file itself.
* The CDE has a master file of the current year with the months so far.
  `available_years` leaves it out, and a warning is logged when it is
  downloaded.
* If the CDE cannot be reached (or moves its files again), `srs.load` uses
  the latest file of estimates that was saved, with a warning.

### Added

* `analyze.consistent_agencies` and the `consistent_agencies` technique keep
  only the agencies that reported all year in every year, so that trends
  compare the same places.
* `nibrs.tables.build` makes four more tables: `properties`, `drugs` (one row
  for each drug), `bias_crimes`, and `group_b_arrests`.
  `nibrs.codes.BIAS_CATEGORIES` has the FBI's category of each bias.
* `nibrs.convert` converts several years at once with `workers` (or
  `options.WORKERS`, or `--workers`).
* `nibrs.saved_years` and `crimepy nibrs status` list the years that are
  saved.
* `crimepy srs download` and `crimepy srs export`.
* `crimepy.cde`, which downloads files from the CDE for both NIBRS and SRS
  data, with `amos.loaders.download_file`. A download resumes even in a later
  session, and starts over if the CDE has replaced the file.
* The package has a `py.typed` file, so type checkers use its type hints.

### Changed

* `nibrs.tables.build` joins one state of one year at a time, with only the
  columns that it needs. The incidents of the whole nation in 2023 take about
  8 GB of memory. The tables are the same as before.
* **Breaking:** `load_nibrs` and `crimepy nibrs export` return the built
  tables of `properties` and `group_b_arrests`, which add the columns of the
  agency (and, for `properties`, the incident) to those of the segment.
  `nibrs.load` still returns the segments.
* **Breaking:** `incidents` always has a `has_` column for each of the 25
  categories of Group "A" offenses, rather than for those in the data.
* **Breaking:** `trend` and `crime_trend` have a row of zeros for each period
  in which nothing happened, which they left out before. This also corrects
  `percent_change` of a trend with such periods.
* **Breaking:** `crime_rates` leaves out agencies covered by another agency,
  as `coverage` does.
* The command line explains mistakes in one line, without a traceback, and
  returns 2.
* Requires amos 0.11.3. Before amos 0.11.1, an expression of `filter_rows`,
  `derive_columns`, or `load_chunks` in a settings file could run any
  command, and `load_files` loaded pickle files without being asked to.
* The lock file, the pre-commit hooks (ruff, uv, and pydoclint), and the
  `setup-uv` action use their latest versions, and each job of the
  continuous integration has only the permissions that it needs.
* The README (and so the documentation's home page) starts with crimepy's
  logo, a pie with a crime scene outline on its crust
  (`docs/images/logo.png`).

### Fixed

* A damaged or cut off Deflate64 archive is an error, rather than a year with
  missing records, and so is a file with no NIBRS records.
* Tables that an earlier version converted with other columns are converted
  again, rather than loaded with missing values.
* A download that a server refuses is not tried again, one that a server
  fails at is, and tries are spaced out.
* States and columns are checked before a year is downloaded, and a number
  that is not a state's code is an error.
* The nation's SRS estimates that `crimepy` sums are missing if a state's
  count is, rather than too low, and the names of states have no blanks.
* `rates` replaces a population that the counts already have, and a table
  of populations with repeated places is an error rather than repeated rows.
* `combine.stack` does not change the tables it stacks, keeps the order of
  ordered categories, and stacks columns with no values.
* `count` keeps groups whose weights sum to 0, `percent_change` skips columns
  of text, `top_values` leaves out categories with no rows, and
  `nibrs.munge.prepare` does not change the table it is given.
* A blank `CRIMEPY_DATA` is ignored, and a range of years may have blanks
  around its dash.
* A dataset loaded by `load_nibrs` or `load_srs` has its own `history`.

## 0.3.1

* Requires amos 0.9.0, and the lock file uses bobbie 0.5.0 and chrisjen
  0.5.0, which amos 0.9.0 requires.
* **Breaking:** amos 0.9.0 removed `amos.register_value_map`, so importing
  `crimepy` no longer registers the codebooks, and `map_values` no longer
  decodes NIBRS columns without a map. Name `map_nibrs_codes`
  (`crimepy.nibrs.techniques.MapNibrsCodes`, a subclass of amos's
  `MapValues`) in its place: it decodes the columns it names, or every
  column of codes in the data, and sorts the categories as `map_values`
  does.
* The documentation's User Guide has a NIBRS section after the tutorial,
  with the explanation of the master files and of how `crimepy` converts
  them (moved from the advanced user guide) and a codebook: one table, in
  alphabetical order, of every column of the tables that
  `crimepy.nibrs.tables.build` makes, once each, with its description, the
  built tables that have it, its segment and positions in the records, and
  its codes with their labels, and a column of its `pandas` type (such as
  "categorical" for `category`). The codebook is generated from
  the builders, `crimepy.nibrs.layouts`, and `crimepy.nibrs.codes` when the
  documentation is built (`docs/scripts/gen_nibrs_codebook.py`), and the
  build fails if a column has no description.
* Added `crimepy.srs`, for the FBI's Summary Reporting System (SRS)
  estimates of crime for the nation and each state from 1979 to the latest
  year (2025). `crimepy.srs.download` asks the CDE for its latest file of
  estimates (which it names for its years and sends as an Excel workbook,
  despite its ".csv" name) and saves it in "srs/raw" of the data folder.
  `crimepy.srs.load` and `load_frame` load it with one row for each year
  and place, with "data_year" and "state" (the postal abbreviation, or "US"
  for the nation) as in the NIBRS tables, and filter years, states, and
  columns.
  The file has no national rows for 2017 to 2020, so `load` adds them as
  the sums of the states and the District of Columbia (which is how the
  FBI's national estimates are made since 1999), with a caveat saying so.
* Added the `load_srs` technique, which loads the estimates in an `amos`
  project.
* Added `crimepy.plot.series` and the `series_plot` technique, which draw
  values that a table already has (such as rates from
  `crimepy.analyze.rates`) over the years, as a line for each column or
  group.
* Requires `openpyxl`, to read the CDE's file of estimates.
* The documentation's User Guide has an SRS section after the NIBRS
  section, which explains the estimates, their columns, and the quirks of
  the CDE's file (and the FBI's change of the definition of rape, which the
  nation's estimates follow from 2016 and the states' from 2013). The
  recipes graph the violent crime rate since 1985, the tutorial compares
  Delaware with the nation, and the advanced user guide lists `load_srs`,
  `series_plot`, and the "srs" folder of the data folder.

## 0.3.0

* Requires amos 0.7.0, and the lock file uses bobbie 0.4.0, which amos
  0.7.0 requires to write settings files.
* `crime_trend` draws its table as a `trend_plot` when it is applied with
  `visualize = True`, or when "visualize_explorers" is set in the "general"
  section of an amos project's settings (amos 0.7.0). The figure is in the
  dataset's `figures` under the technique's name, and it draws every group
  of the table (the plot alone draws the 6 largest). The other describers
  have no plot, so they draw nothing.

## 0.2.2

* Fixed the `pydoclint` check of CI: the Deflate64 reader of
  `crimepy.nibrs.reader` and the fake responses of the download tests are
  dataclasses, so their arguments are documented only by the class, and the
  "Yields" sections of `reader.tables` and the tests name the types that
  they yield.
* Requires amos 0.6.2, and the lock file uses the latest bobbie (0.3.3),
  bunches (0.3.0), camina (0.2.4), chrisjen (0.4.2), holden (0.2.6), miller
  (0.2.3), nagata (0.2.1), and wonka (0.3.0). camina, chrisjen, and nagata
  ship the `py.typed` marker, so they are gone from the `mypy` override for
  untyped imports.
* Importing `crimepy` registers the codebook of every column of codes with
  `amos.register_value_map`, so `amos`'s `map_values` replaces the codes of
  the columns it names with their labels, with no map in the settings
  (`columns = victim_race, offender_race`).
* `load_nibrs` keeps a label that is not a column of the loaded table as a
  pending label (as amos 0.6.2 does), instead of dropping it, so a later
  step such as `count_crimes` or `derive_columns` can make it.
* `crimepy.combine.stack` and `merge` keep a pending label, and the kinds
  (`Dataset.kinds`, from amos's `set_kinds`) of the columns that are still
  there, so dummies stay dummies.
* The tutorial scores its model with `measure`, since amos 0.6.2's metrics
  are no longer techniques with an `apply`, and the advanced user guide shows
  `map_values` with the codebooks.

## 0.2.1

* **Breaking:** `crimepy.nibrs.codes.STATES` is now the name of each numeric
  state code (it was `STATE_NAMES`), and `codes.STATE_ABBREVIATIONS` is the
  postal abbreviation (it was `STATES`).
* Each codebook of `crimepy.nibrs.codes.CODEBOOKS` is also public by itself
  (such as `codes.RACES` and `codes.WEAPONS`). The "clearances" codebook is
  `codes.EXCEPTIONAL_CLEARANCES`, and the "divisions" codebook is
  `codes.SUBREGIONS`. `codes.OFFENSES` has the name, category, whom or what
  it is against, and group of each offense code.
* `crimepy.nibrs.codes.OFFENSE_TYPES` lists the offense codes of each type:
  whom or what they are against ("Person", "Property", "Society", and "Not
  a Crime"), and "National Security Offenses", "Rape Offenses", "Sex
  Offenses", and "Immigration Offenses".
* The code follows the house style throughout: lines of at most 80
  characters (the tables in docstrings are now lists), section markers that
  group the members of each module and class, and a full docstring for every
  function and method, tests and private ones included.

## 0.2.0

* **Breaking:** crimepy keeps its data in amos's workspace (amos 0.6.0), not
  in a "crimepy_data" folder of the home folder. The data folder is now the
  "crime" folder (`options.DATA_SUBFOLDER`) of the data folder of the
  workspace that holds the "code" folder (such as "projects/data/crime" for
  code in "projects/code"; see amos's `Clerk`), so NIBRS is in
  "data/crime/nibrs", beside the "studies" folder of amos projects' results.
  `CRIMEPY_DATA`, `options.DATA_FOLDER` (now `None` unless
  `CRIMEPY_DATA` is set), and a `folder` argument still name another. Move
  an existing "crimepy_data" folder's "nibrs" folder there (or set
  `CRIMEPY_DATA`) to keep its downloads and tables. Requires amos 0.6.0.

## 0.1.0

* **Breaking:** `crimepy` is built on `amos` datasets.
  `crimepy.nibrs.load`, `load_tables`, `read`, and `tables.build` (and its
  builders) return `amos.Dataset`s, whose `data` is the table, and take
  `label`, `task`, and `groups` for modeling. `crimepy.nibrs.load_frame`
  returns a plain data frame, as `load` did. `crimepy.combine.stack` and
  `merge` return datasets, and `crimepy.analyze.count` returns a new dataset
  of counts, whose label is the counts.
* Every analysis is an `amos` technique: `population_rates`, `crime_rates`,
  `percent_change`, `crosstab`, and `coverage` join `count_crimes`,
  `crime_trend`, and `clearance_rates`. The functions of `crimepy.analyze`
  apply them, take datasets or data frames, and keep their tables in a
  dataset's `tables`. `crime_rates` loads the agencies of the data's years
  and states when it is given none.
* The functions of `crimepy.plot` take datasets, which keep their figures in
  `figures`, and `crimepy.nibrs.decode` decodes a dataset in place.
* Downloads of master files that break (as they do when the CDE's 15-minute
  link expires during a slow download) resume where they stopped, with a new
  link.
* `crimepy` requires `amos` 0.4.1.
* The README has a BibTeX entry for citing `crimepy`, and `CITATION.cff` has
  the date of the release.

## 0.0.1

* Initial version, from the `snickerdoodle` template, built on `amos`.
* `crimepy.nibrs` downloads the FBI's NIBRS master files for any year from
  1991 (`download`), converts them to parquet files (`convert`), and loads
  their tables into `pandas` for any years, states, and columns (`load`).
  It reads every era of the files: the three batch header records before
  2013, the fields added in 2013, fixed-length and variable-length records,
  and archives compressed with Deflate64.
* `crimepy.nibrs.layouts` has the position of every field, from the FBI's
  record descriptions and from fields found in the files, and
  `crimepy.nibrs.codes` has the label of every code.
* `crimepy.nibrs.tables` joins the segments of incidents into tables of
  incidents, victims, offenses, offenders, and arrestees, with the details
  of their incidents and agencies.
* `crimepy.combine` stacks and joins tables while keeping their categories.
* `crimepy.analyze` counts events, makes trends, crime rates, clearance
  rates, and cross-tabulations, and measures reporting coverage.
* `crimepy.plot` draws trends, the most common values, events by hour and
  day, and age pyramids.
* `amos` techniques: `load_nibrs`, `decode_nibrs`, `count_crimes`,
  `crime_trend`, `clearance_rates`, `trend_plot`, `top_values`,
  `time_heatmap`, and `age_pyramid`.
* A command line interface: `crimepy nibrs years`, `download`, `convert`,
  and `export`, and `crimepy project`.
