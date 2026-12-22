"""Downloads NIBRS master files from the FBI's Crime Data Explorer.

The Crime Data Explorer (CDE) has a master file of NIBRS data for each year
from 1991, and one for the current year to date. Each is a zip archive (from
about 25 MB for 1991 to about 600 MB for recent years) of one fixed-width
text file, which `crimepy.cde.download` gets.

Downloads are saved as "nibrs-{year}.zip" in the "nibrs/raw" folder of the
data folder (`crimepy.utilities.data_folder()`, unless another is given). A
file that is already there is not downloaded again unless `overwrite` is
true.

Contents:
    available_years: returns the years of master files that the CDE has.
    download: downloads the master files of years.
    download_documentation: downloads the FBI's documentation of the files.
    master_path: returns where the master file of a year is saved.

"""

from __future__ import annotations

import logging
import pathlib
from typing import Any

from .. import cde as explorer
from .. import options, utilities

logger = logging.getLogger(__name__)

# The key of a year's master file in the CDE's bucket.
_KEY: str = 'master_files/nibrs/nibrs-{year}.zip'
# The key of the CDE's documentation of the master files.
_HELP_KEY: str = 'master_files/nibrs/nibrs-help.zip'
# The first year of NIBRS master files.
_FIRST_YEAR: int = 1991


""" Public Functions """


def available_years(*, timeout: float | None = None) -> list[int]:
    """Returns the years of NIBRS master files that the CDE has.

    The current year is left out, since its master file has only the months so
    far (`download` still downloads it if it is asked for). The FBI finishes
    the file of a year in the summer after it, so the last year may also
    change until then.

    Args:
        timeout: seconds to wait for the CDE. Defaults to `None`, in which
            case it is `crimepy.options.TIMEOUT`.

    Raises:
        requests.HTTPError: if the CDE refuses the request.

    Returns:
        Every year from the first to the last master file.

    """
    return list(range(_FIRST_YEAR, _last_year(timeout) + 1))


def master_path(
    year: int,
    folder: pathlib.Path | str | None = None) -> pathlib.Path:
    """Returns where the NIBRS master file of `year` is saved.

    Args:
        year: the year of the master file.
        folder: the data folder. Defaults to `None`, in which case it is
            `crimepy.utilities.data_folder()`.

    Returns:
        The path of the zip archive, which may not exist yet.

    """
    raw = utilities.data_folder(folder) / 'nibrs' / 'raw'
    return raw / f'nibrs-{int(year)}.zip'


def download(
    years: Any,
    folder: pathlib.Path | str | None = None,
    *,
    overwrite: bool = False,
    progress: bool = True,
    timeout: float | None = None) -> list[pathlib.Path]:
    """Downloads the NIBRS master files of `years` from the CDE.

    The master file of the current year has only the months so far, so a
    warning is logged if it is downloaded: download it again (with
    `overwrite`) and convert it again for the months after.

    Args:
        years: a year, years, or a range of years (see
            `crimepy.utilities.to_years`), such as 2022, [2019, 2020], or
            "2015-2023".
        folder: the data folder. Defaults to `None`, in which case it is
            `crimepy.utilities.data_folder()`.
        overwrite: whether to download a file that was downloaded before.
            Defaults to `False`.
        progress: whether to show how much of each file has been downloaded.
            Defaults to `True`.
        timeout: seconds to wait for the CDE. Defaults to `None`, in which
            case it is `crimepy.options.TIMEOUT`.

    Raises:
        ValueError: if a year has no master file.
        requests.HTTPError: if the CDE refuses a request.

    Returns:
        The paths of the zip archives, in the order of the years.

    """
    wanted = utilities.to_years(years)
    if not wanted:
        message = 'there are no years to download'
        raise ValueError(message)
    timeout = timeout or options.TIMEOUT
    # The CDE is only asked if a file is needed, so saved files work offline.
    needed = [
        y for y in wanted if overwrite or not master_path(y, folder).is_file()]
    missing = [
        y for y in needed
        if not explorer.exists(_KEY.format(year = y), timeout = timeout)]
    if missing:
        message = (
            f'the CDE has NIBRS master files for {_FIRST_YEAR} to '
            f'{_last_year(timeout)}, so there are none for {missing}')
        raise ValueError(message)
    if explorer.this_year() in needed:
        logger.warning(
            f'the master file of {explorer.this_year()} has only the months '
            f'so far, so download and convert it again for later ones')
    paths = []
    for year in wanted:
        path = master_path(year, folder)
        if path.is_file() and not overwrite:
            logger.info(f'{path} was downloaded before')
        else:
            explorer.download(
                _KEY.format(year = year), path, archive = True,
                progress = progress, timeout = timeout)
        paths.append(path)
    return paths


def download_documentation(
    folder: pathlib.Path | str | None = None,
    *,
    overwrite: bool = False,
    timeout: float | None = None) -> pathlib.Path:
    """Downloads the FBI's documentation of the NIBRS master files.

    The CDE's documentation is a zip archive with one PDF, a scan of the
    "NIBRS Flatfile Yearly Master Record Descriptions" (12/18/95), which
    `crimepy.nibrs.layouts` follows.

    Args:
        folder: the data folder. Defaults to `None`, in which case it is
            `crimepy.utilities.data_folder()`.
        overwrite: whether to download it again if it was downloaded before.
            Defaults to `False`.
        timeout: seconds to wait for the CDE. Defaults to `None`, in which
            case it is `crimepy.options.TIMEOUT`.

    Returns:
        The path of the zip archive.

    """
    path = master_path(0, folder).with_name('nibrs-help.zip')
    if overwrite or not path.is_file():
        explorer.download(
            _HELP_KEY, path, archive = True, timeout = timeout)
    return path


""" Private Functions """


def _last_year(timeout: float | None) -> int:
    """Returns the last year before this one that has a NIBRS master file.

    Args:
        timeout: seconds to wait for the CDE, or `None` for
            `crimepy.options.TIMEOUT`.

    Raises:
        requests.HTTPError: if the CDE refuses the request.
        ValueError: if the CDE has no recent NIBRS master file.

    Returns:
        The year.

    """
    return explorer.latest_year(
        _KEY, last = explorer.this_year() - 1, timeout = timeout)
