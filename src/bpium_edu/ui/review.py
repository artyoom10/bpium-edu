"""Moderate imported model output separately from learner practice."""

import json
from pathlib import Path

import streamlit as st
from pydantic import ValidationError

from bpium_edu.domain.users import User
from bpium_edu.schemas.review import Review, ReviewTarget
from bpium_edu.services.colab import PUBLIC_MATERIALS, ColabResult
from bpium_edu.ui.client import APIClient, BackendUnavailable

QUEUE = "admin/reviews"
COLAB = "Генерация в Colab"
LABELS = {
    "DRAFT": "Черновики",
    "REVIEWED": "Проверены",
    "APPROVED": "Опубликованы",
    "REJECTED": "Отклонены",
}


def _notice(message: str) -> None:
    st.session_state["review_notice"] = message
    st.rerun()


def _import(client: APIClient, token: str, targets: dict[str, ReviewTarget], pilot: Path):
    if not targets:
        st.info("Опубликуйте тему с источником и компетенцией.")
        return
    selected = st.selectbox(
        "Курс, тема и компетенция",
        list(targets),
        format_func=lambda key: (
            f"{targets[key].course} · {targets[key].topic} · {targets[key].competency} ({key[:8]})"
        ),
    )
    target = targets[selected]
    st.link_button("Открыть источник темы", str(target.source_url))
    st.caption(f"Сверено {target.verified_at}. Сложность задаёт рецензент.")
    data = json.loads(pilot.read_text(encoding="utf-8"))
    samples = {
        f"{stage} · {item['id']}": item
        for stage, group in data["samples"].items()
        for item in group
        if str(target.source_url) == item["source"]
    }
    source = st.selectbox("Откуда взять ответ", ["Вставить JSON", *samples])
    sample = samples.get(source)
    if sample:
        st.warning("В пилоте есть ошибки. Сверьте ключ и варианты с документацией.")
    with st.form(f"import_{selected}_{source}_{target.material_hash}"):
        raw = st.text_area(
            "Ответ модели",
            value=sample["raw"] if sample else "",
            height=210,
            max_chars=12000,
            disabled=bool(sample),
        )
        model = st.text_input(
            "Модель", value=data["model"] if sample else "", disabled=bool(sample)
        )
        rev = st.text_input(
            "Ревизия модели или адаптера",
            value=(data["adapter_sha256"] if source.startswith("adapted") else data["revision"])
            if sample
            else "",
            disabled=bool(sample),
        )
        version = st.text_input(
            "Версия запроса", value="bpium-mcq-v1" if sample else "", disabled=bool(sample)
        )
        difficulty = st.slider("Сложность", 1, 5, 1)
        if st.form_submit_button("Добавить в черновики"):
            client.request(
                "POST",
                QUEUE,
                Review,
                token=token,
                payload={
                    "competency_id": selected,
                    "material_hash": target.material_hash,
                    "raw": raw,
                    "model": model,
                    "revision": rev,
                    "prompt_version": version,
                    "difficulty": difficulty,
                },
            )
            _notice("Черновик сохранён. Откройте «Черновики» для сверки.")


def _colab(client: APIClient, token: str, targets: dict[str, ReviewTarget]):
    available = {
        t.code: t for t in targets.values() if PUBLIC_MATERIALS.get(t.code) == t.material_hash
    }
    if not available:
        st.info("Для генерации нужны исходные опубликованные темы курса «Основы Bpium».")
        return
    st.subheader("Новый вопрос с помощью Qwen")
    st.write(
        "Выберите тему и сложность. Скопируйте код в первую ячейку ноутбука. "
        "Модель работает на GPU в Colab. Если бесплатная квота исчерпана, "
        "вернитесь позже или используйте уже сохранённые вопросы."
    )
    code = st.selectbox("Тема", list(available), format_func=lambda k: available[k].topic)
    level = st.select_slider(
        "Сложность", options=[1, 2, 3, 4, 5], help="От узнавания понятия до поиска ошибки"
    )
    job = f"{code}:{level}:{available[code].material_hash}"
    st.code(job, language=None, wrap_lines=True)
    st.caption("Код содержит тему, уровень и контрольную сумму открытого материала.")
    st.link_button(
        "Открыть ноутбук генерации",
        "https://colab.research.google.com/github/artyoom10/bpium-edu/blob/main/"
        "notebooks/Bpium_Edu_Generate.ipynb",
    )
    with st.form("colab_" + job):
        response = st.text_area(
            "Результат Colab", max_chars=14000, help="Скопируйте JSON из последней ячейки."
        )
        if not st.form_submit_button("Добавить результат в черновики"):
            return
    try:
        result = ColabResult.model_validate_json(response)
    except ValidationError:
        st.warning("Нужна полная строка JSON из последней ячейки ноутбука генерации.")
        return
    if result.job != job:
        st.warning("Код задания не совпадает. Сверьте тему, сложность и версию материала.")
        return
    client.request("POST", QUEUE + "/colab", Review, token=token, payload=result.model_dump())
    _notice("Черновик сохранён. Проверьте варианты и ключ по источнику.")


