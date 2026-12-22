"""Downloads and loads the FBI's estimates of crime from SRS data.

The FBI's Summary Reporting System (SRS) counted the crimes that agencies
reported each month, and the FBI used those counts to estimate the crimes of
the nation and of each state (and the District of Columbia) every year from
1979, filling in for agencies that did not report. These are the estimates
of the FBI's annual "Crime in the United States", and the Crime Data
Explorer (CDE) offers all of them in one file, which it updates each year.
It names the file for its years (such as "estimated_crimes_1979_2025.csv")
and, despite the name, sends an Excel workbook (both are read).

The file is saved in the "srs/raw" folder of the data folder
(`crimepy.utilities.data_folder()`, unless another is given), and `load`
makes it a table with one row for each place and year:

* "data_year": the year.
* "state": the postal abbreviation of the state, or "US" for the nation.
* "state_name": the name of the state, or "United States".
* "population": the population of the place.
* the estimated number of each crime (see `COUNT_COLUMNS`): "violent_crime"
  (the total of "homicide", rape, "robbery", and "aggravated_assault"),
  "rape_legacy" (forcible rape, as defined until 2013), "rape_revised" (rape
  as defined since 2013), "property_crime" (the total of "burglary",
  "larceny", and "motor_vehicle_theft"), and those offenses.
* "caveats": the FBI's notes about how a state's estimate was made.

The file leaves out the nation in some years (2017 to 2020), whose rows are
the sums of the states and the District of Columbia, as the FBI's estimates
for the nation have been since 1999, with a caveat saying so.

`crimepy.analyze.rates` makes rates from the counts:

```python
nation = crimepy.srs.load('1985-2025', states = 'US')
crimepy.analyze.rates(nation, 'population', count = 'violent_crime')
```

Contents:
    COUNT_COLUMNS: the columns of estimated counts of crimes.
    NATION: the "state" of the rows of the nation.
    download: downloads the latest file of estimates from the CDE.
    estimates_path: returns where a file of estimates is saved.
    load: loads the estimates as an `amos.Dataset`.
    load_frame: loads the estimates as a `pandas` data frame.

"""

from __future__ import annotations

import logging
import pathlib
import re
from collections.abc import Sequence
from typing import Any

import amos
import pandas as pd
import requests

from .. import cde, options, utilities

logger = logging.getLogger(__name__)

# The columns of estimated counts of crimes, in the order of the file.
COUNT_COLUMNS: tuple[str, ...] = (
    'violent_crime', 'homicide', 'rape_legacy', 'rape_revised', 'robbery',
    'aggravated_assault', 'property_crime', 'burglary', 'larceny',
    'motor_vehicle_theft')
# The "state" of the rows of the nation, which the file leaves blank.
NATION: str = 'US'
# The key of the file of estimates through a year in the CDE's bucket.
_KEY: str = 'additional-datasets/srs/estimated_crimes_1979_{year}.csv'
# The name of a file of estimates, with its first and last years.
_FILE_NAME: re.Pattern[str] = re.compile(
    r'^estimated_crimes_(\d{4})_(\d{4})\.\w+$')
# The first bytes of a zip archive, such as an Excel workbook.
_ZIP_MAGIC: bytes = b'PK\x03\x04'
# The name of the nation in the "state_name" column.
_NATION_NAME: str = 'United States'
# The caveat of a row of the nation that crimepy added up from the states.
_SUMMED: str = (
    'The file has no estimate for the nation in this year, so crimepy summed '
    'the estimates for the states and the District of Columbia.')
# The columns of the file that are renamed to match crimepy's other tables.
_RENAMED: dict[str, str] = {'year': 'data_year', 'state_abbr': 'state'}


""" Public Functions """


def estimates_path(
    name: str,
    folder: pathlib.Path | str | None = None) -> pathlib.Path:
    """Returns where the file of estimates named `name` is saved.

    Args:
        name: the name of the file, such as "estimated_crimes_1979_2025.csv".
        folder: the data folder. Defaults to `None`, in which case it is
            `crimepy.utilities.data_folder()`.

    Returns:
        The path of the file, which may not exist yet.

    """
    return utilities.data_folder(folder) / 'srs' / 'raw' / name


