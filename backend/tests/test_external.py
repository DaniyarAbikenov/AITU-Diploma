"""External features of spending (engine/external.py): only what was published by the forecast day is read."""
from datetime import date, timedelta

import numpy as np

from app.engine import external as ex
from app.engine import spend_models as sm
from app.services.ledger import Tx


def _macro():
    cpi = {date(2026, m, 1): {"cpi": 10.0, "cpi_food": 12.0} for m in range(1, 12)}
    usd = {date(2026, 1, 1) + timedelta(days=7 * i): 500.0 + (50.0 if i >= 20 else 0.0) for i in range(48)}
    return ex.Macro(cpi, usd)


def test_inflation_is_known_only_after_publication():
    m = _macro()
    assert ex.published(date(2026, 3, 1)) == date(2026, 4, 5)
    assert m.inflation(date(2026, 1, 20)) is None  # January is published on February 5
    assert m.inflation(date(2026, 2, 5)) == {"cpi": 10.0, "cpi_food": 12.0}
    cut = m.until(date(2026, 4, 4))
    assert max(cut.cpi) == date(2026, 2, 1) and max(cut.usd) <= date(2026, 4, 4)


def test_series_never_carries_later_macro():
    txs = [Tx(date(2026, 1, 1) + timedelta(days=i), -1000.0, "food") for i in range(200)]
    s = sm.series(txs, date(2026, 7, 1), macro=_macro())
    assert max(s.macro.cpi) == date(2026, 5, 1) and max(s.macro.usd) <= date(2026, 7, 1)
    assert max(s.until(date(2026, 5, 1)).macro.cpi) == date(2026, 3, 1)


def test_level_grows_with_its_groups_inflation_and_the_dollar():
    txs = [Tx(date(2026, 1, 1) + timedelta(days=i), -1000.0, "food") for i in range(200)]
    s = sm.series(txs, date(2026, 7, 1), macro=_macro())
    days = sm.forecast_days(s.as_of, 30)
    f_cpi = ex.factors(s, days, s.macro, cpi=True, fx=False)
    assert np.all(np.diff(f_cpi) > 0) and 1.01 < f_cpi[0] < 1.02  # 12% a year over ~46 days
    f_fx = ex.factors(s, days, s.macro, cpi=False, fx=True)  # the dollar is up 10% since mid-May: food follows by 25%
    assert np.allclose(f_fx, f_fx[0]) and 1.0 < f_fx[0] < 1.025
    plain = sm.METHODS["oneoff_unc"].fit(s).mean(days)
    assert np.allclose(sm.METHODS["ext_cpi"].fit(s).mean(days), plain * f_cpi)
    s.macro = None
    assert np.allclose(sm.METHODS["ext_both"].fit(s).mean(days), plain)  # no data: no change
