"""Tests of converting master files, loading tables, and building tables.

Contents:
    test_build_bias_crimes: checks the built bias crimes.
    test_build_drugs: checks the built drugs.
    test_build_incidents: checks the built incidents.
    test_build_of_a_state_without_records: checks empty built tables.
    test_build_other_tables: checks the other built tables.
    test_build_victims_joins_offenders: checks the built victims.
    test_builds_match_builders: checks building each state alone.
    test_convert_and_load: checks converting and loading.
    test_convert_skips_converted_tables: checks converting again.
    test_convert_years_at_once: checks converting with several workers.
    test_decode_later: checks decoding loaded codes.
    test_download_checks_years: checks the years of downloads.
    test_every_bias_has_a_category: checks the categories of biases.
    test_load_converts_missing_years: checks loading unconverted years.
    test_load_keeps_states_and_columns: checks loading some states.
    test_load_tables: checks loading several tables.
    test_prepare_leaves_its_table_alone: checks preparing a table.
    test_saved_years_and_outdated_tables: checks the list of saved years.
    test_unknown_codes_are_kept: checks unknown codes.

"""

from __future__ import annotations

import pathlib
from typing import Any

import amos
import pandas as pd
import pyarrow.parquet as pq
import pytest

from crimepy import cde as explorer
from crimepy import nibrs
from crimepy.nibrs import cde, munge, tables

""" Tests """


def test_convert_and_load(data_folder: pathlib.Path) -> None:
    """Checks that converted years load as a dataset with its label and groups.

    Args:
        data_folder: a data folder with the master files of 2004 and 2025.

    """
    converted = nibrs.convert([2004, 2025], data_folder, progress = False)
    assert all(
        p.is_file() for paths in converted.values() for p in paths.values())
    loaded = nibrs.load(
        'victims', '2004, 2025', folder = data_folder, label = 'victim_age',
        task = 'regress', groups = 'ori')
    assert isinstance(loaded, amos.Dataset)
    assert loaded.label == 'victim_age'
    assert loaded.task == 'regress'
    assert loaded.groups == ['ori']
    victims = loaded.data
    assert sorted(victims['data_year'].unique()) == [2004, 2025]
    assert len(victims) == 3
    assert isinstance(victims['victim_sex'].dtype, pd.CategoricalDtype)
    assert victims['victim_age'].dtype == 'Int64'


def test_load_keeps_states_and_columns(data_folder: pathlib.Path) -> None:
    """Checks that loading keeps only the states and columns asked for.

    Args:
        data_folder: a data folder with the master files of 2004 and 2025.

    """
    nibrs.convert('2004-2004', data_folder, progress = False)
    victims = nibrs.load(
        'victims', 2004, folder = data_folder, states = 'AZ',
        columns = ['state_code', 'victim_age_code'], decode = False).data
    assert list(victims.columns) == [
        'state_code', 'state', 'victim_age_code', 'victim_age']
    assert set(victims['state_code']) == {'02'}
    empty = nibrs.load_frame(
        'victims', 2004, folder = data_folder, states = 'AK')
    assert empty.empty
    with pytest.raises(KeyError):
        nibrs.load('victims', 2004, folder = data_folder, columns = ['x'])


def test_load_converts_missing_years(data_folder: pathlib.Path) -> None:
    """Checks that loading converts years that were not converted.

    Args:
        data_folder: a data folder with the master files of 2004 and 2025.

    """
    offenders = nibrs.load(
        'offenders', 2025, folder = data_folder, progress = False).data
    race = offenders.iloc[0]['offender_race']
    assert race == 'American Indian or Alaska Native'
    with pytest.raises(FileNotFoundError):
        nibrs.load('offenders', 2024, folder = data_folder, fetch = False)


def test_convert_skips_converted_tables(data_folder: pathlib.Path) -> None:
    """Checks that converting leaves tables that were converted alone.

    Args:
        data_folder: a data folder with the master files of 2004 and 2025.

    """
    paths = nibrs.convert(
        2004, data_folder, tables = 'agencies', progress = False)
    path = paths[2004]['agencies']
    before = path.stat().st_mtime_ns
    nibrs.convert(2004, data_folder, tables = 'agencies', progress = False)
    assert path.stat().st_mtime_ns == before
    assert not nibrs.store.table_path('victims', 2004, data_folder).exists()


