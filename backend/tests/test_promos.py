from datetime import date

from app.services import promos


def test_register_entries_have_dates_and_a_page():
    reg = promos.register()
    for p in reg["offers"]:
        assert p["url"].startswith("https://") and p["pageIs"] and p["checkedOn"] and p["title"] and p["text"]
        assert date.fromisoformat(p["validFrom"]) <= date.fromisoformat(p["validTo"])  # no entry without an end date


def test_goal_gets_only_active_promos_of_its_category():
    got = promos.for_goal("Новый ноутбук", date(2026, 12, 28))
    ids = {p["id"] for p in got}
    assert {"sulpak-asus-expertbook", "sulpak-logitech-laptop", "sulpak-new-year-sale"} <= ids
    assert "sulpak-honor-x9e" not in ids
    assert [p["validTo"] for p in got] == sorted(p["validTo"] for p in got)


def test_expired_promos_are_not_returned():
    ids = {p["id"] for p in promos.for_goal("Смартфон", date(2027, 1, 5))}
    assert "sulpak-honor-x9e" not in ids  # ended 2026-12-31
    assert promos.for_goal("Смартфон", date(2027, 2, 1)) == []


def test_a_goal_that_names_no_category_gets_nothing():
    assert promos.for_goal("Отпуск на море", date(2026, 12, 28)) == []
    assert promos.for_goal("Подушка безопасности", date(2026, 12, 28)) == []
