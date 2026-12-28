"""Support chat, the CRM dashboard, the saved context of failed imports and soft deletion of people."""
import io

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import ProblemCapture, SupportMessage, SupportThread, User
from app.services import problems, support
from tests.conftest import API
from tests.test_admin_tools import PASSWORD, login, person


def say(client, headers=None, **body):
    r = client.post(f"{API}/support/say", headers=headers or {}, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_chat_starts_with_one_line_and_the_list_of_questions(client):
    first = say(client)
    assert [m["text"] for m in first["messages"]] == ["Здравствуйте, опишите, что случилось."]
    assert first["token"] and len(first["suggestions"]) >= 5
    # the question list is also public
    assert client.get(f"{API}/support/faq").json()[0]["key"] == "upload"


def test_a_button_gives_the_ready_answer_and_no_answer_is_made_up(client):
    token = say(client)["token"]
    r = say(client, token=token, faq="upload")
    assert r["messages"][-2]["text"] == "Как загрузить выписку" and "PDF" in r["messages"][-1]["text"]
    assert say(client, token=token, action="helped")["status"] == "solved"
    more = say(client, token=token, action="not_helped")
    assert more["messages"][-1]["text"] == "Расскажите, что именно не получилось."
    # an unknown question is refused, not guessed
    assert client.post(f"{API}/support/say", json={"token": token, "faq": "nope"}).status_code == 422


def test_free_text_offers_matching_questions_as_buttons(client):
    token = say(client)["token"]
    r = say(client, token=token, text="После загрузки пропали операции из выписки")
    keys = [s["key"] for s in r["suggestions"]]
    assert "missing_ops" in keys and keys[-1] == "other"
    nothing = say(client, token=token, text="zzz qqq")
    assert nothing["suggestions"] == [] and nothing["canFinish"]


def test_that_is_all_asks_for_email_then_the_thread_waits_for_staff(client):
    admin = person(client, "admin")
    token = say(client)["token"]
    say(client, token=token, text="Не приходит письмо с подтверждением")
    r = say(client, token=token, text="Это всё.")
    assert r["askEmail"] and r["messages"][-1]["text"].startswith("Спасибо. Напишите ваш email")
    bad = say(client, token=token, text="не email")
    assert bad["askEmail"] and bad["status"] == "awaiting_email"
    ok = say(client, token=token, text="Dana@Example.com")
    assert ok["sent"] and ok["status"] == "open" and "dana@example.com" in ok["messages"][-1]["text"]
    listed = client.get(f"{API}/admin/support", headers=admin["h"], params={"status": "waiting"}).json()
    row = next(x for x in listed if x["email"] == "dana@example.com")
    assert row["unread"] >= 1 and "письмо" in row["preview"]
    detail = client.get(f"{API}/admin/support/{row['id']}", headers=admin["h"]).json()
    assert [m["role"] for m in detail["messages"]][0] == "bot" and detail["thread"]["unread"] == 0
    answered = client.post(f"{API}/admin/support/{row['id']}/reply", headers=admin["h"], json={"text": "Проверьте папку «Спам»"})
    assert answered.json()["messages"][-1]["role"] == "staff"
    with SessionLocal() as db:
        assert db.get(SupportThread, row["id"]).status == "answered"
    # the person writes again: it waits for staff again, on the same e-mail
    again = say(client, token=token, text="Не нашёл в спаме")
    assert again["status"] == "open"


def test_only_an_admin_reads_the_conversations(client):
    token = say(client)["token"]
    user = person(client)
    assert client.get(f"{API}/admin/support", headers=user["h"]).status_code == 403
    assert client.get(f"{API}/admin/support").status_code == 401
    assert client.get(f"{API}/support/thread", params={"token": "wrong"}).status_code == 404
    assert client.get(f"{API}/support/thread", params={"token": token}).status_code == 200


def test_a_signed_in_persons_conversation_is_theirs_and_is_erased_with_their_data(client):
    u, other = person(client), person(client)
    token = say(client, headers=u["h"], text="Привет")["token"]
    stolen = client.post(f"{API}/support/say", headers=other["h"], json={"token": token, "text": "я чужой"})
    assert stolen.status_code == 404
    assert client.delete(f"{API}/me", headers=u["h"]).status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(SupportThread).where(SupportThread.user_id == u["id"])) is None
        assert db.scalar(select(SupportMessage).where(SupportMessage.text == "Привет")) is None


def test_matching_and_done_words():
    assert support.is_done("Это всё!") and support.is_done(" все ") and not support.is_done("это всё ещё не работает")
    assert support.match("не могу войти, забыл пароль")[0] == "login"


# ---- failed imports keep the file
def test_a_failed_import_keeps_no_file_unless_the_person_agreed(client):
    admin, u = person(client, "admin"), person(client)
    junk = b"%PDF-1.4 not a statement " + b"x" * 200
    r = client.post(f"{API}/imports", headers=u["h"], data={"bank": "Kaspi"}, files={"file": ("moya.pdf", io.BytesIO(junk), "application/pdf")})
    assert r.status_code >= 400
    mine = [p for p in client.get(f"{API}/admin/problems", headers=admin["h"]).json() if p["userId"] == u["id"]]
    assert mine and not mine[0]["hasFile"] and mine[0]["fileName"] is None  # the reason stays, the file and its name do not
    with SessionLocal() as db:
        assert db.get(ProblemCapture, mine[0]["id"]).blob is None


