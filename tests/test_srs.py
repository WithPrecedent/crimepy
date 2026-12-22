"""Tests of the FBI's SRS estimates and the plot of series.

The files of estimates are small copies of the CDE's: one saved as text, and
a later one saved as an Excel workbook with a ".csv" name, as the CDE sends
it.

Contents:
    estimates_folder: a data folder with two files of estimates.
    test_download_finds_the_latest_file: checks downloading.
    test_load_filters_rows_and_columns: checks the filters of loading.
    test_load_needs_a_file_without_fetching: checks loading with no file.
    test_load_reads_the_latest_file: checks the table of estimates.
    test_load_srs_in_a_project: checks loading estimates in a project.
    test_load_uses_a_saved_file_if_the_cde_fails: checks failed downloads.
    test_names_of_states_have_no_blanks: checks the names of states.
    test_series_checks_its_rows: checks the errors of the plot of series.
    test_series_draws_lines: checks the plot of series.
    test_sums_that_lack_a_state_are_missing: checks the nation's sums.

"""

from __future__ import annotations

import pathlib
from typing import Any

import amos
import pandas as pd
import pytest
import requests

import crimepy
from crimepy import cde
from crimepy.srs import estimates

# The columns of the CDE's file of estimates.
_COLUMNS: list[str] = [
    'year', 'state_abbr', 'state_name', 'population', 'violent_crime',
    'homicide', 'rape_legacy', 'rape_revised', 'robbery',
    'aggravated_assault', 'property_crime', 'burglary', 'larceny',
    'motor_vehicle_theft', 'caveats']


""" Fixtures """


@pytest.fixture
def estimates_folder(tmp_path: pathlib.Path) -> pathlib.Path:
    """Returns a data folder with two files of estimates.

    The file for 1979 to 2024 is text, and the file for 1979 to 2025 is an
    Excel workbook, whose national rows of 2025 name the nation, as the
    CDE's do since 2021, and which has no national row for 2019, as the
    CDE's has none for 2017 to 2020.

    Args:
        tmp_path: the test's temporary folder, which becomes the data folder.

    Returns:
        The data folder.

    """
    raw = tmp_path / 'srs' / 'raw'
    raw.mkdir(parents = True)
    older = pd.DataFrame(
        [
            [2024, None, None, 1000, 10, 1, None, 2, 3, 4, 50, 10, 30, 10,
                None],
            [2024, 'DE', 'Delaware', 100, 2, 0, None, 1, 0, 1, 5, 1, 3, 1,
                None]],
        columns = _COLUMNS)
    older.to_csv(raw / 'estimated_crimes_1979_2024.csv', index = False)
    newer = pd.DataFrame(
        [
            [2025, 'DE', 'Delaware', 110, 3, 1, None, 1, 0, 1, 6, 1, 4, 1,
                'A note.'],
            [2025, None, 'United States Total', 1100, 9, 1, None, 2, 3, 3,
                40, 8, 24, 8, None],
            [1985, 'DE', 'Delaware', 90, 4, 1, 1, None, 1, 1, 7, 2, 4, 1,
                None],
            [1985, None, None, 900, 20, 2, 3, None, 5, 10, 70, 20, 40, 10,
                None],
            [2019, 'DE', 'Delaware', 100, 5, 1, None, 1, 1, 2, 8, 2, 5, 1,
                None]],
        columns = _COLUMNS)
    newer.to_excel(raw / 'estimated_crimes_1979_2025.csv', index = False)
    return tmp_path


""" Tests """


def test_load_reads_the_latest_file(estimates_folder: pathlib.Path) -> None:
    """Checks that loading reads and tidies the latest file of estimates.

    Args:
        estimates_folder: a data folder with two files of estimates.

    """
    dataset = crimepy.srs.load(folder = estimates_folder, fetch = False)
    assert isinstance(dataset, amos.Dataset)
    data = dataset.data
    assert list(data['data_year']) == [1985, 1985, 2019, 2019, 2025, 2025]
    assert list(data['state']) == ['US', 'DE'] * 3
    assert list(data['state_name'])[::2] == ['United States'] * 3
    assert str(data['violent_crime'].dtype) == 'Int64'
    assert data['rape_revised'].isna().sum() == 2
    assert data['caveats'].iloc[5] == 'A note.'
    summed = data.iloc[2]
    assert (summed['population'], summed['violent_crime']) == (100, 5)
    assert pd.isna(summed['rape_legacy'])
    assert 'summed' in summed['caveats']