def test_load_tables(data_folder: pathlib.Path) -> None:
    """Checks that several tables load as datasets.

    Args:
        data_folder: a data folder with the master files of 2004 and 2025.

    """
    datasets = nibrs.load_tables(
        ['agencies', 'offenses'], 2004, folder = data_folder,
        progress = False)
    assert set(datasets) == {'agencies', 'offenses'}
    assert all(isinstance(d, amos.Dataset) for d in datasets.values())


def test_build_incidents(data_folder: pathlib.Path) -> None:
    """Checks the built table of incidents.

    Args:
        data_folder: a data folder with the master files of 2004 and 2025.

    """
    built = tables.build(
        'incidents', 2004, folder = data_folder, label = 'cleared',
        groups = 'agency_ori')
    assert isinstance(built, amos.Dataset)
    assert (built.label, built.task, built.groups) == (
        'cleared', 'classify', ['agency_ori'])
    incidents = built.data
    assert len(incidents) == 2
    first = incidents.set_index('incident_number').loc['E0DROSC-2 N']
    assert first['offense_count'] == 1
    assert bool(first['against_property'])
    assert bool(first['has_burglary_breaking_entering'])
    assert not first['cleared']
    assert first['agency_city'] == 'TEMPE'
    assert first['agency_population'] == 158880
    second = incidents.set_index('incident_number').loc['E0DROSCQ2 N']
    assert bool(second['arrested'])
    assert bool(second['cleared'])
    assert second['days_to_arrest'] == 2
    assert second['offender_count'] == 1
    assert second['incident_weekday'] == 'Thursday'


def test_build_victims_joins_offenders(data_folder: pathlib.Path) -> None:
    """Checks that built victims have their offenders and agencies.

    Args:
        data_folder: a data folder with the master files of 2004 and 2025.

    """
    victims = tables.build('victims', 2004, folder = data_folder).data
    person = victims.set_index('incident_number').loc['E0DROSCQ2 N']
    assert person['relationship'] == 'Spouse'
    assert person['offender_age'] == 31
    assert person['offender_sex'] == 'Female'
    assert person['agency_population'] == 158880


def test_build_other_tables(data_folder: pathlib.Path) -> None:
    """Checks the other built tables and unknown tables.

    Args:
        data_folder: a data folder with the master files of 2004 and 2025.

    """
    arrestees = tables.build('arrestees', 2004, folder = data_folder).data
    assert arrestees.iloc[0]['days_to_arrest'] == 2
    for name in ('offenses', 'offenders'):
        built = tables.build(name, 2004, folder = data_folder)
        assert 'agency_city' in built.data.columns
    with pytest.raises(KeyError):
        tables.build('suspects', 2004, folder = data_folder)
    with pytest.raises(KeyError):
        tables.incidents({})


def test_decode_later(data_folder: pathlib.Path) -> None:
    """Checks decoding a table that was loaded with codes.

    Args:
        data_folder: a data folder with the master files of 2004 and 2025.

    """
    offenses = nibrs.load(
        'offenses', 2004, folder = data_folder, decode = False).data
    assert set(offenses['offense_code']) == {'220', '13B'}
    decoded = nibrs.decode(offenses.copy())
    assert set(decoded['offense_code']) == {
        'Burglary/Breaking & Entering', 'Simple Assault'}
    custom = munge.decode(
        offenses.copy(), ['location'], {'location': {'24': 'Shop'}})
    assert 'Shop' in set(custom['location'])
    assert set(custom['offense_code']) == {'220', '13B'}


def test_unknown_codes_are_kept() -> None:
    """Checks that codes that are not in a codebook are kept."""
    data = pd.DataFrame({'location': pd.Categorical(['20', '99'])})
    decoded = munge.decode(data)
    assert list(decoded['location']) == ['Residence/Home', '99']


