import pytest
from streamlit.testing.v1 import AppTest

from bpium_edu.domain.business import BusinessCourse
from bpium_edu.services.coach import ReviewRequest, review
from bpium_edu.services.e5 import ROOT
from bpium_edu.services.nli import load_rubrics

TEXTS = {
    "biz-delivery": "Ограничивает вес. Остаток повезу отдельно. Надбавка только за последний рейс.",
    "biz-purchase": "Беру только годные. Замену зачту в счёт заказа. Чужой товар исключаю.",
    "biz-stock": "Карантин не продаю. Вычту актуальный резерв. Исключу груз в пути и страховку.",
    "biz-cash": "Платёж беру один раз. Возврат вычитаю. Поручение отношу к июлю.",
    "biz-margin": "После возврата учту скидку. Возьму исходную себестоимость. Вычту обе доставки.",
    "biz-returns": "Подтверждённый брак без повторов. Порог общий. Оплата только сверх порога.",
}


@pytest.mark.parametrize("code", TEXTS)
def test_logic_without_amount(code):
    item = ReviewRequest(code=code, text=TEXTS[code], logic=True)
    rubric = load_rubrics()[code]
    assert all(step.status == "supported" for step in review(item, rubric).steps)
    unclear = item.model_copy(update={"text": "Я считаю, что мой ответ верный."})
    assert all(step.status == "unclear" for step in review(unclear, rubric).steps)


def test_plan_outcomes_and_custom_topic_guard():
    course = BusinessCourse.bundled()
    expected = {
        "biz-purchase": (92 * 1250, 84 * 1250, 44 * 1250),
        "biz-stock": (232 + 60, 232 + 30, 232),
        "biz-cash": (260000, 260000 + 60000, 260000 + 180000),
        "biz-delivery": (4 * 18000, 5 * 18000, 4 * 18000 + 22500),
        "biz-margin": (114000, 114000 - 150 * 150, 114000 + 3000),
        "biz-returns": (40 * 900, 20 * 900, 27 * 900),
    }
    for case in course.topics:
        assert tuple(case.practice.plans()) == expected[case.code]
        assert course.match(case.title, case.body + " правка") is None


@pytest.mark.ui
def test_jump_to_selected_case():
    app = AppTest.from_file(ROOT / "streamlit_app.py", default_timeout=20).run()
    app.sidebar.radio[0].set_value("Бизнес-кейсы").run()
    title = BusinessCourse.bundled().topics[3].title
    app.selectbox[0].set_value(title).run()
    for value in (94500, 3, 1):
        app.main.radio[0].set_value(value)
        app.button(key="send_biz-delivery").click().run()
        app.button(key="next_biz-delivery").click().run()
    next(b for b in app.button if b.label.startswith("Объяснить")).click().run()
    assert not app.exception
    assert app.sidebar.radio[0].value == "Разбор решения"
    assert app.selectbox[0].value == title and app.main.radio[0].value == "Своё решение"


@pytest.mark.ui
@pytest.mark.integration
def test_reasoning_words_only(live_api, monkeypatch):
    monkeypatch.setenv("BPIUM_BACKEND_URL", live_api)
    monkeypatch.setenv("BPIUM_API_TOKEN", "")
    app = AppTest.from_file(ROOT / "streamlit_app.py", default_timeout=20).run()
    app.sidebar.radio[0].set_value("Разбор решения").run()
    app.main.radio[0].set_value("Своё решение").run()
    app.text_area[0].set_value("Учитываю брак. Замену оформлю отдельным заказом.").run()
    app.button(key="match_biz-purchase").click().run()
    assert not app.exception and app.number_input[0].value is None
    assert sum("Расхождение" in x.value for x in app.error) == 2
    app.text_area[0].set_value(TEXTS["biz-purchase"]).run()
    app.button(key="match_biz-purchase").click().run()
    assert not app.exception and not app.error
    assert any("аргументы" in x.value for x in app.success)
