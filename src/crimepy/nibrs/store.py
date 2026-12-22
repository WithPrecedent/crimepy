"""Converts NIBRS master files to parquet files and loads tables from them.

A master file is read and parsed once by `convert`, which saves each table
of the year as a parquet file in the "nibrs/tables/{year}" folder of the data
folder. `load` then reads any table of any years from those files, keeping
only the states and columns asked for, which takes seconds instead of the
minutes that parsing a master file takes. `load` downloads and converts the
years that are missing, so it is usually the only function needed. It
returns an `amos.Dataset`, whose `data` is the table:

```python
import crimepy

victims = crimepy.nibrs.load('victims', years = '2021-2023', states = 'DE')
victims.data.head()
```

Contents:
    convert: converts the master files of years to parquet files.
    load: loads a table of years into an `amos.Dataset`.
    load_frame: loads a table of years into a `pandas` data frame.
    load_tables: loads several tables of years.
    saved_years: lists the years that were downloaded and converted.
    table_path: returns where a table of a year is saved.

"""

from __future__ import annotations

import logging
import multiprocessing
import pathlib
import re
import sys
from collections.abc import Sequence
from concurrent import futures
from typing import Any, TypeAlias

import amos
import pandas as pd
import pyarrow.dataset as ds
import pyarrow.parquet as pq

from .. import options, utilities
from . import cde, codes, layouts, munge, reader

logger = logging.getLogger(__name__)

# The name of a downloaded master file, with its year.
_MASTER_NAME: re.Pattern[str] = re.compile(r'^nibrs-(\d{4})\.zip$')
# The master file of a year to convert: the year, the names of its tables to
# save, and the path of each table.
_Job: TypeAlias = tuple[int, list[str], dict[str, pathlib.Path]]


""" Public Functions """


def table_path(
    table: str,
    year: int,
    folder: pathlib.Path | str | None = None) -> pathlib.Path:
    """Returns where a table of a year is saved.

    Args:
        table: the name of the table (such as "victims").
        year: the year.
        folder: the data folder. Defaults to `None`, in which case it is
            `crimepy.utilities.data_folder()`.

    Returns:
        The path of the parquet file, which may not exist yet.

    """
    tables = utilities.data_folder(folder) / 'nibrs' / 'tables'
    return tables / str(int(year)) / f'{table}.parquet'


def convert(
    years: Any,
    folder: pathlib.Path | str | None = None,
    *,
    tables: Sequence[str] | str | None = None,
    overwrite: bool = False,
    progress: bool = True,
    chunk_size: int | None = None,
    workers: int | None = None) -> dict[int, dict[str, pathlib.Path]]:
    """Converts the NIBRS master files of years to parquet files.

    Master files that have not been downloaded are downloaded first. Tables
    that were converted before are skipped unless `overwrite` is true, and a
    year whose tables were all converted before is not read again. A table
    that was converted by a version of `crimepy` that gave it other columns is
    converted again.

    Each year takes one core for minutes, so many years are converted faster
    with more `workers`. Files are still downloaded one at a time, while the
    years before them are converted. A script that uses more than one worker
    must call this function under `if __name__ == '__main__':`, since each
    worker is a process that imports the script.

    Args:
        years: a year, years, or a range of years (see
            `crimepy.utilities.to_years`).
        folder: the data folder. Defaults to `None`, in which case it is
            `crimepy.utilities.data_folder()`.
        tables: the tables to convert. Defaults to `None`, which converts
            them all.
        overwrite: whether to convert tables that were converted before (and
            to download their master files again). Defaults to `False`.
        progress: whether to show progress. Defaults to `True`.
        chunk_size: the number of records to parse at once. Defaults to
            `None`, in which case it is `crimepy.options.CHUNK_SIZE`.
        workers: the number of years to convert at once. Each worker needs
            its own memory for a chunk of records (about 1 GB). Defaults to
            `None`, in which case it is `crimepy.options.WORKERS`.

    Raises:
        ValueError: if there are no years, or `workers` is less than 1.

    Returns:
        For each year, the path of each table's parquet file.

    """
    names = reader._wanted(tables)
    wanted = utilities.to_years(years)
    if not wanted:
        message = 'there are no years to convert'
        raise ValueError(message)
    workers = options.WORKERS if workers is None else workers
    if workers < 1:
        message = f'workers must be at least 1, not {workers}'
        raise ValueError(message)
    converted = {}
    jobs: list[_Job] = []
    for year in wanted:
        paths = {n: table_path(n, year, folder) for n in names}
        missing = [
            n for n, p in paths.items() if overwrite or not _is_current(n, p)]
        if missing:
            jobs.append((year, missing, paths))
        converted[year] = paths
    if min(workers, len(jobs)) > 1:
        _convert_together(
            jobs, folder, overwrite, progress, chunk_size,
            min(workers, len(jobs)))
    else:
        for year, missing, paths in jobs:
            master = _master(year, folder, overwrite, progress)
            _write(master, year, missing, paths, progress, chunk_size)
    return converted


