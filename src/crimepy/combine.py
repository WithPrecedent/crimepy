"""Combines tables of crime data.

`pandas.concat` turns a column of categories into plain objects when the
tables have different categories (as tables of different years usually do),
and `pandas.merge` does the same to the keys it joins on. These functions
keep the categories, so combined tables stay small and keep their labels.

They take `amos` datasets or data frames and return an `amos.Dataset`, which
keeps the label, task, groups, and kinds (see `amos`'s `set_kinds`) of the
first dataset given when its columns are still there. A label that is still
pending (not yet a column) stays pending.

Contents:
    merge: joins two tables, keeping their categories.
    stack: stacks tables on top of each other, keeping their categories.

"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

import amos
import pandas as pd
from pandas.api.types import union_categoricals

from . import utilities

""" Public Functions """


def stack(
    tables: Iterable[amos.Dataset | pd.DataFrame],
    *,
    source: str | None = None,
    labels: Sequence[Any] | None = None) -> amos.Dataset:
    """Stacks tables on top of each other, keeping their categories.

    Columns that are in some tables but not others are missing (`NA`) in the
    rows of the others. A column of categories in every table that has it
    stays a column of categories, with all of their categories.

    Args:
        tables: the tables to stack (such as one table for each year).
        source: name of a column to add that says which table each row came
            from. Defaults to `None`, which adds no column.
        labels: what `source` says for each table. Defaults to `None`, in
            which case the tables are numbered from 0.

    Raises:
        ValueError: if there are no tables, or `labels` does not have one
            label for each table.

    Returns:
        A dataset of the stacked table, with a new index.

    """
    items = list(tables)
    frames = [utilities.to_frame(t) for t in items]
    if not frames:
        message = 'there are no tables to stack'
        raise ValueError(message)
    if labels is not None and len(labels) != len(frames):
        message = 'labels must have one label for each table'
        raise ValueError(message)
    frames = [f.copy(deep = False) for f in frames]
    if source is not None:
        names = list(labels) if labels is not None else list(range(len(frames)))
        frames = [
            f.assign(**{source: name})
            for f, name in zip(frames, names, strict = True)]
    columns = list(dict.fromkeys(c for f in frames for c in f.columns))
    categorical = [
        c for c in columns
        if all(
            isinstance(f[c].dtype, pd.CategoricalDtype)
            for f in frames if c in f.columns)]
    for column in categorical:
        arrays = [f[column].array for f in frames if column in f.columns]
        # A column with no values has categories with no type of their own.
        filled = [a for a in arrays if len(a.categories)] or arrays[:1]
        if len({a.categories.dtype for a in filled}) > 1:
            continue
        union = union_categoricals(filled, ignore_order = True).categories
        # The order of categories is kept only if every table has the same.
        ordered = all(a.dtype == arrays[0].dtype for a in arrays) and bool(
            arrays[0].ordered)
        for frame in (f for f in frames if column in f.columns):
            frame[column] = frame[column].cat.set_categories(
                union, ordered = ordered)
    stacked = pd.concat(frames, ignore_index = True)
    for column in categorical:
        if not isinstance(stacked[column].dtype, pd.CategoricalDtype):
            stacked[column] = stacked[column].astype('category')
    return _dataset(stacked, items)


def merge(
    left: amos.Dataset | pd.DataFrame,
    right: amos.Dataset | pd.DataFrame,
    on: Sequence[str] | str,
    *,
    how: str = 'left',
    suffixes: tuple[str, str] = ('', '_right'),
    validate: str | None = None) -> amos.Dataset:
    """Joins two tables, keeping the categories of their columns.

    Args:
        left: the first table.
        right: the second table.
        on: the columns to join on, which both tables have.
        how: "left", "right", "inner", or "outer". Defaults to "left".
        suffixes: added to the names of columns (other than `on`) that both
            tables have: the first to those of `left`, the second to those of
            `right`. Defaults to ('', '_right').
        validate: checks the kind of join, as in `pandas.merge` (such as
            "many_to_one"). Defaults to `None`, which checks nothing.

    Returns:
        A dataset of the joined table.

    """
    keys = [on] if isinstance(on, str) else list(on)
    restore = {}
    items = [left, right]
    left = utilities.to_frame(left).copy()
    right = utilities.to_frame(right).copy()
    for key in keys:
        kinds = (left[key].dtype, right[key].dtype)
        if any(isinstance(k, pd.CategoricalDtype) for k in kinds):
            restore[key] = True
            left[key] = left[key].astype('object')
            right[key] = right[key].astype('object')
    joined = left.merge(
        right, on = keys,
        how = how, suffixes = suffixes,  # type: ignore[arg-type]
        validate = validate)  # type: ignore[arg-type]
    for key in restore:
        joined[key] = joined[key].astype('category')
    return _dataset(joined, items)


""" Private Functions """


def _dataset(
    data: pd.DataFrame,
    items: Sequence[amos.Dataset | pd.DataFrame]) -> amos.Dataset:
    """Returns `data` as a dataset like the first dataset of `items`.

    Args:
        data: the combined table.
        items: the datasets and data frames that were combined.

    Returns:
        A dataset with the label, task, groups, and kinds of the first
            dataset in `items` whose label, groups, and columns with kinds
            are columns of `data` (and with none if no dataset was given). A
            pending label (one that is not yet a column) stays pending.

    """
    first = next((i for i in items if isinstance(i, amos.Dataset)), None)
    if first is None:
        return amos.Dataset.create(data)
    kept = first.label in data.columns or not first.has_label
    label = first.label if kept else None
    groups = [g for g in first.groups if g in data.columns]
    dataset = amos.Dataset.create(
        data, label = label, task = first.task if label else None,
        seed = first.seed, groups = groups or None)
    dataset.kinds = {
        c: k for c, k in first.kinds.items() if c in data.columns}
    return dataset
