"""Insert the reviewed introductory course; never overwrite existing content."""

import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import psycopg
from dotenv import dotenv_values
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[1]


def content_id(key: str):
    return uuid5(NAMESPACE_URL, "https://github.com/artyoom10/bpium-edu/content/" + key)


def seed(conn: psycopg.Connection) -> None:
    with conn.transaction():
        for filename in ("foundation.json", "business.json"):
            data = json.loads((ROOT / "content" / filename).read_text(encoding="utf-8"))
            seed_course(conn, data)


def seed_course(conn: psycopg.Connection, data: dict) -> None:
    course = data["course"]
    course_id = content_id(course["slug"])
    with conn.transaction():
        conn.execute(
            "insert into courses(id,slug,title,description,published) values (%s,%s,%s,%s,true) "
            "on conflict(id) do nothing",
            (course_id, course["slug"], course["title"], course["description"]),
        )
        for position, topic in enumerate(data["topics"]):
            topic_id = content_id(topic["code"])
            competency_id = content_id(topic["code"] + "-skill")
            body = topic["body"]
            if topic.get("additional_source"):
                body += "\n\nДополнительный источник: " + topic["additional_source"]
            conn.execute(
                "insert into topics(id,course_id,title,position,body,source_url,"
                "verified_at,published) "
                "values (%s,%s,%s,%s,%s,%s,%s,true) on conflict(id) do nothing",
                (
                    topic_id,
                    course_id,
                    topic["title"],
                    position,
                    body,
                    topic["source_url"],
                    data["version"],
                ),
            )
            conn.execute(
                "insert into competencies(id,topic_id,code,title) values (%s,%s,%s,%s) "
                "on conflict(id) do nothing",
                (competency_id, topic_id, topic["code"], topic["title"]),
            )
            for index, question in enumerate(topic["questions"]):
                task_id = content_id(f"{topic['code']}-question-{index}")
                conn.execute(
                    "insert into tasks(id,topic_id,competency_id,prompt,options,"
                    "task_type,verification_status,"
                    "source_url,verified_at,position) "
                    "values (%s,%s,%s,%s,%s,%s,'APPROVED',%s,%s,%s) "
                    "on conflict(id) do nothing",
                    (
                        task_id,
                        topic_id,
                        competency_id,
                        question["prompt"],
                        Jsonb(question.get("options", [])),
                        "numeric" if "correct_value" in question else "multiple_choice",
                        topic["source_url"],
                        data["version"],
                        index,
                    ),
                )
                conn.execute(
                    "insert into private.answer_keys(task_id,correct_index,explanation,"
                    "correct_value) "
                    "values (%s,%s,%s,%s) "
                    "on conflict(task_id) do nothing",
                    (
                        task_id,
                        question.get("correct_index"),
                        question["explanation"],
                        question.get("correct_value"),
                    ),
                )


if __name__ == "__main__":
    config = dotenv_values(ROOT / ".env")
    with psycopg.connect(config["BPIUM_DB_ADMIN_DSN"]) as connection:
        seed(connection)
    print("Foundation and business courses seeded; existing records preserved")