def download(
    folder: pathlib.Path | str | None = None,
    *,
    overwrite: bool = False,
    progress: bool = False,
    timeout: float | None = None) -> pathlib.Path:
    """Downloads the CDE's latest file of SRS estimates.

    The CDE names the file for its years, so a file for later years is
    downloaded when the CDE has one, and the files of earlier years are kept.

    Args:
        folder: the data folder. Defaults to `None`, in which case it is
            `crimepy.utilities.data_folder()`.
        overwrite: whether to download the file if it was downloaded before.
            Defaults to `False`.
        progress: whether to show how much of the file has been downloaded.
            Defaults to `False`, since the file is small.
        timeout: seconds to wait for the CDE. Defaults to `None`, in which
            case it is `crimepy.options.TIMEOUT`.

    Raises:
        requests.HTTPError: if the CDE refuses a request.
        ValueError: if the CDE does not have a recent file of estimates.

    Returns:
        The path of the file.

    """
    timeout = timeout or options.TIMEOUT
    key = _KEY.format(year = cde.latest_year(_KEY, timeout = timeout))
    path = estimates_path(pathlib.PurePosixPath(key).name, folder)
    if path.is_file() and not overwrite:
        logger.info(f'{path} was downloaded before')
    else:
        cde.download(key, path, progress = progress, timeout = timeout)
    return path


def load(
    years: Any = None,
    *,
    states: Sequence[str] | str | None = None,
    columns: Sequence[str] | str | None = None,
    folder: pathlib.Path | str | None = None,
    fetch: bool = True,
    label: str | None = None,
    task: str | None = None,
    groups: Sequence[str] | str | None = None) -> amos.Dataset:
    """Loads the FBI's SRS estimates of crime into an `amos.Dataset`.

    Args:
        years: a year, years, or a range of years (see
            `crimepy.utilities.to_years`). Defaults to `None`, which loads
            every year.
        states: postal abbreviations of the states to keep, with "US" for
            the nation. Defaults to `None`, which keeps the nation and every
            state.
        columns: the columns to keep besides "data_year" and "state".
            Defaults to `None`, which keeps them all.
        folder: the data folder. Defaults to `None`, in which case it is
            `crimepy.utilities.data_folder()`.
        fetch: whether to download the CDE's latest file if it has not been
            downloaded. Defaults to `True`. Otherwise, the latest file that
            was downloaded before is loaded.
        label: the column that models predict. Defaults to `None`.
        task: "classify" or "regress". Defaults to `None`, in which case
            `amos` infers it from the label.
        groups: columns that identify groups of rows (such as "state").
            Defaults to `None`.

    Returns:
        The dataset, with one row for each place and year.

    """
    frame = load_frame(
        years, states = states, columns = columns, folder = folder,
        fetch = fetch)
    return amos.Dataset.create(
        frame, label = label, task = task,
        groups = utilities.to_names(groups) or None)


def load_frame(
    years: Any = None,
    *,
    states: Sequence[str] | str | None = None,
    columns: Sequence[str] | str | None = None,
    folder: pathlib.Path | str | None = None,
    fetch: bool = True) -> pd.DataFrame:
    """Loads the FBI's SRS estimates of crime into a `pandas` data frame.

    `load` returns the same table as an `amos.Dataset`.

    Args:
        years: a year, years, or a range of years (see
            `crimepy.utilities.to_years`). Defaults to `None`, which loads
            every year.
        states: postal abbreviations of the states to keep, with "US" for
            the nation. Defaults to `None`, which keeps the nation and every
            state.
        columns: the columns to keep besides "data_year" and "state".
            Defaults to `None`, which keeps them all.
        folder: the data folder. Defaults to `None`, in which case it is
            `crimepy.utilities.data_folder()`.
        fetch: whether to download the CDE's latest file if it has not been
            downloaded. Defaults to `True`. If the CDE cannot be reached (or
            has moved its files), the latest file that was downloaded before
            is loaded, with a warning. If it is false, the CDE is not asked.

    Raises:
        FileNotFoundError: if `fetch` is false and no file was downloaded.
        requests.RequestException: if the CDE cannot be reached and no file
            was downloaded before.
        ValueError: if a state, year, or column is not in the estimates, or
            the CDE has no recent file and none was downloaded before.

    Returns:
        The table, with one row for each place and year.

    """
    table = _read(_download_or_saved(folder) if fetch else _latest_file(folder))
    wanted_years = utilities.to_years(years)
    if wanted_years:
        _check(wanted_years, table['data_year'], 'years')
        table = table[table['data_year'].isin(wanted_years)]
    wanted_states = [s.upper() for s in utilities.to_names(states)]
    if wanted_states:
        _check(wanted_states, table['state'], 'states')
        table = table[table['state'].isin(wanted_states)]
    wanted_columns = utilities.to_names(columns)
    if wanted_columns:
        _check(wanted_columns, pd.Series(table.columns), 'columns')
        keys = [c for c in ('data_year', 'state') if c not in wanted_columns]
        table = table[[*keys, *wanted_columns]]
    return table.reset_index(drop = True)


""" Private Functions """