def test_download_checks_years(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
    caplog: pytest.LogCaptureFixture) -> None:
    """Checks that downloading checks its years against the CDE's.

    Args:
        monkeypatch: replaces attributes for the test.
        tmp_path: the test's temporary folder.
        caplog: captures what is logged.

    """
    fetched: list[str] = []
    asked: list[str] = []

    def download(key: str, path: pathlib.Path, **kwargs: Any) -> pathlib.Path:
        """Saves an empty file instead of downloading one.

        Args:
            key: the key of the file.
            path: where to save the file.
            **kwargs: the other arguments, which are not used.

        Returns:
            The path of the file.

        """
        fetched.append(key)
        path.parent.mkdir(parents = True, exist_ok = True)
        path.write_bytes(b'')
        return path

    def exists(key: str, timeout: float | None = None) -> bool:
        """Returns whether the CDE has the master file of a year.

        Args:
            key: the key of the file.
            timeout: seconds to wait, which is not used.

        Returns:
            Whether the year is from 1991 to 2026.

        """
        asked.append(key)
        return key in {
            f'master_files/nibrs/nibrs-{y}.zip' for y in range(1991, 2027)}

    monkeypatch.setattr(explorer, 'download', download)
    monkeypatch.setattr(explorer, 'exists', exists)
    monkeypatch.setattr(explorer, 'this_year', lambda: 2026)
    paths = cde.download('2024-2025', tmp_path, progress = False)
    assert [p.name for p in paths] == ['nibrs-2024.zip', 'nibrs-2025.zip']
    assert fetched == [
        'master_files/nibrs/nibrs-2024.zip',
        'master_files/nibrs/nibrs-2025.zip']
    # Saved files are not asked for again, so they work offline.
    asked.clear()
    cde.download('2024-2025', tmp_path)
    assert not asked
    assert len(fetched) == 2
    # The current year's file is not complete, so it is not listed.
    assert cde.available_years() == list(range(1991, 2026))
    assert not caplog.records
    cde.download(2026, tmp_path)
    assert 'only the months so far' in caplog.text
    with pytest.raises(ValueError, match = '1990'):
        cde.download([1990, 2023], tmp_path)
    assert not cde.master_path(2023, tmp_path).exists()
    with pytest.raises(ValueError, match = 'no years'):
        cde.download([], tmp_path)
    assert cde.download_documentation(tmp_path).name == 'nibrs-help.zip'


def test_convert_years_at_once(data_folder: pathlib.Path) -> None:
    """Checks that years converted at once match those converted in turn.

    Args:
        data_folder: a data folder with the master files of 2004 and 2025.

    """
    years = [2004, 2025]
    converted = nibrs.convert(years, data_folder, progress = False)
    alone = nibrs.load_frame('victims', years, folder = data_folder)
    for paths in converted.values():
        for path in paths.values():
            path.unlink()
    nibrs.convert(years, data_folder, progress = False, workers = 2)
    together = nibrs.load_frame(
        'victims', years, folder = data_folder, fetch = False)
    pd.testing.assert_frame_equal(alone, together)
    with pytest.raises(ValueError, match = 'workers'):
        nibrs.convert(years, data_folder, workers = 0)
    with pytest.raises(ValueError, match = 'no years'):
        nibrs.convert(',', data_folder)


def test_saved_years_and_outdated_tables(data_folder: pathlib.Path) -> None:
    """Checks the list of saved years, and that outdated tables are remade.

    Args:
        data_folder: a data folder with the master files of 2004 and 2025.

    """
    assert nibrs.saved_years(data_folder / 'empty').empty
    paths = nibrs.convert(2004, data_folder, progress = False)[2004]
    saved = nibrs.saved_years(data_folder).set_index('data_year')
    assert list(saved.index) == [2004, 2025]
    assert saved.loc[2004, 'converted'] == len(paths)
    assert saved['downloaded'].all()
    assert saved.loc[2025, 'converted'] == 0
    # A table of an earlier version of crimepy, without one of the columns.
    table = pq.read_table(paths['victims'])
    pq.write_table(table.drop_columns(['victim_sex']), paths['victims'])
    saved = nibrs.saved_years(data_folder).set_index('data_year')
    assert saved.loc[2004, 'outdated'] == 1
    with pytest.raises(FileNotFoundError, match = 'other columns'):
        nibrs.load('victims', 2004, folder = data_folder, fetch = False)
    remade = nibrs.load_frame(
        'victims', 2004, folder = data_folder, progress = False)
    assert remade['victim_sex'].notna().any()