def test_load_filters_rows_and_columns(
    estimates_folder: pathlib.Path) -> None:
    """Checks that loading keeps the years, states, and columns asked for.

    Args:
        estimates_folder: a data folder with two files of estimates.

    """
    table = crimepy.srs.load_frame(
        2025, states = 'us', columns = ['population', 'robbery'],
        folder = estimates_folder, fetch = False)
    assert table.to_dict('list') == {
        'data_year': [2025], 'state': ['US'], 'population': [1100],
        'robbery': [3]}
    with pytest.raises(ValueError, match = 'states'):
        crimepy.srs.load_frame(
            states = 'XX', folder = estimates_folder, fetch = False)
    with pytest.raises(ValueError, match = 'years'):
        crimepy.srs.load_frame(
            1970, folder = estimates_folder, fetch = False)
    rates = crimepy.analyze.rates(
        crimepy.srs.load(
            1985, states = 'US', folder = estimates_folder, fetch = False),
        'population', count = 'violent_crime', name = 'violent_crime_rate')
    assert rates['violent_crime_rate'].iloc[0] == pytest.approx(
        20 / 900 * 100_000)


def test_load_needs_a_file_without_fetching(tmp_path: pathlib.Path) -> None:
    """Checks that loading without fetching needs a downloaded file.

    Args:
        tmp_path: an empty data folder.

    """
    with pytest.raises(FileNotFoundError, match = 'fetch'):
        crimepy.srs.load(folder = tmp_path, fetch = False)


def test_download_finds_the_latest_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path) -> None:
    """Checks that downloading saves the latest file that the CDE has.

    Args:
        monkeypatch: replaces attributes for the test.
        tmp_path: the data folder.

    """
    key = 'additional-datasets/srs/estimated_crimes_1979_2025.csv'
    fetched: list[tuple[str, pathlib.Path]] = []

    def download(key: str, path: pathlib.Path, **kwargs: Any) -> pathlib.Path:
        """Saves an empty file instead of downloading one.

        Args:
            key: the key of the file in the CDE's bucket.
            path: where to save the file.
            **kwargs: the other arguments, which are not used.

        Returns:
            The path of the file.

        """
        fetched.append((key, path))
        path.parent.mkdir(parents = True, exist_ok = True)
        path.write_bytes(b'')
        return path

    monkeypatch.setattr(cde, 'exists', lambda found, timeout: found == key)
    monkeypatch.setattr(cde, 'this_year', lambda: 2026)
    monkeypatch.setattr(cde, 'download', download)
    path = crimepy.srs.download(tmp_path)
    assert path == tmp_path / 'srs' / 'raw' / 'estimated_crimes_1979_2025.csv'
    assert fetched == [(key, path)]
    crimepy.srs.download(tmp_path)
    assert len(fetched) == 1
    crimepy.srs.download(tmp_path, overwrite = True)
    assert len(fetched) == 2
    cde.latest_year.cache_clear()
    monkeypatch.setattr(cde, 'this_year', lambda: 2040)
    with pytest.raises(ValueError, match = 'estimated_crimes'):
        crimepy.srs.download(tmp_path)


@pytest.mark.parametrize('error', [
    requests.ConnectionError('offline'), requests.HTTPError('not found'),
    ValueError('no file')])
def test_load_uses_a_saved_file_if_the_cde_fails(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    estimates_folder: pathlib.Path,
    error: Exception) -> None:
    """Checks that a saved file is used, with a warning, if the CDE fails.

    Args:
        monkeypatch: replaces attributes for the test.
        caplog: captures what is logged.
        estimates_folder: a data folder with two files of estimates.
        error: the error of the download.

    """

    def fail(*args: Any, **kwargs: Any) -> None:
        """Fails to find the file.

        Args:
            *args: not used.
            **kwargs: not used.

        Raises:
            Exception: always.

        """
        raise error

    monkeypatch.setattr(cde, 'latest_year', fail)
    table = crimepy.srs.load_frame(2025, folder = estimates_folder)
    assert len(table) == 2
    assert 'estimated_crimes_1979_2025.csv is used' in caplog.text
    with pytest.raises(type(error), match = str(error)):
        crimepy.srs.load_frame(2025, folder = estimates_folder / 'empty')