def _inspect(client: APIClient, token: str, item: Review):
    question = item.question
    st.link_button("Первоисточник", str(item.source_url))
    st.caption(f"{item.model} · сложность {item.difficulty}/5 · сверено {item.verified_at}")
    with st.expander("Исходный вопрос и версия модели"):
        st.text(f"Ревизия {item.revision}\nВерсия запроса {item.prompt_version}")
        st.json(item.original.model_dump())
    if item.review_note:
        st.text("Проверка — " + item.review_note)
    if item.decision_note:
        st.text("Решение — " + item.decision_note)
    editing = item.status == "DRAFT"
    pending = item.status in {"DRAFT", "REVIEWED"}
    with st.form(f"decision_{item.id}_{item.status}"):
        prompt = st.text_area("Вопрос", value=question.prompt, disabled=not editing)
        options = [
            st.text_input(f"Вариант {i + 1}", value=option, disabled=not editing)
            for i, option in enumerate(question.options)
        ]
        key = st.number_input(
            "Номер верного варианта",
            min_value=1,
            max_value=len(options),
            value=question.correct_index + 1,
            disabled=not editing,
        )
        explanation = st.text_area("Объяснение", value=question.explanation, disabled=not editing)
        if not pending:
            st.form_submit_button("Решение сохранено", disabled=True)
            return
        note = st.text_input("Обоснование решения", max_chars=500)
        confirm = st.checkbox("Я сверил вопрос, варианты, ключ и объяснение с источником")
        save = st.form_submit_button("Завершить проверку" if editing else "Опубликовать задание")
        reject = st.form_submit_button("Отклонить")
    if not save and not reject:
        return
    if not note.strip() or (save and not confirm):
        st.warning("Укажите обоснование. Для проверки и публикации подтвердите сверку.")
        return
    status = "REJECTED" if reject else ("REVIEWED" if editing else "APPROVED")
    payload = {"expected": item.status, "status": status, "note": note}
    if status == "REVIEWED":
        payload["question"] = dict(
            prompt=prompt, options=options, correct_index=key - 1, explanation=explanation
        )
    client.request("POST", f"{QUEUE}/{item.id}/decision", Review, token=token, payload=payload)
    _notice(
        {
            "REVIEWED": "Проверка сохранена. Откройте «Проверены» для решения о публикации.",
            "REJECTED": "Задание отклонено.",
            "APPROVED": "Задание опубликовано в курсе.",
        }[status]
    )


def review_page(client: APIClient, token: str, user: User, pilot: Path):
    st.title("Проверка заданий")
    if user.role != "admin":
        st.warning("Раздел доступен администратору.")
        return
    if message := st.session_state.pop("review_notice", None):
        st.success(message)
    mode = st.radio("Очередь", ["Импорт", COLAB, *LABELS.values()], horizontal=True)
    try:
        targets = {
            str(t.competency_id): t
            for t in client.request("GET", QUEUE + "/targets", list[ReviewTarget], token=token)
        }
        if mode == COLAB:
            _colab(client, token, targets)
            return
        if mode == "Импорт":
            _import(client, token, targets, pilot)
            return
        stage = next(code for code, label in LABELS.items() if label == mode)
        page = st.number_input(
            "Страница", min_value=1, max_value=501, value=1, key=f"reviews_{stage}"
        )
        queue = client.request(
            "GET", f"{QUEUE}?status={stage}&offset={(page - 1) * 20}", list[Review], token=token
        )
        if not queue:
            st.info("На этой странице пока нет заданий.")
            return
        items = {str(q.id): q for q in queue}
        selected = st.selectbox(
            "Задание",
            list(items),
            format_func=lambda k: f"{items[k].question.prompt[:90]} · {k[:8]}",
        )
        item = items[selected]
        target = targets.get(str(item.competency_id))
        if target:
            st.write(f"{target.course} · {target.topic} · {target.competency}")
        else:
            st.warning("Тема снята с публикации.")
        _inspect(client, token, item)
    except BackendUnavailable as exc:
        if exc.status_code == 409:
            st.warning(
                "Версия изменилась, вопрос уже есть в курсе или тема заполнена. "
                "Проверьте очередь и материал перед повтором."
            )
        elif exc.status_code == 422:
            st.warning("Проверьте JSON, заполнение полей и уникальность вариантов ответа.")
        else:
            raise
