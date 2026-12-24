"""The generator of Kazakhstan lives with events and gap labels: reproducible, calibrated to the config, labels consistent."""
from datetime import date, timedelta

import numpy as np
import pytest

from app.parsers import synthetic_kz as kz

S, E = date(2024, 1, 1), date(2026, 6, 30)


def fingerprint(k):
    return [(t.on.isoformat(), t.amount, t.category, t.merchant) for t in k.txs]


def test_same_seed_same_life_and_other_seed_other_life():
    a, b, c = (kz.generate_kz("employee", "almaty", S, E, s) for s in (5, 5, 6))
    assert fingerprint(a) == fingerprint(b) and a.opening == b.opening
    assert fingerprint(a) != fingerprint(c)


@pytest.mark.parametrize("profile", kz.PROFILES)
@pytest.mark.parametrize("region", kz.REGIONS)
def test_every_profile_in_every_region(profile, region):
    k = kz.generate_kz(profile, region, S, E, 1)
    assert k.txs and k.txs[0].on >= S and k.txs[-1].on <= E
    assert any(t.category == "income" for t in k.txs) or profile == "unemployed"
    labels = kz.gap_labels(k)
    assert labels and all(r["gap30"] in (0, 1, None) for r in labels)


def test_the_income_follows_the_config_and_the_region():
    import numpy as np

    from app.parsers import synthetic_life as sl

    c = kz.CONFIG["income"]
    base = sl.PROFILES["salary"]
    inc = {r: [kz._income(np.random.default_rng([s, 1177]), base, kz.CONFIG["regions"][r]) for s in range(2000)]
           for r in ("rk", "almaty", "south")}
    assert abs(np.median(inc["rk"]) / c["median_month"] - 1) < 0.06  # the draw is clipped below by the minimum wage
    assert abs(np.mean(inc["rk"]) / np.median(inc["rk"]) - 1.40) < 0.12  # mean to median 1.40 (S3)
    assert np.median(inc["almaty"]) > np.median(inc["rk"]) > np.median(inc["south"])
    assert min(min(v) for v in inc.values()) >= c["min_month"]


def test_quarters_of_spending_follow_the_survey():
    q = kz.quarter_multipliers()
    assert abs(sum(q) / 4 - 1) < 1e-3 and q[3] > q[2] > q[0] > q[1] - 0.01 and q[3] / q[1] == pytest.approx(309257 / 282344, abs=1e-3)


def test_job_loss_replaces_the_salary_with_a_benefit():
    ben = kz.CONFIG["benefit"]
    on = date(2025, 1, 10)
    k = kz.generate_kz("employee", "rk", S, E, 3, events=[kz.Event("job_loss", on, {"benefit_months": 4})])
    earned = [t for t in k.txs if t.category == "income" and t.merchant.startswith(kz.EARNED) and t.on >= on]
    assert earned == []  # nothing is earned after the loss
    benefit = [t for t in k.txs if t.merchant == "Пособие по потере работы"]
    assert len(benefit) == 4 and benefit[0].on == on + timedelta(days=ben["starts_after_days"])
    before = kz.generate_kz("employee", "rk", S, E, 3, events=[])
    avg = kz._monthly_income([t for t in before.txs], on)
    assert benefit[0].amount == pytest.approx(min(ben["rate"] * avg, ben["max_month"]), abs=100)


def test_a_missed_loan_payment_is_removed_and_costs_a_fee():
    base = kz.generate_kz("family", "rk", S, E, 2, events=[])
    k = kz.generate_kz("family", "rk", S, E, 2, events=[kz.Event("delinquency", date(2025, 3, 1))])
    assert len(k.txs) == len(base.txs)  # one payment gone, one fee added
    assert any(t.merchant == "Пеня за просрочку" for t in k.txs)


def test_big_purchase_and_illness_add_outflow():
    base = kz.generate_kz("employee", "rk", S, E, 4, events=[])
    k = kz.generate_kz("employee", "rk", S, E, 4, events=[kz.Event("big_purchase", date(2025, 2, 1), {"months": 1.0}),
                                                          kz.Event("illness", date(2025, 6, 1), {"months": 0.5})])
    assert sum(t.amount for t in k.txs) < sum(t.amount for t in base.txs)


def test_labels_are_consistent_and_the_gap_is_where_the_money_ends():
    k = kz.generate_kz("unemployed", "rk", S, E, 7)
    bal = kz.balances(k)
    for r in kz.gap_labels(k, step=7):
        i = (r["origin"] - S).days
        for h in (30, 60, 90):
            if r[f"gap{h}"] is not None:
                assert r[f"gap{h}"] == int(bal[i:i + h].min() < 0)
        if r["gap30"] is not None:  # a longer horizon contains a shorter one
            assert r["gap30"] <= r["gap60"] <= r["gap90"] if r["gap90"] is not None else True
    assert kz.base_rates(kz.gap_labels(k))["gap90"] >= kz.base_rates(kz.gap_labels(k))["gap30"]


def test_a_job_loss_raises_the_gap_rate():
    def rate(events):
        v = [kz.base_rates(kz.gap_labels(kz.generate_kz("employee", "rk", S, E, s, events=events)))["gap90"] for s in range(40)]
        return float(np.mean(v))
    assert rate([kz.Event("job_loss", date(2025, 1, 10), {"benefit_months": 2})]) > rate([]) + 0.1


def test_the_loan_share_follows_the_region_in_the_order_of_the_survey():
    def loan(region):
        v = [kz.structure(kz.generate_kz("employee", region, S, E, s, events=[]))["loan"] for s in range(60)]
        return float(np.mean(v))
    assert loan("astana") > loan("rk") > loan("mangistau")


def test_the_config_says_where_every_number_comes_from():
    for key, block in kz.CONFIG.items():
        if key.startswith("_") or key == "horizons_days":
            continue
        text = str(block)
        assert "source" in text or "assumption" in text, key


def test_the_inflation_shock_lifts_the_spending_after_its_day():
    a = kz.generate_kz("employee", "rk", date(2024, 1, 1), date(2026, 12, 31), 8, events=[], shock=0.3)
    b = kz.generate_kz("employee", "rk", date(2024, 1, 1), date(2026, 12, 31), 8, events=[], shock=None)
    spent = lambda k: -sum(t.amount for t in k.txs if t.amount < 0)  # noqa: E731
    assert spent(a) > spent(b)
