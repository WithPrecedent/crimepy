"""Tools for the FBI's Summary Reporting System (SRS).

Before NIBRS, agencies reported to the FBI's Uniform Crime Reporting
Program through the Summary Reporting System, which counted a few serious
crimes each month. The FBI used those counts (and, since 2021, NIBRS data)
to estimate the crimes of the nation and of each state every year from 1979,
the longest yearly series of crime in the United States (though the FBI
changed its definition of rape in 2013 and its methods in 2021).
`crimepy.srs.load` loads them as an `amos.Dataset`, with one row for
each place and year:

```python
import crimepy

nation = crimepy.srs.load('1985-2025', states = 'US')
rates = crimepy.analyze.rates(
    nation, 'population', count = 'violent_crime',
    name = 'violent_crime_rate')
crimepy.plot.series(rates, y = 'violent_crime_rate')
```

Contents:
    COUNT_COLUMNS: the columns of estimated counts of crimes.
    NATION: the "state" of the rows of the nation ("US").
    download: downloads the CDE's latest file of estimates.
    estimates: downloads and loads the FBI's estimates of crime.
    load: loads the estimates as an `amos.Dataset`.
    load_frame: loads the estimates as a `pandas` data frame.
    techniques: `amos` techniques for SRS data.

"""

from __future__ import annotations

__all__: list[str] = [
    'COUNT_COLUMNS',
    'NATION',
    'download',
    'estimates',
    'load',
    'load_frame',
    'techniques']

from . import estimates, techniques
from .estimates import COUNT_COLUMNS, NATION, download, load, load_frame
