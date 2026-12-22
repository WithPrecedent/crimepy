"""Tests of downloading files from the FBI's Crime Data Explorer.

The CDE is replaced with a small server in memory, which gives links to the
files it has, sends parts of files, and can break connections.

Contents:
    server: replaces the CDE for a test.
    test_download_gives_up_without_progress: checks giving up downloads.
    test_download_raises_refusals_at_once: checks requests that are refused.
    test_download_rejects_pages: checks answers that are not archives.
    test_download_resumes_with_new_links: checks resuming downloads.
    test_download_saves_files: checks saving downloads.
    test_download_shows_progress: checks what is shown.
    test_download_starts_over_if_range_is_ignored: checks restarting.
    test_download_starts_over_if_the_file_changed: checks replaced files.
    test_download_tries_again_after_server_errors: checks servers' errors.
    test_exists_and_latest_year: checks finding files.

"""

from __future__ import annotations

import dataclasses
import io
import pathlib
import zipfile
from collections.abc import Iterator
from typing import Any

import pytest
import requests

from crimepy import cde

""" Private Functions """


def _archive(text: str) -> bytes:
    """Returns a zip archive with one member, which is not compressed.

    Args:
        text: the text of the member.

    Returns:
        The archive's bytes.

    """
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        archive.writestr('member.txt', text)
    return stream.getvalue()


""" Private Classes """


@dataclasses.dataclass
class _Response:
    """A response of the server, of which only some bytes may arrive.

    Args:
        status_code: the status code.
        content: the content that the response says it has.
        headers: the headers.
        arrives: how many bytes arrive before the connection breaks. Defaults
            to `None`, in which case all of them do.
        links: what `json` returns. Defaults to `None`.

    """

    status_code: int
    content: bytes = b''
    headers: dict[str, str] = dataclasses.field(default_factory = dict)
    arrives: int | None = None
    links: Any = None

    """ Public Methods """

    def raise_for_status(self) -> None:
        """Raises an error if the status code is that of one.

        Raises:
            requests.HTTPError: if the status code is 400 or more.

        """
        if self.status_code >= 400:
            actual = requests.Response()
            actual.status_code = self.status_code
            raise requests.HTTPError(
                f'status {self.status_code}', response = actual)

    def json(self) -> Any:
        """Returns the links.

        Returns:
            The links.

        """
        return self.links

    def iter_content(self, chunk_size: int) -> Iterator[bytes]:
        """Yields the content, and breaks the connection if it should.

        Args:
            chunk_size: the size of each block.

        Yields:
            bytes: each block.

        Raises:
            requests.exceptions.ChunkedEncodingError: after the bytes that
                arrive, if they are not all of them.

        """
        sent = self.content[:self.arrives]
        for start in range(0, len(sent), chunk_size):
            yield sent[start:start + chunk_size]
        if self.arrives is not None:
            raise requests.exceptions.ChunkedEncodingError('broken')

    def close(self) -> None:
        """Does nothing, since there is no connection."""


