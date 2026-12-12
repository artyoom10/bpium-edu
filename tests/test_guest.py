from pathlib import Path
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from bpium_edu.domain.guest import GuestCourse, StudySession

ROOT = Path(__file__).resolve().parents[1]
COURSE = GuestCourse.model_validate_json((ROOT / "content/foundation.json").read_bytes())


def test_independent_sessions_prioritize_errors_and_keep_diagnostic():
    first = StudySession(COURSE)
    other = StudySession(COURSE)
    first.diagnose([0, 0, 1])
    assert first.initial_score == 2
    assert [t.code for t in first.plan] == ["fields", "catalogs", "relations"]
    assert other.plan == [] and other.initial_score is None
    with pytest.raises(ValueError):
        first.diagnose([0, 1, 1])
    first.practice(0)
    assert first.current.code == "catalogs"
    first.practice(1)
    first.practice(0)
    assert first.finished and first.practice_score == 2
    assert [t.code for t in first.revisit] == ["fields"]
    assert first.initial_score == 2
    with pytest.raises(ValueError):
        first.practice(0)


def test_all_correct_preserves_course_order_and_rejects_bad_choice():
    session = StudySession(COURSE)
    session.diagnose([0, 1, 1])
    assert session.plan == COURSE.topics
    with pytest.raises(ValueError):
        session.practice(False)
    assert session.results == {}
    for choice in [1, 2, 0]:
        session.practice(choice)
    assert session.finished and session.revisit == []
    assert session.initial_score == session.practice_score == 3


@pytest.mark.parametrize("answers", [[0, 0], [1, 2, 1, 0], [True, 1, 1], [1, -1, 1], [1, 3, 0]])
def test_invalid_answers_do_not_change_state(answers):
    session = StudySession(COURSE)
    with pytest.raises(ValueError):
        session.practice(1)
    with pytest.raises(ValueError):
        session.diagnose(answers)
    assert session.plan == []


@pytest.mark.ui
def test_public_demo_full_cycle_without_api_or_db(monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", "https://invalid.invalid")
    with patch("httpx.Client.request", side_effect=AssertionError("Guest must work offline")):
        app = AppTest.from_file(ROOT / "public_app.py", default_timeout=20).run()
        assert not app.exception
        assert "Вход" not in app.sidebar.radio[0].options
        assert not app.text_input
        app.sidebar.radio[0].set_value("Практикум").run()

        def submit(name):
            next(b for b in app.button if b.label == name).click().run()
            assert not app.exception

        submit("Подобрать практику")
        assert app.warning
        for index, value in enumerate([0, 0, 1]):
            app.radio(key=f"diagnosis_{index}").set_value(value)
        submit("Подобрать практику")
        assert "Поля и обязательность" in app.subheader[0].value
        assert any("ошибка" in x.value for x in app.info)
        assert any(x.value == "2 из 3" for x in app.metric)
        app.sidebar.radio[0].set_value("Эксперимент Qwen").run()
        assert any("QLoRA" in t.value for t in app.title)
        app.sidebar.radio[0].set_value("Практикум").run()
        for i, index in enumerate([0, 1, 0]):
            app.radio(key=f"practice_{i}").set_value(index)
            submit("Проверить ответ")
        assert any("Итоги" in x.value for x in app.subheader)
        assert [x.value for x in app.metric] == ["2 из 3", "2 из 3"]
        assert any("Поля и обязательность" in x.value for x in app.warning)
        submit("Пройти заново")
        assert app.radio(key="diagnosis_0").value is None
        assert not app.metric


@pytest.mark.ui
def test_guest_section_in_full_app(monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", "http://127.0.0.1:1")
    app = AppTest.from_file(ROOT / "streamlit_app.py", default_timeout=20).run()
    app.sidebar.radio[0].set_value("Гостевая практика").run()
    assert not app.exception
    assert app.radio(key="diagnosis_0").value is None
