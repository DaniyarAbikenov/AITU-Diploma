"""«С чего начать экономить»: places, subscriptions, steps and XP, as of 2026-10-20 (window: July to September)."""
from tests.conftest import API
from tests.test_path import h  # noqa: F401 (fixture)


def setup(client, h):
    a = client.post(f"{API}/accounts", headers=h, json={"bank": "Kaspi", "name": "Карта", "kind": "current",
                                                        "balance": 500_000, "balanceAsOf": "2026-10-19"})
    assert a.status_code == 201, a.text
    a = a.json()["id"]

    def op(day, amount, merchant, category):
        r = client.post(f"{API}/transactions", headers=h, json={"accountId": a, "date": day, "amount": -amount,
                                                                "merchant": merchant, "category": category})
        assert r.status_code == 201, r.text

    for month in ("07", "08", "09"):
        op(f"2026-{month}-03", 6_000, "COFIX ALMATY 12", "cafe")
        op(f"2026-{month}-17", 6_000, "Cofix Астана", "cafe")
        op(f"2026-{month}-05", 90_000, "Magnum", "food")
        op(f"2026-{month}-09", 4_000, "Dodo Coffee", "cafe")
        op(f"2026-{month}-01", 200_000, "Аренда квартиры", "housing")  # a need: not a place
        op(f"2026-{month}-11", 2_500, "Spotify", "subscriptions")
        op(f"2026-{month}-12", 15_000, "Анна А.", "other")  # a person: no place
    return a


def show(client, h):
    r = client.get(f"{API}/savings-start", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_places_subscriptions_and_the_figure(client, h):
    setup(client, h)
    d = show(client, h)
    names = [p["name"] for p in d["places"]]
    assert len(names) == 3 and names[0] == "Magnum"  # two spellings of Cofix are one place
    cofix = d["places"][1]
    assert (cofix["monthly"], cofix["visits"], cofix["average"]) == (12_000, 6, 6_000)
    assert [w["name"] for w in d["quickWins"]] == ["Spotify"]  # the rent repeats too, but it is a need
    assert d["uncoveredShare"] > 0  # «Анна А.» stays in the categories only
    assert d["potential"] == 24_000  # 20% of 106 000 + 2 500, to a thousand
    assert d["step"]["kind"] == "place" and d["step"]["name"] == "Magnum"
    trace = client.get(f"{API}/explain/savings_potential", headers=h).json()
    assert trace["value"]["amount"] == 24_000 if isinstance(trace["value"], dict) else trace["value"] == 24_000


def test_merging_and_hiding_are_personal(client, h):
    setup(client, h)
    d = show(client, h)
    magnum, dodo = d["places"][0], d["places"][2]
    assert client.put(f"{API}/savings-start/hide", headers=h, json={"keys": magnum["keys"]}).status_code == 200
    cofix = d["places"][1]
    assert client.put(f"{API}/savings-start/merge", headers=h,
                      json={"keys": cofix["keys"] + dodo["keys"], "into": cofix["key"], "label": "Кофе"}).status_code == 200
    mine = show(client, h)["places"]
    assert [(p["name"], p["monthly"]) for p in mine] == [("Кофе", 16_000)]


def test_a_step_pays_once_and_not_more_than_twice_a_day(client, h):
    setup(client, h)
    first = show(client, h)["step"]
    client.post(f"{API}/savings-start/skip", headers=h, json={"id": first["id"]})
    assert show(client, h)["step"]["id"] != first["id"]  # «Не сейчас»: the next one, this one waits
    body = {"kind": "place", "ref": first["ref"], "limit": 80_000}
    assert client.put(f"{API}/savings-start/target", headers=h, json=body).json() == {"xp": 3}
    assert client.put(f"{API}/savings-start/target", headers=h, json=body).json() == {"xp": 0}  # once
    key = show(client, h)["quickWins"][0]["key"]
    assert client.put(f"{API}/savings-start/subscription", headers=h,
                      json={"key": key, "decision": "cancel"}).json() == {"xp": 3}
    third = show(client, h)["step"]
    r = client.put(f"{API}/savings-start/target", headers=h, json={"kind": "place", "ref": third["ref"], "limit": 1})
    assert r.json() == {"xp": 0}  # done, but the day's two paid steps are used
    after = show(client, h)
    assert len(after["done"]) == 3 and after["potential"] == 21_000  # the cancelled one is not counted again
    assert client.get(f"{API}/path", headers=h).json()["xp"] == 6


def test_no_figure_without_two_months_and_no_strangers(client, h, new_user):
    d = show(client, h)
    assert d["potential"] is None and d["step"] is None and d["places"] == []
    assert client.delete(f"{API}/savings-start/targets/999999", headers=h).status_code == 404


def test_the_weekly_look_is_a_notification_that_can_be_turned_off(client, h):
    setup(client, h)
    client.post(f"{API}/transactions", headers=h, json={"accountId": client.get(f"{API}/accounts", headers=h).json()[0]["id"],
                                                        "date": "2026-10-18", "amount": -7_000, "merchant": "Magnum"})

    def weekly():
        return [i for i in client.get(f"{API}/notifications", headers=h).json()["items"] if i["kind"] == "weekly"]

    assert weekly() == []
    assert client.post(f"{API}/savings-start/done", headers=h, json={"id": "weekly"}).json() == {"xp": 3}
    assert weekly()[0]["facts"]["amount"] == 7_000 and show(client, h)["weekly"] is True
    client.put(f"{API}/savings-start/weekly", headers=h, json={"on": False})
    assert weekly() == [] and show(client, h)["weekly"] is False


def test_a_known_service_gets_its_perk_from_the_register_and_others_none(client, h):
    a = setup(client, h)
    for month in ("07", "08", "09"):
        r = client.post(f"{API}/transactions", headers=h, json={"accountId": a, "date": f"2026-{month}-14", "amount": -5_000,
                                                                "merchant": "JETBRAINS S.R.O.", "category": "subscriptions"})
        assert r.status_code == 201, r.text
    wins = {w["name"]: w for w in show(client, h)["quickWins"]}
    perk = wins["JETBRAINS S.R.O."]["perk"]
    assert perk["id"] == "jetbrains-edu" and perk["url"].startswith("https://") and perk["checkedOn"]
    assert perk["condition"] and "студент" in perk["condition"]
    assert wins["Spotify"]["perk"]["id"] == "spotify-student"  # the register entry exists, the page is named
    key = wins["JETBRAINS S.R.O."]["key"]
    assert client.put(f"{API}/savings-start/subscription", headers=h, json={"key": key, "decision": "cancel"}).status_code == 200
    again = {w["name"]: w for w in show(client, h)["quickWins"]}
    assert again["JETBRAINS S.R.O."]["perk"] is None  # already cancelled: nothing to save


def test_register_entries_name_their_page_and_date():
    from app.services import subscription_perks as sp

    reg = sp.register()
    assert reg["checkedOn"]
    for p in reg["perks"]:
        assert p["url"].startswith("https://") and p["match"] and p["condition"] and p["text"] and p["pageIs"]
        assert p["checkedOn"]  # every entry carries its own read date
    assert sp.for_charge("Netflix") is None