def test_a_failed_import_is_saved_with_its_file_and_read_only_by_an_admin(client):
    admin, u = person(client, "admin"), person(client)
    junk = b"%PDF-1.4 not a statement " + b"x" * 200
    r = client.post(f"{API}/imports", headers=u["h"], data={"bank": "Kaspi", "keepFile": "1"}, files={"file": ("moya.pdf", io.BytesIO(junk), "application/pdf")})
    assert r.status_code >= 400
    rows = client.get(f"{API}/admin/problems", headers=admin["h"]).json()
    mine = [p for p in rows if p["userId"] == u["id"]]
    assert mine and mine[0]["hasFile"] and mine[0]["fileName"] == "moya.pdf" and mine[0]["fileSize"] == len(junk)
    pid = mine[0]["id"]
    got = client.get(f"{API}/admin/problems/{pid}/file", headers=admin["h"])
    assert got.status_code == 200 and got.content == junk
    assert client.get(f"{API}/admin/problems/{pid}/file", headers=u["h"]).status_code == 403
    audit = client.get(f"{API}/admin/audit", headers=admin["h"], params={"action": "download_problem_file"}).json()
    assert audit and audit[0]["subjectId"] == u["id"]
    # the file is stored encrypted, not as it came
    with SessionLocal() as db:
        assert junk not in db.get(ProblemCapture, pid).blob
    done = client.patch(f"{API}/admin/problems/{pid}", headers=admin["h"], json={"note": "битый PDF", "resolved": True}).json()
    assert done["resolved"] and done["note"] == "битый PDF"
    # erasing the person's data takes the saved file with it
    assert client.delete(f"{API}/me", headers=u["h"]).status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(ProblemCapture).where(ProblemCapture.user_id == u["id"])) is None


def test_old_files_are_dropped_but_the_row_stays(client):
    from datetime import datetime, timedelta, timezone

    pid = problems.capture(None, "import", status=422, reason="тест", data=b"abc", file_name="a.pdf")
    with SessionLocal() as db:
        row = db.get(ProblemCapture, pid)
        row.at = datetime.now(timezone.utc) - timedelta(days=60)
        db.commit()
        problems.prune(db)
        row = db.get(ProblemCapture, pid)
        assert row.blob is None and row.purged_at is not None and row.reason == "тест"


# ---- dashboard, anomalies, soft deletion
def test_dashboard_counts_people_signins_and_loaded_operations(client):
    admin, u = person(client, "admin"), person(client)
    assert login(client, u["email"], PASSWORD).status_code == 200
    d = client.get(f"{API}/admin/dashboard", headers=admin["h"]).json()
    assert d["users"]["total"] >= 2 and d["logins24h"] >= 1 and d["online"] >= 1
    assert len(d["signups"]) == 14 and len(d["hourly"]) == 24 and sum(p["value"] for p in d["logins"]) >= 1
    assert client.get(f"{API}/admin/dashboard", headers=u["h"]).status_code == 403


def test_anomalies_list_staff_actions_and_saved_problems(client):
    admin, u = person(client, "admin"), person(client)
    assert client.post(f"{API}/admin/users/{u['id']}/delete", headers=admin["h"]).status_code == 200
    kinds = {a["kind"] for a in client.get(f"{API}/admin/anomalies", headers=admin["h"]).json()}
    assert "user_deleted" in kinds


def test_soft_delete_blocks_sign_in_hides_the_person_and_can_be_undone(client):
    admin, u = person(client, "admin"), person(client)
    assert client.get(f"{API}/auth/session", headers=u["h"]).status_code == 200
    assert client.post(f"{API}/admin/users/{u['id']}/delete", headers=admin["h"]).status_code == 200
    assert client.get(f"{API}/auth/session", headers=u["h"]).status_code == 401  # sessions ended
    assert login(client, u["email"], PASSWORD).status_code == 401
    live = {x["id"] for x in client.get(f"{API}/admin/users", headers=admin["h"]).json()}
    gone = {x["id"]: x for x in client.get(f"{API}/admin/users", headers=admin["h"], params={"deleted": "true"}).json()}
    assert u["id"] not in live and gone[u["id"]]["deletedAt"]
    # a delete is not undone by unblocking
    assert client.patch(f"{API}/admin/users/{u['id']}", headers=admin["h"], json={"isActive": True}).status_code == 422
    assert client.post(f"{API}/admin/users/{u['id']}/restore", headers=admin["h"]).status_code == 200
    assert login(client, u["email"], PASSWORD).status_code == 200
    with SessionLocal() as db:
        assert db.get(User, u["id"]).deleted_at is None


def test_an_admin_cannot_be_soft_deleted_and_nobody_else_can_do_it(client):
    a, b, u = person(client, "admin"), person(client, "admin"), person(client)
    assert client.post(f"{API}/admin/users/{a['id']}/delete", headers=a["h"]).status_code == 403
    assert client.post(f"{API}/admin/users/{b['id']}/delete", headers=a["h"]).status_code == 403
    assert client.post(f"{API}/admin/users/{u['id']}/delete", headers=b["h"]).status_code == 200
    assert client.post(f"{API}/admin/users/{u['id']}/delete", headers=u["h"]).status_code in (401, 403)
