from uuid import UUID

from psycopg.types.json import Jsonb

from bpium_edu.repositories.postgres import (
    InvalidSubmission,
    PostgresRepository,
    RecordConflict,
    RecordNotFound,
)
from bpium_edu.schemas.generation import parse_draft
from bpium_edu.schemas.review import Decision, NewDraft, Review, ReviewTarget, Status

TARGETS = """
    select k.id as competency_id, k.code, k.title as competency, c.title as course,
        t.title as topic, t.source_url, t.verified_at, private.material_hash(t) as material_hash
    from competencies k join topics t on t.id=k.topic_id join courses c on c.id=t.course_id
    where t.published and c.published and t.source_url is not null and t.verified_at is not null
"""


class ReviewRepository:
    def __init__(self, storage: PostgresRepository, actor: UUID):
        self.storage = storage
        self.actor = actor

    def targets(self) -> list[ReviewTarget]:
        with self.storage.connection(self.actor) as conn:
            rows = conn.execute(TARGETS + " order by c.slug,t.position,k.code").fetchall()
        return [ReviewTarget.model_validate(row) for row in rows]

    def submit(self, draft: NewDraft) -> Review:
        try:
            question = Jsonb(parse_draft(draft.raw).model_dump())
        except ValueError:
            raise InvalidSubmission from None
        with self.storage.connection(self.actor) as conn:
            target = conn.execute(
                TARGETS + " and k.id=%s for share of t,c,k", (draft.competency_id,)
            ).fetchone()
            if not target:
                raise RecordNotFound
            if target["material_hash"] != draft.material_hash:
                raise RecordConflict
            row = conn.execute(
                "insert into private.question_reviews(competency_id,original,question,model,"
                "revision,prompt_version,difficulty,source_url,verified_at,material_hash)"
                " values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning *",
                (
                    draft.competency_id,
                    question,
                    question,
                    draft.model,
                    draft.revision,
                    draft.prompt_version,
                    draft.difficulty,
                    target["source_url"],
                    target["verified_at"],
                    target["material_hash"],
                ),
            ).fetchone()
            return Review.model_validate(row)

    def queue(self, status: Status, offset: int) -> list[Review]:
        with self.storage.connection(self.actor) as conn:
            rows = conn.execute(
                "select * from private.question_reviews where status=%s "
                "order by created_at desc,id limit 20 offset %s",
                (status, offset),
            ).fetchall()
        return [Review.model_validate(row) for row in rows]

    def decide(self, draft_id: UUID, change: Decision) -> Review:
        with self.storage.connection(self.actor) as conn:
            row = conn.execute(
                "select * from private.decide_question(%s,%s,%s,%s,%s)",
                (
                    draft_id,
                    change.expected,
                    change.status,
                    change.note,
                    Jsonb(change.question.model_dump()) if change.question else None,
                ),
            ).fetchone()
            return Review.model_validate(row)
