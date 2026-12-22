"""Downloads files from the FBI's Crime Data Explorer (CDE).

The CDE does not link to its files directly: it asks its own web service for
a link that works for about 15 minutes, and so does `crimepy`. `download` is
what `crimepy.nibrs` and `crimepy.srs` use to get their files. It downloads
with `amos.loaders.download_file`, so a download that stops (even one from an
earlier session) goes on from where it stopped, unless the CDE has replaced
the file since, and a file has its name only when all of it has arrived.

The CDE has no list of its files that a program can read (its pages have the
list in their code), but it gives no link to a file that it does not have, so
`exists` and `latest_year` find which files there are by asking for links.

Contents:
    download: downloads a file from the CDE's bucket.
    exists: returns whether the CDE has a file.
    latest_year: returns the latest year that the CDE has a file for.
    this_year: returns the current year.

"""

from __future__ import annotations

import dataclasses
import datetime as dt
import functools
import logging
import pathlib
import sys
import time
from collections.abc import Iterator
from typing import Any

import amos
import requests

from . import options

logger = logging.getLogger(__name__)

# The CDE's service that returns a temporary link to a file in its bucket.
_SIGNED_URL: str = 'https://cde.ucr.cjis.gov/LATEST/s3/signedurl'
# Years without a file that are tried before the latest file is given up on.
_YEARS_BACK: int = 5
# Bytes read from the server at a time.
_BLOCK: int = 1 << 20
# Tries in a row that download nothing new before a download gives up.
_ATTEMPTS: int = 5
# Seconds to wait after the first failure, about doubled after each one.
_PAUSE: float = 1.0
# Errors of a connection that broke, after which a download resumes.
_BROKEN: tuple[type[Exception], ...] = (
    requests.ConnectionError, requests.exceptions.ChunkedEncodingError,
    requests.Timeout)


""" Public Functions """


def download(
    key: str,
    path: pathlib.Path | str,
    *,
    archive: bool = False,
    progress: bool = False,
    timeout: float | None = None) -> pathlib.Path:
    """Downloads the file at `key` in the CDE's bucket to `path`.

    The CDE's links work for about 15 minutes, which is less than a slow
    connection needs for a recent NIBRS master file, so when the connection
    breaks (or the server fails), the download asks for a new link and
    resumes where it stopped. It gives up after `_ATTEMPTS` tries in a row
    that add nothing.

    Args:
        key: the key of the file in the CDE's bucket.
        path: where to save the file. A file that is already there is
            replaced once the new one has arrived.
        archive: whether the file must be a zip archive, so that a page that
            the CDE sends in its place (such as for an error) is not saved.
            Defaults to `False`.
        progress: whether to show how much has been downloaded. Defaults to
            `False`.
        timeout: seconds to wait for a server. Defaults to `None`, in which
            case it is `crimepy.options.TIMEOUT`.

    Raises:
        OSError: if the connection breaks `_ATTEMPTS` times in a row without
            downloading anything new, or the file cannot be saved.
        requests.HTTPError: if a server refuses a request.
        ValueError: if the CDE does not return a link, or the file should be
            a zip archive and is not.

    Returns:
        The path of the file.

    """
    path = pathlib.Path(path)
    timeout = timeout or options.TIMEOUT
    partial = path.with_name(f'{path.name}.part')
    session = _Session(path.name if progress else None)
    failures, furthest = 0, 0
    while True:
        try:
            amos.loaders.download_file(
                _signed_url(key, timeout), path, refresh = True,
                timeout = timeout, session = session, resume = True,
                required_member = '*' if archive else None)
        except OSError as error:
            if not _is_temporary(error):
                raise
            done = partial.stat().st_size if partial.is_file() else 0
            # Only bytes past the furthest point count as progress, since a
            # server that ignores ranges starts over each time.
            failures = 0 if done > furthest else failures + 1
            furthest = max(furthest, done)
            if failures >= _ATTEMPTS:
                raise
            logger.info(f'resuming {path.name} at {done:,} bytes')
            time.sleep(_PAUSE * (2 ** failures - 1))
        else:
            break
    if progress:
        print(file = sys.stderr)
    return path


def exists(key: str, *, timeout: float | None = None) -> bool:
    """Returns whether the CDE has the file at `key` in its bucket.

    Args:
        key: the key of the file in the CDE's bucket.
        timeout: seconds to wait for the CDE. Defaults to `None`, in which
            case it is `crimepy.options.TIMEOUT`.

    Raises:
        requests.HTTPError: if the CDE refuses the request.

    Returns:
        Whether the CDE gives a link to the file.

    """
    return _link(key, timeout or options.TIMEOUT) is not None


@functools.cache
def latest_year(
    pattern: str,
    *,
    last: int | None = None,
    timeout: float | None = None) -> int:
    """Returns the latest year that the CDE has a file for.

    The answer is kept for the rest of the session.

    Args:
        pattern: the key of the file in the CDE's bucket, with "{year}" in
            place of the year.
        last: the latest year to look for. Defaults to `None`, in which case
            it is the current year.
        timeout: seconds to wait for the CDE. Defaults to `None`, in which
            case it is `crimepy.options.TIMEOUT`.

    Raises:
        requests.HTTPError: if the CDE refuses the request.
        ValueError: if the CDE has no file for `last` or the `_YEARS_BACK`
            years before it.

    Returns:
        The year.

    """
    last = last or this_year()
    for year in range(last, last - _YEARS_BACK - 1, -1):
        if exists(pattern.format(year = year), timeout = timeout):
            return year
    message = (
        f'the CDE has no file named like {pattern!r} for '
        f'{last - _YEARS_BACK} to {last}')
    raise ValueError(message)