@dataclasses.dataclass
class _Server:
    """The CDE's link service and bucket, in memory.

    Args:
        files: the contents of each file, by its key.
        breaks: how many bytes arrive before each connection to the bucket
            breaks, in order. Connections after these do not break.
        statuses: status codes of the first answers of the bucket, which
            have no content.
        ranges: whether the bucket sends parts of files. Defaults to `True`.

    """

    files: dict[str, bytes] = dataclasses.field(default_factory = dict)
    breaks: list[int] = dataclasses.field(default_factory = list)
    statuses: list[int] = dataclasses.field(default_factory = list)
    ranges: bool = True

    """ Initialization Methods """

    def __post_init__(self) -> None:
        """Starts the lists of links and requests."""
        self.links: list[str] = []
        self.asked: list[str | None] = []

    """ Public Methods """

    def get(
        self,
        url: str,
        headers: dict[str, str],
        timeout: float,
        params: dict[str, str] | None = None,
        **kwargs: Any) -> _Response:
        """Returns the answer to a request.

        Args:
            url: the address.
            headers: the headers of the request.
            timeout: seconds to wait, which must be set.
            params: the parameters of the request. Defaults to `None`.
            **kwargs: the other arguments of `requests.get`, which are not
                used.

        Returns:
            A new link for the link service, and otherwise the file (or part
                of it).

        """
        assert timeout
        assert 'crimepy' in headers['User-Agent']
        if url == cde._SIGNED_URL:
            key = params['key']
            self.links.append(f'https://bucket.test/{len(self.links)}?{key}')
            found = {key: self.links[-1]} if key in self.files else {}
            return _Response(200, links = found)
        assert url == self.links[-1]
        self.asked.append(headers.get('Range'))
        if self.statuses:
            return _Response(self.statuses.pop(0))
        content = self.files[url.partition('?')[2]]
        version = f'"{hash(content)}"'
        start, status = 0, 200
        if (self.ranges and 'Range' in headers
                and headers.get('If-Range') == version):
            start = int(headers['Range'].removeprefix('bytes=').rstrip('-'))
            status = 206
        part = content[start:]
        sent = {'Content-Length': str(len(part)), 'ETag': version}
        if status == 206:
            last = len(content) - 1
            sent['Content-Range'] = f'bytes {start}-{last}/{len(content)}'
        return _Response(
            status, part, sent, self.breaks.pop(0) if self.breaks else None)


""" Fixtures """


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> _Server:
    """Replaces the CDE with a server in memory.

    Args:
        monkeypatch: replaces attributes for the test.

    Returns:
        The server, with one file ("data.zip").

    """
    made = _Server({'data.zip': _archive('NIBRS' * 40)})
    monkeypatch.setattr(cde.requests, 'get', made.get)
    return made


""" Tests """


def test_download_saves_files(server: _Server, tmp_path: pathlib.Path) -> None:
    """Checks that a file is saved, and replaced when downloaded again.

    Args:
        server: the server in place of the CDE.
        tmp_path: the test's temporary folder.

    """
    path = tmp_path / 'raw' / 'data.zip'
    assert cde.download('data.zip', path, archive = True) == path
    assert path.read_bytes() == server.files['data.zip']
    server.files['data.zip'] = _archive('replaced')
    cde.download('data.zip', path, archive = True)
    assert path.read_bytes() == server.files['data.zip']
    with pytest.raises(ValueError, match = 'no file'):
        cde.download('other.zip', tmp_path / 'other.zip')


def test_download_resumes_with_new_links(
    server: _Server,
    tmp_path: pathlib.Path) -> None:
    """Checks that a broken download resumes with a new link.

    Args:
        server: the server in place of the CDE.
        tmp_path: the test's temporary folder.

    """
    server.breaks = [30, 50]
    path = tmp_path / 'data.zip'
    cde.download('data.zip', path, archive = True)
    assert path.read_bytes() == server.files['data.zip']
    assert len(server.links) == 3
    assert server.asked == [None, 'bytes=30-', 'bytes=80-']
    assert not path.with_name('data.zip.part').exists()


def test_download_starts_over_if_range_is_ignored(
    server: _Server,
    tmp_path: pathlib.Path) -> None:
    """Checks that a download starts over if the server ignores its range.

    Args:
        server: the server in place of the CDE.
        tmp_path: the test's temporary folder.

    """
    server.ranges = False
    server.breaks = [30]
    path = tmp_path / 'data.zip'
    cde.download('data.zip', path, archive = True)
    assert path.read_bytes() == server.files['data.zip']


def test_download_starts_over_if_the_file_changed(
    server: _Server,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path) -> None:
    """Checks that parts of two versions of a file are never joined.

    Args:
        server: the server in place of the CDE.
        monkeypatch: replaces attributes for the test.
        tmp_path: the test's temporary folder.

    """
    server.breaks = [30]
    replaced = _archive('SBRIN' * 40)
    monkeypatch.setattr(
        cde.time, 'sleep',
        lambda seconds: server.files.update({'data.zip': replaced}))
    path = tmp_path / 'data.zip'
    cde.download('data.zip', path, archive = True)
    assert path.read_bytes() == replaced