def test_names_of_states_have_no_blanks(
    estimates_folder: pathlib.Path) -> None:
    """Checks that blanks around the names of states are removed.

    Args:
        estimates_folder: a data folder with two files of estimates.

    """
    path = estimates_folder / 'srs' / 'raw' / 'estimated_crimes_1979_2024.csv'
    path.write_text(path.read_text().replace('Delaware', '     Delaware'))
    assert '     Delaware' in path.read_text()
    table = estimates._read(path)
    assert table['state_name'].tolist() == ['United States', 'Delaware']


def test_sums_that_lack_a_state_are_missing() -> None:
    """Checks that the nation's sum is missing if a state's count is."""
    count = pd.array([1, 2], dtype = 'Int64')
    table = pd.DataFrame({
        'data_year': [2019, 2019], 'state': ['DE', 'MD'],
        'state_name': ['Delaware', 'Maryland'], 'caveats': [None, None],
        'population': count, **dict.fromkeys(estimates.COUNT_COLUMNS, count)})
    table.loc[0, 'robbery'] = pd.NA
    nation = estimates._missing_nation(table).iloc[0]
    assert nation['homicide'] == 3
    assert pd.isna(nation['robbery'])


def test_load_srs_in_a_project(
    monkeypatch: pytest.MonkeyPatch,
    estimates_folder: pathlib.Path) -> None:
    """Checks that an amos project loads the estimates.

    Args:
        monkeypatch: loads the saved file instead of downloading one.
        estimates_folder: a data folder with two files of estimates.

    """
    monkeypatch.setattr(estimates, 'download', estimates._latest_file)
    assert amos.library.classify('load_srs') == 'loader'
    assert amos.library.classify('series_plot') == 'plot'
    item = amos.Dataset.create(pd.DataFrame(), label = 'violent_crime')
    loaded = crimepy.srs.techniques.LoadSrs().apply(
        item, states = 'DE', folder = str(estimates_folder),
        groups = 'state, missing')
    assert loaded.label == 'violent_crime'
    assert loaded.groups == ['state']
    assert list(loaded.data['data_year']) == [1985, 2019, 2025]
    settings = {
        'general': {'seed': 43},
        'srs_project': {'srs_workers': ['wrangler']},
        'wrangler': {'techniques': ['load_srs']},
        'load_srs_parameters': {
            'years': '1985', 'states': 'US',
            'folder': str(estimates_folder)}}
    project = amos.Project.create(settings, id = 'srs')
    assert list(project.result.data['violent_crime']) == [20]


def test_series_draws_lines(estimates_folder: pathlib.Path) -> None:
    """Checks that the plot of series draws a line for each group or column.

    Args:
        estimates_folder: a data folder with two files of estimates.

    """
    dataset = crimepy.srs.load(folder = estimates_folder, fetch = False)
    figure = crimepy.plot.series(
        dataset, y = 'violent_crime', by = 'state', title = 'Violence')
    assert figure.get_suptitle() == 'Violence'
    assert len(figure.axes[0].lines) == 2
    assert list(dataset.figures.values()) == [figure]
    nation = dataset.data[dataset.data['state'] == 'US']
    figure = crimepy.plot.series(nation, y = ['homicide', 'robbery'])
    axes = figure.axes[0]
    assert [line.get_label() for line in axes.lines] == ['Homicide', 'Robbery']
    assert axes.get_ylabel() == 'Value'
    assert axes.get_ylim()[0] == 0
    figure = crimepy.plot.series(
        nation, y = 'violent_crime', ylabel = 'Crimes')
    assert figure.axes[0].get_ylabel() == 'Crimes'


@pytest.mark.parametrize(
    ('kwargs', 'match'),
    [
        ({'y': 'homicide, robbery', 'by': 'state'}, 'one column'),
        ({'y': 'homicide'}, 'more than one row')])
def test_series_checks_its_rows(
    estimates_folder: pathlib.Path,
    kwargs: dict[str, Any],
    match: str) -> None:
    """Checks that the plot of series refuses rows that it cannot draw.

    Args:
        estimates_folder: a data folder with two files of estimates.
        kwargs: arguments for the plot.
        match: text of the error.

    """
    data = crimepy.srs.load_frame(folder = estimates_folder, fetch = False)
    with pytest.raises(ValueError, match = match):
        crimepy.plot.series(data, **kwargs)
