"""The command line interface of crimepy.

```sh
crimepy nibrs years
crimepy nibrs status
crimepy nibrs download 2021-2023
crimepy nibrs convert 2015-2023 --workers 4
crimepy nibrs export victims 2022 --states DE --output victims.csv
crimepy srs download
crimepy srs export 1985-2025 --states US --output nation.csv
crimepy project study.ini --export
```

`status` lists the years that are saved. `export` writes a table of the master
files (such as "agencies") or a built table (such as "incidents"; see
`crimepy.nibrs.tables`) to a csv or parquet file, downloading and converting
the years first if needed, or writes the FBI's SRS estimates. `project` runs an `amos` project from a settings file.

Contents:
    main: runs the command line interface.

"""

from __future__ import annotations

import argparse
import logging
import pathlib
import sys
from collections.abc import Sequence

import pandas as pd

from . import nibrs, srs

logger = logging.getLogger(__name__)

# The types of files that tables are exported to.
_SUFFIXES: tuple[str, ...] = ('.csv', '.parquet')

""" Public Functions """


def main(arguments: Sequence[str] | None = None) -> int:
    """Runs the command line interface.

    Args:
        arguments: the arguments, without the program's name. Defaults to
            `None`, in which case they are those that the program was called
            with.

    Returns:
        The exit status: 0 if the command succeeded, 1 if there was no
            command, and 2 if it failed (such as for a year that the FBI does
            not have), with the reason printed.

    """
    parser = _parser()
    parsed = parser.parse_args(arguments)
    if not hasattr(parsed, 'run'):
        parser.print_help()
        return 1
    if parsed.run is _project:
        # An error in a project may be in its settings or its own code, so
        # where it happened is shown.
        return int(_project(parsed))
    try:
        return int(parsed.run(parsed) or 0)
    except (KeyError, OSError, ValueError) as error:
        logger.debug('the command failed', exc_info = True)
        # The text of a `KeyError` is its message in quotation marks.
        reason = error.args[0] if isinstance(error, KeyError) else error
        print(f'crimepy: error: {reason}', file = sys.stderr)
        return 2


""" Private Functions """


def _parser() -> argparse.ArgumentParser:
    """Returns the parser of the command line arguments.

    Returns:
        The parser, with a subcommand for each command, each of which sets
            "run" to the function that runs it.

    """
    parser = argparse.ArgumentParser(
        prog = 'crimepy',
        description = (
            'Download, combine, munge, analyze, and plot crime data.'))
    commands = parser.add_subparsers(title = 'commands')
    _add_nibrs(commands.add_parser(
        'nibrs', help = 'work with NIBRS master files'))
    _add_srs(commands.add_parser(
        'srs', help = 'work with SRS estimates of crime'))
    project = commands.add_parser(
        'project', help = 'run an amos project from a settings file')
    project.add_argument('settings', type = pathlib.Path)
    project.add_argument(
        '--export', action = 'store_true',
        help = 'export the results to a folder named for the run')
    project.set_defaults(run = _project)
    return parser


def _add_nibrs(parser: argparse.ArgumentParser) -> None:
    """Adds the commands for NIBRS data to `parser`.

    Args:
        parser: the parser of the "nibrs" command.

    """
    tasks = parser.add_subparsers(
        title = 'NIBRS commands', dest = 'task', required = True)

    years = tasks.add_parser('years', help = 'list the years the FBI has')
    years.set_defaults(run = _years)

    status = tasks.add_parser(
        'status', help = 'list the years that are saved')
    _add_folder(status)
    status.set_defaults(run = _status)

    download = tasks.add_parser('download', help = 'download master files')
    _add_years(download)
    _add_folder(download)
    download.add_argument(
        '--overwrite', action = 'store_true',
        help = 'download files that were downloaded before')
    download.set_defaults(run = _download)

    convert = tasks.add_parser(
        'convert', help = 'convert master files to parquet files')
    _add_years(convert)
    _add_folder(convert)
    convert.add_argument(
        '--tables', nargs = '+', default = None,
        help = 'the tables to convert (all of them by default)')
    convert.add_argument(
        '--overwrite', action = 'store_true',
        help = 'convert tables that were converted before')
    convert.add_argument(
        '--workers', type = int, default = None,
        help = 'the number of years to convert at once (1 by default), each '
        'of which needs about 1 GB of memory')
    convert.set_defaults(run = _convert)

    export = tasks.add_parser(
        'export', help = 'write a table to a csv or parquet file')
    export.add_argument(
        'table',
        choices = sorted({*nibrs.layouts.SEGMENTS, *nibrs.tables.BUILDERS}),
        help = 'the table to write')
    _add_years(export)
    _add_folder(export)
    _add_states(export)
    export.add_argument(
        '--codes', action = 'store_true',
        help = 'keep codes instead of replacing them with labels')
    _add_output(export)
    export.set_defaults(run = _export)


def _add_srs(parser: argparse.ArgumentParser) -> None:
    """Adds the commands for SRS estimates to `parser`.

    Args:
        parser: the parser of the "srs" command.

    """
    tasks = parser.add_subparsers(
        title = 'SRS commands', dest = 'task', required = True)

    download = tasks.add_parser(
        'download', help = 'download the latest file of estimates')
    _add_folder(download)
    download.add_argument(
        '--overwrite', action = 'store_true',
        help = 'download the file even if it was downloaded before')
    download.set_defaults(run = _download_estimates)

    export = tasks.add_parser(
        'export', help = 'write the estimates to a csv or parquet file')
    export.add_argument(
        'years', nargs = '*',
        help = 'years or ranges of years, such as 1985-2025 (every year by '
        'default)')
    _add_folder(export)
    _add_states(export)
    export.add_argument(
        '--columns', nargs = '+', default = None,
        help = 'the columns to keep besides data_year and state')
    export.add_argument(
        '--offline', action = 'store_true',
        help = 'use the latest file that was downloaded before')
    _add_output(export)
    export.set_defaults(run = _export_estimates)