@pytest.mark.parametrize('name', sorted(tables.BUILDERS))
@pytest.mark.parametrize('decode', [True, False])
def test_builds_match_builders(
    data_folder: pathlib.Path,
    name: str,
    decode: bool) -> None:
    """Checks that building each state alone matches building them together.

    Args:
        data_folder: a data folder with the master files of 2004 and 2025.
        name: the name of the table to build.
        decode: whether to replace codes with their labels.

    """
    years = [2004, 2025]
    nibrs.convert(years, data_folder, progress = False)
    built = tables.build(
        name, years, folder = data_folder, decode = decode).data
    together = tables.BUILDERS[name]({
        table: nibrs.load_frame(
            table, years, folder = data_folder, decode = decode)
        for table in tables._NEEDS[name]}).data
    assert list(built.columns) == list(together.columns)
    pd.testing.assert_frame_equal(
        built.astype('object'), together.astype('object'),
        check_dtype = False)
    kinds = [isinstance(t, pd.CategoricalDtype) for t in built.dtypes]
    assert kinds == [
        isinstance(t, pd.CategoricalDtype) for t in together.dtypes]


def test_build_of_a_state_without_records(data_folder: pathlib.Path) -> None:
    """Checks that a state with no records makes an empty table.

    Args:
        data_folder: a data folder with the master files of 2004 and 2025.

    """
    built = tables.build('incidents', 2004, states = 'WY', folder = data_folder)
    assert built.data.empty
    assert 'has_assault_offenses' in built.data.columns
    with pytest.raises(ValueError, match = 'no years'):
        tables.build('incidents', [], folder = data_folder)


def test_build_drugs() -> None:
    """Checks that each drug of a property segment becomes a row."""
    keys = {
        'data_year': [2023] * 3, 'ori': ['A'] * 3,
        'incident_number': ['1', '1', '2']}
    segment = pd.DataFrame({
        **keys, 'loss_type': ['6'] * 3, 'property_value': [None] * 3,
        'drug_type_1': pd.Categorical(['E', 'A', None]),
        'drug_quantity_1': [1.5, 2.0, None],
        'drug_measure_1': pd.Categorical(['GM', 'DU', None]),
        'drug_type_2': pd.Categorical(['L', None, None]),
        'drug_quantity_2': [3.0, None, None],
        'drug_measure_2': pd.Categorical(['DU', None, None]),
        'drug_type_3': pd.Categorical([None] * 3),
        'drug_quantity_3': [None] * 3,
        'drug_measure_3': pd.Categorical([None] * 3)})
    drugs = tables.drugs({'properties': segment}).data
    assert drugs['drug_type'].tolist() == ['E', 'L', 'A']
    assert drugs['drug_number'].tolist() == [1, 2, 1]
    assert drugs['drug_quantity'].tolist() == [1.5, 3.0, 2.0]
    assert 'property_value' not in drugs.columns


def test_build_bias_crimes() -> None:
    """Checks that only offenses with a bias motivation are kept."""
    segment = pd.DataFrame({
        'data_year': [2015] * 4, 'ori': ['A'] * 4,
        'incident_number': ['1', '2', '3', '4'],
        'bias_motivation_1': pd.Categorical(['88', '99', '21', '88']),
        'bias_motivation_2': pd.Categorical([None, None, '12', '41'])})
    biased = tables.bias_crimes({'offenses': segment}).data
    assert biased['incident_number'].tolist() == ['3', '4']
    assert biased['bias_motivation'].tolist() == ['21', '41']
    assert biased['bias_category'].tolist() == [
        'Religion', 'Sexual Orientation']
    assert biased['bias_count'].tolist() == [2, 1]
    labeled = segment.assign(
        bias_motivation_1 = segment['bias_motivation_1'].astype('object').map(
            nibrs.codes.BIASES))
    again = tables.bias_crimes({'offenses': labeled}).data
    assert again['bias_category'].tolist() == [
        'Religion', 'Sexual Orientation']


def test_every_bias_has_a_category() -> None:
    """Checks that only no bias and an unknown bias have no category."""
    assert set(nibrs.codes.BIASES) - set(nibrs.codes.BIAS_CATEGORIES) == {
        '88', '99'}


def test_prepare_leaves_its_table_alone() -> None:
    """Checks that preparing a table does not change the one it is given."""
    data = pd.DataFrame({'state_code': ['07'], 'victim_age_code': ['25']})
    prepared = munge.prepare(data)
    assert list(data.columns) == ['state_code', 'victim_age_code']
    assert prepared['victim_age'].tolist() == [25]