def load(
    table: str,
    years: Any,
    *,
    folder: pathlib.Path | str | None = None,
    states: Sequence[str] | str | None = None,
    columns: Sequence[str] | None = None,
    decode: bool = True,
    fetch: bool = True,
    progress: bool = True,
    label: str | None = None,
    task: str | None = None,
    groups: Sequence[str] | str | None = None) -> amos.Dataset:
    """Loads a table of NIBRS data for years into an `amos.Dataset`.

    The years are stacked into one table, with "data_year" saying which
    master file each row came from. The table is the dataset's `data`.

    Args:
        table: the name of the table (see `load_frame`).
        years: a year, years, or a range of years (see
            `crimepy.utilities.to_years`).
        folder: the data folder. Defaults to `None`, in which case it is
            `crimepy.utilities.data_folder()`.
        states: postal abbreviations (such as "DE") or numeric state codes
            of the states to keep. Defaults to `None`, which keeps every
            state.
        columns: the columns to load. Defaults to `None`, which loads them
            all.
        decode: whether to replace codes with their labels. Defaults to
            `True`.
        fetch: whether to download and convert years that have not been
            converted. Defaults to `True`.
        progress: whether to show the progress of downloads and conversions.
            Defaults to `True`.
        label: the column that models predict. Defaults to `None`.
        task: "classify" or "regress". Defaults to `None`, in which case
            `amos` infers it from the label.
        groups: columns that identify groups of rows (such as "ori").
            Defaults to `None`.

    Returns:
        The dataset.

    """
    frame = load_frame(
        table, years, folder = folder, states = states, columns = columns,
        decode = decode, fetch = fetch, progress = progress)
    return amos.Dataset.create(
        frame, label = label, task = task,
        groups = utilities.to_names(groups) or None)


def load_frame(
    table: str,
    years: Any,
    *,
    folder: pathlib.Path | str | None = None,
    states: Sequence[str] | str | None = None,
    columns: Sequence[str] | None = None,
    decode: bool = True,
    fetch: bool = True,
    progress: bool = True) -> pd.DataFrame:
    """Loads a table of NIBRS data for years into a `pandas` data frame.

    The years are stacked into one table, with "data_year" saying which
    master file each row came from. `load` returns the same table as an
    `amos.Dataset`.

    Args:
        table: the name of the table: "administrative", "offenses",
            "properties", "victims", "offenders", "arrestees",
            "group_b_arrests", "window_clearances", "window_properties",
            "window_arrestees", or "agencies".
        years: a year, years, or a range of years (see
            `crimepy.utilities.to_years`).
        folder: the data folder. Defaults to `None`, in which case it is
            `crimepy.utilities.data_folder()`.
        states: postal abbreviations (such as "DE") or numeric state codes
            of the states to keep. Defaults to `None`, which keeps every
            state.
        columns: the columns to load. Defaults to `None`, which loads them
            all. Columns that `crimepy.nibrs.munge.prepare` adds (such as
            "state") are added if the columns they come from are loaded.
        decode: whether to replace codes with their labels. Defaults to
            `True`.
        fetch: whether to download and convert years that have not been
            converted. Defaults to `True`.
        progress: whether to show the progress of downloads and conversions.
            Defaults to `True`.

    Raises:
        FileNotFoundError: if a year has not been converted and `fetch` is
            false.
        KeyError: if a column is not in the table.
        ValueError: if there are no years or a state is not known.

    Returns:
        The table.

    """
    schema = reader.schema(table)
    # These are checked first, since downloading a year takes a while.
    kept = reader._state_codes(states)
    if columns is not None:
        columns = utilities.to_names(columns)
        unknown = [c for c in columns if c not in schema.names]
        if unknown:
            message = f'{table!r} has no columns {unknown}'
            raise KeyError(message)
    paths = _ready(table, years, folder, fetch, progress)
    dataset = ds.dataset(
        [str(p) for p in paths], schema = schema, format = 'parquet')
    condition = (
        ds.field('state_code').isin([c.decode() for c in kept])
        if kept else None)
    loaded = dataset.to_table(
        columns = list(columns) if columns is not None else None,
        filter = condition)
    return munge.prepare(munge.to_pandas(loaded), table, decode = decode)