def _add_output(parser: argparse.ArgumentParser) -> None:
    """Adds the "--output" argument to `parser`.

    Args:
        parser: the parser of a command that writes a table.

    """
    parser.add_argument(
        '--output', required = True, type = pathlib.Path,
        help = 'the file to write (.csv or .parquet)')


def _add_states(parser: argparse.ArgumentParser) -> None:
    """Adds the "--states" argument to `parser`.

    Args:
        parser: the parser of a command that can keep some states.

    """
    parser.add_argument(
        '--states', nargs = '+', default = None,
        help = 'postal abbreviations of the states to keep')


def _add_folder(parser: argparse.ArgumentParser) -> None:
    """Adds the "--folder" argument to `parser`.

    Args:
        parser: the parser of a command that uses the data folder.

    """
    parser.add_argument(
        '--folder', type = pathlib.Path, default = None,
        help = 'the data folder (by default, the "crime" folder of the data '
        'folder of amos\'s workspace, beside the "code" folder)')


def _add_years(parser: argparse.ArgumentParser) -> None:
    """Adds the "years" argument to `parser`.

    Args:
        parser: the parser of a command that takes years.

    """
    parser.add_argument(
        'years', nargs = '+',
        help = 'years or ranges of years, such as 2022 or 2015-2023')


def _check_output(path: pathlib.Path) -> None:
    """Checks that a table can be written to a file of this type.

    This is done before the table is loaded, which can take a while.

    Args:
        path: the file to write.

    Raises:
        ValueError: if it is not a csv or parquet file.

    """
    if path.suffix.lower() not in _SUFFIXES:
        message = 'the output must be a .csv or .parquet file'
        raise ValueError(message)


def _convert(arguments: argparse.Namespace) -> int:
    """Converts master files to parquet files.

    Args:
        arguments: the parsed arguments of the "convert" command.

    Returns:
        The exit status, 0.

    """
    converted = nibrs.convert(
        arguments.years, arguments.folder, tables = arguments.tables,
        overwrite = arguments.overwrite, workers = arguments.workers)
    for year, paths in converted.items():
        folder = next(iter(paths.values())).parent
        print(f'{year}: {len(paths)} tables in {folder}')
    return 0


def _download(arguments: argparse.Namespace) -> int:
    """Downloads master files.

    Args:
        arguments: the parsed arguments of the "download" command.

    Returns:
        The exit status, 0.

    """
    for path in nibrs.download(
        arguments.years, arguments.folder, overwrite = arguments.overwrite):
        print(path)
    return 0


def _download_estimates(arguments: argparse.Namespace) -> int:
    """Downloads the latest file of SRS estimates.

    Args:
        arguments: the parsed arguments of the "srs download" command.

    Returns:
        The exit status, 0.

    """
    print(srs.download(arguments.folder, overwrite = arguments.overwrite))
    return 0


def _export(arguments: argparse.Namespace) -> int:
    """Writes a table of NIBRS data to a csv or parquet file.

    Args:
        arguments: the parsed arguments of the "nibrs export" command.

    Returns:
        The exit status, 0.

    """
    _check_output(arguments.output)
    decode = not arguments.codes
    if arguments.table in nibrs.tables.BUILDERS:
        data = nibrs.tables.build(
            arguments.table, arguments.years, states = arguments.states,
            folder = arguments.folder, decode = decode).data
    else:
        data = nibrs.load_frame(
            arguments.table, arguments.years, states = arguments.states,
            folder = arguments.folder, decode = decode)
    _save(data, arguments.output)
    return 0


def _export_estimates(arguments: argparse.Namespace) -> int:
    """Writes the SRS estimates to a csv or parquet file.

    Args:
        arguments: the parsed arguments of the "srs export" command.

    Returns:
        The exit status, 0.

    """
    _check_output(arguments.output)
    data = srs.load_frame(
        arguments.years or None, states = arguments.states,
        columns = arguments.columns, folder = arguments.folder,
        fetch = not arguments.offline)
    _save(data, arguments.output)
    return 0


def _project(arguments: argparse.Namespace) -> int:
    """Runs an amos project from a settings file.

    Args:
        arguments: the parsed arguments of the "project" command.

    Returns:
        The exit status, 0.

    """
    import amos  # noqa: PLC0415

    project = amos.Project.create(arguments.settings)
    if arguments.export:
        print(project.export())
    print(project.result)
    return 0


def _save(data: pd.DataFrame, path: pathlib.Path) -> None:
    """Writes a table to a csv or parquet file, making its folder.

    Args:
        data: the table.
        path: the file to write.

    """
    path.parent.mkdir(parents = True, exist_ok = True)
    if path.suffix.lower() == '.csv':
        data.to_csv(path, index = False)
    else:
        data.to_parquet(path, index = False)
    print(f'wrote {len(data):,} rows to {path}')


def _status(arguments: argparse.Namespace) -> int:
    """Lists the years of NIBRS data that are saved.

    Args:
        arguments: the parsed arguments of the "status" command.

    Returns:
        The exit status, 0.

    """
    saved = nibrs.saved_years(arguments.folder)
    print(
        saved.to_string(index = False) if len(saved)
        else 'no years are saved')
    return 0


def _years(arguments: argparse.Namespace) -> int:  # noqa: ARG001
    """Lists the years of NIBRS master files that the FBI has.

    Args:
        arguments: the parsed arguments of the "years" command, which are
            not used.

    Returns:
        The exit status, 0.

    """
    found = nibrs.available_years()
    print(f'{found[0]}-{found[-1]}')
    return 0