def _check(wanted: Sequence[Any], found: pd.Series, kind: str) -> None:
    """Raises an error if some of `wanted` are not in `found`.

    Args:
        wanted: the years, states, or columns asked for.
        found: the values that the estimates have.
        kind: what they are ("years", "states", or "columns").

    Raises:
        ValueError: if some are not found.

    """
    present = set(found.dropna().unique())
    missing = [w for w in wanted if w not in present]
    if missing:
        message = f'the SRS estimates have no {kind} {missing}'
        raise ValueError(message)


def _download_or_saved(folder: pathlib.Path | str | None) -> pathlib.Path:
    """Returns the CDE's latest file, or the latest saved if that fails.

    Args:
        folder: the data folder, or `None` for
            `crimepy.utilities.data_folder()`.

    Raises:
        requests.RequestException: if the CDE cannot be reached and no file
            was saved.
        ValueError: if the CDE has no recent file and none was saved.

    Returns:
        The path of the file.

    """
    try:
        return download(folder)
    except (requests.RequestException, ValueError) as error:
        try:
            path = _latest_file(folder)
        except FileNotFoundError:
            raise error from None
        logger.warning(
            f'the latest SRS estimates could not be downloaded ({error}), so '
            f'{path} is used')
        return path


def _latest_file(folder: pathlib.Path | str | None) -> pathlib.Path:
    """Returns the file of estimates with the latest years that was saved.

    Args:
        folder: the data folder, or `None` for
            `crimepy.utilities.data_folder()`.

    Raises:
        FileNotFoundError: if no file of estimates was saved.

    Returns:
        The path of the file.

    """
    raw = estimates_path('', folder)
    saved = [
        (int(matched.group(2)), int(matched.group(1)), path)
        for path in (raw.iterdir() if raw.is_dir() else [])
        if path.is_file() and (matched := _FILE_NAME.match(path.name))]
    if not saved:
        message = (
            f'no SRS estimates were downloaded to {raw}: load them with '
            f'fetch = True')
        raise FileNotFoundError(message)
    return max(saved)[2]


def _read(path: pathlib.Path) -> pd.DataFrame:
    """Reads a file of estimates and makes it a table for analysis.

    The CDE has sent the file as text and as an Excel workbook (with a ".csv"
    name), so its first bytes say which it is.

    Args:
        path: the file.

    Returns:
        The table, sorted by year and with the nation before the states.

    """
    with open(path, 'rb') as stream:
        start = stream.read(len(_ZIP_MAGIC))
    if start == _ZIP_MAGIC:
        table = pd.read_excel(path)
    else:
        table = pd.read_csv(path, encoding = 'utf-8-sig')
    table = table.rename(columns = _RENAMED)
    state = table['state'].astype('string').str.strip().fillna('')
    nation = (state == '').to_numpy(dtype = bool)
    table.loc[nation, 'state'] = NATION
    table.loc[nation, 'state_name'] = _NATION_NAME
    for column in ('state', 'state_name', 'caveats'):
        # The names of the states since 2022 begin with blanks in the file.
        table[column] = table[column].astype('string').str.strip()
    for column in ('data_year', 'population', *COUNT_COLUMNS):
        table[column] = pd.to_numeric(table[column]).astype('Int64')
    table = pd.concat([table, _missing_nation(table)], ignore_index = True)
    table['_nation'] = table['state'] != NATION
    table = table.sort_values(['data_year', '_nation', 'state'])
    return table.drop(columns = '_nation').reset_index(drop = True)


def _missing_nation(table: pd.DataFrame) -> pd.DataFrame:
    """Returns rows of the nation for the years that have only states.

    The CDE's file leaves out the nation in some years (2017 to 2020 in the
    file for 1979 to 2025). Since 1999, the FBI's estimate for the nation is
    the sum of its estimates for the states and the District of Columbia
    (but for violent crime in 2013 to 2015, when the nation counted rape by
    its legacy definition and the states by its revised one), so the missing
    rows are those sums.

    Args:
        table: the estimates, with "US" as the "state" of the nation.

    Returns:
        A row for each year without the nation, with the sums of the
            population and counts of its states, and a caveat saying so.

    """
    columns = ['population', *COUNT_COLUMNS]
    has_nation = table.loc[table['state'] == NATION, 'data_year']
    states = table[~table['data_year'].isin(has_nation)]
    if states.empty:
        return table.iloc[:0]
    # A sum that lacks a state is missing, rather than too low.
    grouped = states.groupby('data_year')[columns]
    sums = grouped.sum().where(
        grouped.count().eq(grouped.size(), axis = 'index'))
    rows = sums.astype('Int64').reset_index()
    rows['state'] = pd.array([NATION] * len(rows), dtype = 'string')
    rows['state_name'] = pd.array(
        [_NATION_NAME] * len(rows), dtype = 'string')
    rows['caveats'] = pd.array([_SUMMED] * len(rows), dtype = 'string')
    return rows[table.columns]
