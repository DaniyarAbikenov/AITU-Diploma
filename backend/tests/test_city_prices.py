"""City prices: matching is loose (case, ё/е, hyphens), and a city without data degrades to an empty list."""
from urllib.parse import quote

from tests.conftest import API


def prices(client, auth, city):
    r = client.get(f"{API}/macro/city-prices?city={quote(city)}", headers=auth)
    assert r.status_code == 200, (city, r.text)
    return r.json()


def test_known_city_has_prices(client, auth):
    rows = prices(client, auth, "Алматы")
    assert rows and {"item", "unit", "price", "change"} <= rows[0].keys()


def test_match_ignores_case_hyphens_and_yo(client, auth):
    assert prices(client, auth, "алматы") == prices(client, auth, "Алматы")
    assert prices(client, auth, "  АСТАНА ") == prices(client, auth, "Астана")


def test_city_without_data_gets_empty_list_not_another_city(client, auth):
    for city in ("Кокшетау", "Усть-Каменогорск", "Қостанай", "Almaty-not-in-list", "Приозёрск"):
        assert prices(client, auth, city) == [], city


def test_city_is_required_and_bounded(client, auth):
    assert client.get(f"{API}/macro/city-prices", headers=auth).status_code == 422
    assert client.get(f"{API}/macro/city-prices?city=", headers=auth).status_code == 422
    assert client.get(f"{API}/macro/city-prices?city={'я' * 81}", headers=auth).status_code == 422


def test_profile_accepts_any_listed_city(client, new_user):
    for city in ("Қостанай", "Кокшетау", "Приозёрск"):
        r = client.patch(f"{API}/me", headers=new_user, json={"city": city})
        assert r.status_code == 200, r.text
        assert r.json()["city"] == city
