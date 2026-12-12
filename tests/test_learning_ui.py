from pathlib import Path
from uuid import uuid4

import pytest
from streamlit.testing.v1 import AppTest

from scripts.seed_content import content_id
from tests.test_database import signup

pytestmark = [pytest.mark.ui, pytest.mark.integration]
APP_PATH = Path(__file__).resolve().parents[1] / "streamlit_app.py"


def test_ui_signup_login_answer_history_logout(live_db_api, monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", live_db_api)
    monkeypatch.setenv("BPIUM_API_TOKEN", "")
    app = AppTest.from_file(APP_PATH, default_timeout=20).run()
    app.sidebar.radio[0].set_value("Вход").run()
    app.radio[0].set_value("Создать аккаунт").run()
    username = "ui_" + uuid4().hex[:16]
    app.text_input[0].set_value(username)
    app.text_input[1].set_value("testing-password-123")
    app.button[0].click().run()
    assert not app.exception
    assert "Аккаунт создан" in app.success[0].value
    app.radio[0].set_value("Войти").run()
    app.text_input[0].set_value(username)
    app.text_input[1].set_value("testing-password-123")
    app.button[0].click().run()
    assert not app.exception
    assert "Вход выполнен" in app.success[0].value
    app.sidebar.radio[0].set_value("Курсы").run()
    assert not app.exception
    app.selectbox[0].set_value(str(content_id("bpium-foundation"))).run()
    task = str(content_id("catalogs-question-0"))
    app.radio(key="answer_" + task).set_value(1)
    app.button(key="submit_" + task).click().run()
    assert any("Результат: 0 из 1" in item.value for item in app.warning)
    app.button(key="retry_" + task).click().run()
    app.radio(key="answer_" + task).set_value(0)
    app.button(key="submit_" + task).click().run()
    assert not app.exception
    assert any("Результат: 1 из 1" in item.value for item in app.success)
    app.sidebar.radio[0].set_value("Мой прогресс").run()
    assert not app.exception
    assert len(app.expander) == 2
    assert any("50% · попыток: 2" in item.proto.text for item in app.get("progress"))
    app.sidebar.radio[0].set_value("Поиск").run()
    app.text_input[0].set_value("серийный номер")
    next(b for b in app.button if b.label == "Найти").click().run()
    assert any(item.value == "Каталоги и записи" for item in app.subheader)
    app.sidebar.button[0].click().run()
    assert not app.exception
    assert any("Войдите" in item.value for item in app.info)


def test_admin_ui_edits_and_unpublishes_curriculum(live_db_api, database, db_client, monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", live_db_api)
    monkeypatch.setenv("BPIUM_API_TOKEN", "")
    _, headers, user = signup(db_client)
    database.owner.execute("update private.accounts set role='admin' where id=%s", (user["id"],))
    app = AppTest.from_file(APP_PATH, default_timeout=20)
    app.session_state["session_token"] = headers["Authorization"].removeprefix("Bearer ")
    app.run()
    app.sidebar.radio[0].set_value("Администрирование").run()
    slug = "zz-ui-" + uuid4().hex
    app.text_input[0].set_value("UI учебный курс")
    app.text_input[1].set_value(slug)
    app.checkbox[0].check()
    app.button[0].click().run()
    assert not app.exception
    assert any("Курс сохранён" in item.value for item in app.success)
    course = database.owner.execute("select id from courses where slug=%s", (slug,)).fetchone()[0]
    preceding = database.owner.execute(
        "select count(*) from courses where slug < %s", (slug,)
    ).fetchone()[0]
    app.number_input[0].set_value(1 + preceding // 50).run()
    app.selectbox[0].set_value(str(course)).run()
    assert not app.exception
    app.text_input[0].set_value("UI исправленный курс")
    app.button[0].click().run()
    assert not app.exception
    assert app.selectbox[0].value == str(course)
    app.text_input[2].set_value("UI тема")
    app.text_input[3].set_value("https://docs.bpium.ru/docs")
    app.text_area[1].set_value("Материал для проверки формы")
    app.checkbox[1].check()
    next(b for b in app.button if b.label == "Сохранить тему").click().run()
    assert not app.exception
    assert not app.error, [item.value for item in app.error]
    assert any("Тема сохранена" in item.value for item in app.success), [
        (item.label, item.value) for item in app.text_input
    ]
    topics = db_client.get(f"/api/v1/courses/{course}/topics", headers=headers).json()
    assert len(topics) == 1 and topics[0]["published"], {
        "course": str(course),
        "selection": app.selectbox[0].value,
        "rows": database.owner.execute(
            "select course_id,title from topics where title='UI тема'"
        ).fetchall(),
    }
    app.selectbox[1].set_value(topics[0]["id"]).run()
    app.text_input[2].set_value("UI исправленная тема")
    next(b for b in app.button if b.label == "Сохранить тему").click().run()
    assert not app.exception
    next(b for b in app.button if b.label == "Снять тему с публикации").click().run()
    next(b for b in app.button if b.label == "Снять курс с публикации").click().run()
    assert not app.exception
    row = database.owner.execute(
        "select title,published from courses where id=%s", (course,)
    ).fetchone()
    assert row == ("UI исправленный курс", False)
    row = database.owner.execute(
        "select title,published from topics where course_id=%s", (course,)
    ).fetchone()
    assert row == ("UI исправленная тема", False)
