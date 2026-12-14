import pytest
from streamlit.testing.v1 import AppTest

from bpium_edu.domain.business import BusinessCourse
from bpium_edu.domain.quiz import Quiz
from bpium_edu.services.e5 import ROOT


def test_two_tries_and_no_skips():
    quiz = Quiz()
    with pytest.raises(ValueError):
        quiz.advance()
    request = quiz.request_id
    quiz.record(0, False)
    assert quiz.first_miss == 0 and not quiz.results and quiz.request_id != request
    quiz.record(2, False)
    assert quiz.showing_feedback and quiz.step == 0
    with pytest.raises(ValueError):
        quiz.record(3, True)
    quiz.advance()
    quiz.record(0, False)
    quiz.record(1, True)
    quiz.advance()
    quiz.record(3, True)
    quiz.advance()
    assert quiz.finished and quiz.score == 2
    assert [r.assisted for r in quiz.results] == [True, True, False]
    with pytest.raises(ValueError):
        quiz.record(1, True)


@pytest.mark.ui
def test_card_hint_retry_and_resume():
    app = AppTest.from_file(ROOT / "streamlit_app.py", default_timeout=15).run()
    case = BusinessCourse.bundled().topics[3]
    app.button(key="start_biz-delivery").click().run()
    assert app.selectbox[0].value == case.title
    assert len(app.main.radio) == 1
    app.main.radio[0].set_value(72000)
    app.button(key="send_biz-delivery").click().run()
    assert case.practice.hints[0] in app.warning[0].value
    assert not app.success and not app.error
    assert app.main.radio[0].value is None
    app.sidebar.radio[0].set_value("Обзор").run()
    app.button(key="start_biz-delivery").click().run()
    assert app.warning
    app.main.radio[0].set_value(90000)
    app.button(key="send_biz-delivery").click().run()
    assert app.error and not app.main.radio
    assert any("только за него" in x.value for x in app.markdown)
    app.button(key="next_biz-delivery").click().run()
    assert len(app.main.radio) == 1 and len(app.main.radio[0].options) == 4
