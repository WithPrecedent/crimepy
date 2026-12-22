"""Techniques that use SRS data in an `amos` project.

Each technique is added to the `amos` library when crimepy is imported, so
it can be named in the settings of any `amos` worker:

* `load_srs` (an `amos.Loader`) loads the FBI's estimates of crime for the
  nation and the states, downloading them if needed, so a project that
  starts with it needs no data of its own.

```ini
[wrangler]
techniques = load_srs

[load_srs_parameters]
years = 1985-2025
states = US
```

Contents:
    LoadSrs: loads the FBI's SRS estimates of crime.

"""

from __future__ import annotations

import dataclasses
from typing import Any

import amos
import pandas as pd

from .. import utilities
from . import estimates

""" Techniques """


@dataclasses.dataclass
class LoadSrs(amos.Loader):
    """Loads the FBI's SRS estimates of crime for the nation and states.

    Parameters (set in the "load_srs_parameters" section of the settings):

    * `years`: the years to load, such as "2022", "2019, 2021", or
      "1985-2025". Defaults to every year.
    * `states`: postal abbreviations of the states to keep, with "US" for
      the nation, such as "US, DE". Defaults to the nation and every state.
    * `columns`: the columns to keep besides "data_year" and "state".
      Defaults to all of them.
    * `folder`: the data folder. Defaults to
      `crimepy.utilities.data_folder()` (the "crime" folder of the data
      folder of amos's workspace), which is shared by every project.
    * `label`, `task`, and `groups`: as in `amos`, they default to those in
      the "general" section.

    A label that is not a column of the estimates is pending (as `amos`
    keeps it) until a later technique makes it. A group that is not a column
    is left out.

    """

    """ Required Methods """

    def load(
        self,
        source: Any,  # noqa: ARG002
        years: Any = None,
        states: Any = None,
        columns: Any = None,
        folder: Any = None,
        **kwargs: Any) -> pd.DataFrame:
        """Returns the table of estimates.

        Args:
            source: not used (it is always the CDE's file of estimates).
            years: the years to load. Defaults to `None`, which loads every
                year.
            states: the states to keep. Defaults to `None`, which keeps the
                nation and every state.
            columns: the columns to keep. Defaults to `None`, which keeps
                them all.
            folder: the data folder. Defaults to `None`, in which case it is
                `crimepy.utilities.data_folder()`.
            **kwargs: not used.

        Returns:
            The table.

        """
        return estimates.load_frame(
            years or None, states = states, columns = columns,
            folder = folder)

    """ Public Methods """

    def apply(self, item: amos.Dataset, **kwargs: Any) -> amos.Dataset:
        """Loads the estimates, as a dataset that continues `item`.

        Args:
            item: the dataset so far, whose seed and history are kept.
            **kwargs: the parameters (see the class's documentation).

        Returns:
            The dataset of the estimates.

        """
        kwargs.pop('source', None)
        label = kwargs.pop('label', None) or item.label
        task = kwargs.pop('task', None)
        groups = utilities.to_names(kwargs.pop('groups', None) or item.groups)
        data = self.load('srs', **kwargs)
        groups = [g for g in groups if g in data.columns]
        loaded = amos.Dataset.create(
            data, label = label, task = task, seed = item.seed,
            groups = groups or None, use_gpu = item.use_gpu)
        loaded.history = list(item.history)
        loaded.record(
            self.name, source = 'srs', rows = len(data),
            columns = len(data.columns))
        return loaded