def load_tables(
    tables: Sequence[str] | str | None,
    years: Any,
    **kwargs: Any) -> dict[str, amos.Dataset]:
    """Loads several tables of NIBRS data for years.

    Args:
        tables: the names of the tables (see `load_frame`). `None` loads them
            all.
        years: a year, years, or a range of years.
        **kwargs: arguments for `load` (except "columns").

    Returns:
        A dataset of each table, by name.

    """
    return {
        name: load(name, years, **kwargs)
        for name in reader._wanted(tables)}


def saved_years(folder: pathlib.Path | str | None = None) -> pd.DataFrame:
    """Lists the years of NIBRS data that were downloaded and converted.

    Args:
        folder: the data folder. Defaults to `None`, in which case it is
            `crimepy.utilities.data_folder()`.

    Returns:
        A table with one row for each year: "data_year", "downloaded"
            (whether its master file is saved), "converted" (the number of
            its tables that are ready to load), "outdated" (the number of its
            tables that were converted by a version of `crimepy` with other
            columns, and will be converted again when they are loaded), and
            "megabytes" (the size of all of its files).

    """
    raw = cde.master_path(0, folder).parent
    converted = table_path('agencies', 0, folder).parents[1]
    masters = {
        int(matched.group(1)): path
        for path in (raw.iterdir() if raw.is_dir() else [])
        if (matched := _MASTER_NAME.match(path.name))}
    folders = {
        int(path.name): path
        for path in (converted.iterdir() if converted.is_dir() else [])
        if path.is_dir() and path.name.isdigit()}
    rows = []
    for year in sorted({*masters, *folders}):
        tables = {
            n: p for n in layouts.SEGMENTS
            if (p := table_path(n, year, folder)).is_file()}
        ready = sum(_is_current(n, p) for n, p in tables.items())
        files = list(tables.values())
        if year in masters:
            files.append(masters[year])
        rows.append({
            'data_year': year,
            'downloaded': year in masters,
            'converted': ready,
            'outdated': len(tables) - ready,
            'megabytes': round(sum(f.stat().st_size for f in files) / 1e6, 1)})
    return pd.DataFrame(rows, columns = [
        'data_year', 'downloaded', 'converted', 'outdated', 'megabytes'])


""" Private Functions """


def _convert_together(
    jobs: list[_Job],
    folder: pathlib.Path | str | None,
    overwrite: bool,
    progress: bool,
    chunk_size: int | None,
    workers: int) -> None:
    """Converts several master files at once, each in its own process.

    Args:
        jobs: the years to convert, with their tables and paths.
        folder: the data folder.
        overwrite: whether to download master files again.
        progress: whether to show when each year is done.
        chunk_size: the number of records to parse at once.
        workers: the number of processes.

    """
    # New processes are started, rather than copies of this one, since copying
    # a process that has threads (as `pyarrow` makes) can leave it stuck.
    context = multiprocessing.get_context('spawn')
    size = chunk_size or options.CHUNK_SIZE
    with futures.ProcessPoolExecutor(workers, mp_context = context) as pool:
        running = {}
        try:
            for year, names, paths in jobs:
                master = _master(year, folder, overwrite, progress)
                future = pool.submit(
                    _write, master, year, names, paths, False, size)
                running[future] = year
            for future in futures.as_completed(running):
                future.result()
                if progress:
                    print(
                        f'nibrs-{running[future]}: converted',
                        file = sys.stderr)
        except BaseException:
            pool.shutdown(wait = False, cancel_futures = True)
            raise



def _is_current(table: str, path: pathlib.Path) -> bool:
    """Returns whether a table was converted with its present columns.

    Args:
        table: the name of the table.
        path: where the table's parquet file is saved.

    Returns:
        Whether the file exists and has the columns and types that this
            version of crimepy gives the table.

    """
    return path.is_file() and pq.read_schema(path).equals(reader.schema(table))