@pytest.mark.parametrize('ranges', [True, False])
def test_download_gives_up_without_progress(
    server: _Server,
    tmp_path: pathlib.Path,
    ranges: bool) -> None:
    """Checks that a download gives up after tries that add nothing.

    Args:
        server: the server in place of the CDE.
        tmp_path: the test's temporary folder.
        ranges: whether the server sends parts of files. One that does not
            sends the same bytes again each time, which adds nothing.

    """
    server.ranges = ranges
    server.breaks = [30, *([0] if ranges else [30]) * 20]
    path = tmp_path / 'data.zip'
    with pytest.raises(requests.exceptions.ChunkedEncodingError):
        cde.download('data.zip', path, archive = True)
    # The first try downloaded something, so it does not count.
    assert len(server.asked) == 1 + cde._ATTEMPTS
    assert not path.exists()


def test_download_raises_refusals_at_once(
    server: _Server,
    tmp_path: pathlib.Path) -> None:
    """Checks that a request that the server refuses is not repeated.

    Args:
        server: the server in place of the CDE.
        tmp_path: the test's temporary folder.

    """
    server.statuses = [403]
    with pytest.raises(requests.HTTPError):
        cde.download('data.zip', tmp_path / 'data.zip')
    assert len(server.asked) == 1


def test_download_tries_again_after_server_errors(
    server: _Server,
    tmp_path: pathlib.Path) -> None:
    """Checks that a request that the server failed at is repeated.

    Args:
        server: the server in place of the CDE.
        tmp_path: the test's temporary folder.

    """
    server.statuses = [503, 500]
    path = tmp_path / 'data.zip'
    cde.download('data.zip', path, archive = True)
    assert path.read_bytes() == server.files['data.zip']


def test_download_rejects_pages(
    server: _Server,
    tmp_path: pathlib.Path) -> None:
    """Checks that a page sent in place of an archive is not saved.

    Args:
        server: the server in place of the CDE.
        tmp_path: the test's temporary folder.

    """
    server.files['data.zip'] = b'<html>Sorry</html>'
    path = tmp_path / 'data.zip'
    with pytest.raises(ValueError, match = 'zip archive'):
        cde.download('data.zip', path, archive = True)
    assert not path.exists()


def test_download_shows_progress(
    server: _Server,
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str]) -> None:
    """Checks that progress is shown only if it is asked for.

    Args:
        server: the server in place of the CDE.
        tmp_path: the test's temporary folder.
        capsys: captures what is printed.

    """
    server.files['data.zip'] = b'0' * 3_000_000
    cde.download('data.zip', tmp_path / 'data.zip')
    assert not capsys.readouterr().err
    server.breaks = [2_000_000]
    cde.download('data.zip', tmp_path / 'data.zip', progress = True)
    shown = capsys.readouterr().err
    assert 'data.zip: 2 of 3 MB' in shown
    assert shown.endswith('data.zip: 3 of 3 MB\n')


def test_exists_and_latest_year(server: _Server) -> None:
    """Checks finding which files the CDE has by asking for links.

    Args:
        server: the server in place of the CDE.

    """
    server.files.update({'made-2023.csv': b'', 'made-2024.csv': b''})
    assert cde.exists('made-2023.csv')
    assert not cde.exists('made-2022.csv')
    assert cde.latest_year('made-{year}.csv', last = 2026) == 2024
    asked = len(server.links)
    assert cde.latest_year('made-{year}.csv', last = 2026) == 2024
    assert len(server.links) == asked
    with pytest.raises(ValueError, match = '2035 to 2040'):
        cde.latest_year('made-{year}.csv', last = 2040)
    assert cde.this_year() >= 2026