def this_year() -> int:
    """Returns the current year, whose files are not complete yet.

    Returns:
        The year.

    """
    return dt.datetime.now(tz = dt.UTC).year


""" Private Classes """


@dataclasses.dataclass
class _Session:
    """A session that says who `crimepy` is and can show progress.

    Args:
        name: the name of the file to show the progress of. Defaults to
            `None`, which shows none.

    """

    name: str | None = None

    """ Public Methods """

    def get(self, url: str, *, timeout: float, **kwargs: Any) -> Any:
        """Returns the response to a request.

        Args:
            url: the address of the request.
            timeout: seconds to wait for the server.
            **kwargs: other arguments for `requests.get`.

        Returns:
            The response, which shows its progress as it is read if the
                session has a name.

        """
        headers = {
            'User-Agent': options.USER_AGENT, **kwargs.pop('headers', {})}
        response = requests.get(
            url, headers = headers, timeout = timeout, **kwargs)
        if self.name is None:
            return response
        return _ShownResponse(response, self.name, headers.get('Range', ''))


@dataclasses.dataclass
class _ShownResponse:
    """A response that shows how much of its file has been downloaded.

    Everything but `iter_content` is that of the response.

    Args:
        response: the response of `requests`.
        name: the name of the file.
        requested: the "Range" header of the request (such as "bytes=9-"),
            or an empty string if the whole file was asked for.

    """

    response: Any
    name: str
    requested: str

    """ Public Methods """

    def iter_content(self, chunk_size: int) -> Iterator[bytes]:
        """Yields the content of the response, showing the progress.

        Args:
            chunk_size: the most bytes to yield at a time. Smaller blocks are
                read, so that the progress is shown more often.

        Yields:
            bytes: each block.

        """
        done = 0
        # A server that ignores the range sends the whole file again.
        if self.requested and self.response.status_code == 206:
            done = int(self.requested.removeprefix('bytes=').rstrip('-'))
        size = done + int(self.response.headers.get('Content-Length') or 0)
        size = size if size > done else 0
        for block in self.response.iter_content(
            chunk_size = min(chunk_size, _BLOCK)):
            done += len(block)
            _show(self.name, done, size)
            yield block

    """ Dunder Methods """

    def __getattr__(self, name: str) -> Any:
        """Returns an attribute of the response.

        Args:
            name: the name of the attribute.

        Returns:
            The attribute.

        """
        return getattr(self.response, name)


""" Private Functions """


def _is_temporary(error: OSError) -> bool:
    """Returns whether a download that failed may succeed if it is repeated.

    Args:
        error: the error of the download.

    Returns:
        `True` for a connection that broke, a file that did not all arrive,
            or a server's failure, and `False` for a request that the server
            refused or a file that cannot be saved (such as on a full disk).

    """
    if isinstance(error, requests.HTTPError):
        return error.response is not None and error.response.status_code >= 500
    # `amos` raises an `OSError` of its own if a file did not all arrive,
    # which, unlike those of the system, has no number.
    return isinstance(error, _BROKEN) or (
        type(error) is OSError and error.errno is None)


def _show(name: str, done: int, size: int) -> None:
    """Shows how much of a file has been downloaded.

    Args:
        name: name of the file.
        done: bytes downloaded so far.
        size: bytes in the file, or 0 if not known.

    """
    megabytes = done / 1e6
    if size:
        text = f'\r{name}: {megabytes:,.0f} of {size / 1e6:,.0f} MB'
    else:
        text = f'\r{name}: {megabytes:,.0f} MB'
    print(text, end = '', file = sys.stderr, flush = True)


def _link(key: str, timeout: float) -> str | None:
    """Returns a temporary link to the file at `key`, if there is one.

    Args:
        key: the key of the file in the CDE's bucket.
        timeout: seconds to wait for the CDE.

    Raises:
        requests.HTTPError: if the CDE refuses the request.
        ValueError: if the CDE's answer is not a collection of links.

    Returns:
        A link that works for about 15 minutes, or `None` if the CDE does not
            have the file.

    """
    response = _Session().get(
        _SIGNED_URL, params = {'key': key}, timeout = timeout)
    response.raise_for_status()
    links = response.json()
    if not isinstance(links, dict):
        message = f'the CDE did not return a link to {key!r}: {links!r}'
        raise ValueError(message)  # noqa: TRY004
    return str(links[key]) if links.get(key) else None


def _signed_url(key: str, timeout: float) -> str:
    """Returns a temporary link to the file at `key` in the CDE's bucket.

    Args:
        key: the key of the file in the CDE's bucket.
        timeout: seconds to wait for the CDE.

    Raises:
        requests.HTTPError: if the CDE refuses the request.
        ValueError: if the CDE does not have the file.

    Returns:
        A link that works for about 15 minutes.

    """
    link = _link(key, timeout)
    if link is None:
        message = f'the CDE has no file {key!r}'
        raise ValueError(message)
    return link