def _master(
    year: int,
    folder: pathlib.Path | str | None,
    overwrite: bool,
    progress: bool) -> pathlib.Path:
    """Returns the master file of a year, downloading it if needed.

    Args:
        year: the year.
        folder: the data folder.
        overwrite: whether to download a file that was downloaded before.
        progress: whether to show the progress of the download.

    Returns:
        The path of the master file.

    """
    master = cde.master_path(year, folder)
    if overwrite or not master.is_file():
        cde.download(year, folder, overwrite = overwrite, progress = progress)
    return master


def _ready(
    table: str,
    years: Any,
    folder: pathlib.Path | str | None,
    fetch: bool,
    progress: bool) -> list[pathlib.Path]:
    """Returns the files of a table, converting the years that lack one.

    Args:
        table: the name of the table.
        years: the years.
        folder: the data folder.
        fetch: whether to download and convert years that have not been
            converted.
        progress: whether to show the progress of downloads and conversions.

    Raises:
        FileNotFoundError: if a year has not been converted and `fetch` is
            false.
        ValueError: if there are no years.

    Returns:
        The path of the table's parquet file of each year.

    """
    wanted = utilities.to_years(years)
    if not wanted:
        message = 'there are no years to load'
        raise ValueError(message)
    paths = [table_path(table, year, folder) for year in wanted]
    lacking = [
        y for y, p in zip(wanted, paths, strict = True)
        if not _is_current(table, p)]
    if lacking and not fetch:
        message = (
            f'the {table} of {lacking} have not been converted (or were by a '
            f'version of crimepy with other columns): use '
            f'crimepy.nibrs.convert({lacking}) or fetch = True')
        raise FileNotFoundError(message)
    if lacking:
        convert(lacking, folder, progress = progress)
    return paths


def _states_of(
    path: pathlib.Path,
    states: Sequence[str] | str | None) -> list[Any]:
    """Returns the states to load one at a time from a table of one year.

    Args:
        path: the table's parquet file.
        states: the states to keep, or `None` for every state.

    Returns:
        The numeric code of each state that has records, in the order of the
            table. If a record has no known state, it is `states` itself, in
            a list, so that all of them are loaded at once and none is lost.

    """
    column = pq.read_table(path, columns = ['state_code'])['state_code']
    found: list[Any] = column.unique().to_pylist()
    kept = {c.decode() for c in reader._state_codes(states)}
    if kept:
        return [c for c in found if c in kept]
    if any(c not in codes.STATE_ABBREVIATIONS for c in found):
        return [states]
    return found


def _write(
    master: pathlib.Path,
    year: int,
    names: list[str],
    paths: dict[str, pathlib.Path],
    progress: bool,
    chunk_size: int | None) -> None:
    """Parses a master file and saves its tables as parquet files.

    Each table is written to a temporary file, which replaces the table's
    file only when the whole master file has been read, so an interrupted
    conversion leaves nothing that looks finished.

    Args:
        master: path of the master file.
        year: the year of the master file.
        names: the tables to save.
        paths: where to save each table.
        progress: whether to show how many records have been read.
        chunk_size: the number of records to parse at once.

    """
    partial = {n: paths[n].with_name(f'{paths[n].name}.part') for n in names}
    writers: dict[str, pq.ParquetWriter] = {}

    def show(count: int) -> None:
        """Shows how many records have been read.

        Args:
            count: the number of records read so far.

        """
        print(
            f'\rnibrs-{year}: {count:,} records read', end = '',
            file = sys.stderr, flush = True)

    try:
        for chunk in reader.tables(
            master, names, year = year, chunk_size = chunk_size,
            progress = show if progress else None):
            for name, table in chunk.items():
                if name not in writers:
                    partial[name].parent.mkdir(parents = True, exist_ok = True)
                    writers[name] = pq.ParquetWriter(
                        partial[name], reader.schema(name),
                        compression = 'zstd')
                writers[name].write_table(table)
    finally:
        for writer in writers.values():
            writer.close()
    if progress:
        print(file = sys.stderr)
    for name in names:
        if name not in writers:
            partial[name].parent.mkdir(parents = True, exist_ok = True)
            pq.write_table(reader.schema(name).empty_table(), partial[name])
        partial[name].replace(paths[name])
        logger.info(f'saved {paths[name]}')
