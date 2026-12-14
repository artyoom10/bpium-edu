from contextlib import contextmanager
from hashlib import sha256
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from bpium_edu.core.config import Settings
from bpium_edu.domain.recommendation import Candidate, recommend
from bpium_edu.domain.scenario import evaluate
from bpium_edu.domain.users import User
from bpium_edu.schemas.curriculum import (
    Attempt,
    Course,
    CourseCreate,
    Progress,
    Recommendation,
    Submission,
    Task,
    Topic,
    TopicCreate,
)
from bpium_edu.schemas.scenario import ScenarioAttempt, ScenarioSubmission
from bpium_edu.schemas.search import SearchResults, SourceFragment


class StorageUnavailable(Exception):
    pass


class InvalidSession(Exception):
    pass


class AccessDenied(Exception):
    pass


class RecordConflict(Exception):
    pass


class RecordNotFound(Exception):
    pass


class InvalidSubmission(Exception):
    pass


def token_digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


class PostgresRepository:
    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def configured(self) -> bool:
        return bool(self.settings.database_url)

    @contextmanager
    def connection(self, actor: UUID | None = None):
        if not self.configured:
            raise StorageUnavailable
        try:
            with psycopg.connect(
                self.settings.database_url.get_secret_value(),
                connect_timeout=3,
                options="-c statement_timeout=5000",
                row_factory=dict_row,
            ) as conn:
                role = conn.execute(
                    "select rolsuper, rolbypassrls from pg_roles where rolname=current_user"
                ).fetchone()
                if role["rolsuper"] or role["rolbypassrls"]:
                    raise StorageUnavailable("Application role must not bypass RLS")
                conn.execute("select set_config('app.user_id', %s, true)", (str(actor or ""),))
                yield conn
        except (psycopg.errors.UniqueViolation, psycopg.errors.SerializationFailure):
            raise RecordConflict from None
        except psycopg.errors.InsufficientPrivilege:
            raise AccessDenied from None
        except psycopg.errors.NoDataFound:
            raise RecordNotFound from None
        except (
            psycopg.errors.InvalidParameterValue,
            psycopg.errors.CheckViolation,
            psycopg.errors.ForeignKeyViolation,
        ):
            raise InvalidSubmission from None
        except psycopg.Error:
            raise StorageUnavailable from None

    def health(self) -> bool:
        with self.connection() as conn:
            # Also check that schema migrations have created the expected tables.
            conn.execute("select id from public.courses limit 0")
            conn.execute("select id from public.tasks limit 0")
            conn.execute("select id from private.question_reviews limit 0")
            conn.execute("select answer_value from public.task_attempts limit 0")
        return True

    def register(self, username: str, password_hash: str) -> UUID:
        with self.connection() as conn:
            return conn.execute(
                "select private.register_user(%s, %s) as id", (username, password_hash)
            ).fetchone()["id"]

    def credentials(self, username: str) -> dict | None:
        with self.connection() as conn:
            return conn.execute(
                "select * from private.lookup_credentials(%s)", (username,)
            ).fetchone()

    def create_session(self, user_id: UUID, token: str) -> None:
        with self.connection() as conn:
            conn.execute("select private.create_session(%s, %s)", (user_id, token_digest(token)))

    def user(self, token: str) -> User:
        with self.connection() as conn:
            row = conn.execute(
                "select * from private.resolve_session(%s)", (token_digest(token),)
            ).fetchone()
        if row is None:
            raise InvalidSession
        return User.model_validate(row)

    def logout(self, token: str) -> None:
        with self.connection() as conn:
            conn.execute("select private.revoke_session(%s)", (token_digest(token),))

    def courses(self, actor: UUID, offset: int = 0) -> list[Course]:
        with self.connection(actor) as conn:
            rows = conn.execute(
                "select id,slug,title,description,published from courses "
                "order by slug limit 50 offset %s",
                (offset,),
            ).fetchall()
        return [Course.model_validate(row) for row in rows]

    def create_course(self, actor: UUID, course: CourseCreate) -> Course:
        with self.connection(actor) as conn:
            row = conn.execute(
                "insert into courses(slug,title,description,published) values (%s,%s,%s,%s) "
                "returning id,slug,title,description,published",
                (course.slug, course.title, course.description, course.published),
            ).fetchone()
        return Course.model_validate(row)

    def update_course(self, actor: UUID, course_id: UUID, course: CourseCreate) -> Course:
        with self.connection(actor) as conn:
            row = conn.execute(
                "update courses set slug=%s,title=%s,description=%s,published=%s where id=%s "
                "returning id,slug,title,description,published",
                (course.slug, course.title, course.description, course.published, course_id),
            ).fetchone()
        if not row:
            raise RecordNotFound
        return Course.model_validate(row)

    def topics(self, actor: UUID, course_id: UUID) -> list[Topic]:
        with self.connection(actor) as conn:
            rows = conn.execute(
                "select * from topics where course_id=%s order by position,id limit 100",
                (course_id,),
            ).fetchall()
        return [Topic.model_validate(row) for row in rows]

    def save_topic(self, actor: UUID, topic: TopicCreate, topic_id: UUID | None = None) -> Topic:
        values = (
            topic.course_id,
            topic.title,
            topic.position,
            topic.body,
            str(topic.source_url) if topic.source_url else None,
            topic.verified_at,
            topic.published,
        )
        with self.connection(actor) as conn:
            if topic_id:
                row = conn.execute(
                    "update topics set course_id=%s,title=%s,position=%s,body=%s,source_url=%s,"
                    "verified_at=%s,published=%s where id=%s returning *",
                    (*values, topic_id),
                ).fetchone()
            else:
                row = conn.execute(
                    "insert into topics(course_id,title,position,body,source_url,"
                    "verified_at,published) "
                    "values (%s,%s,%s,%s,%s,%s,%s) returning *",
                    values,
                ).fetchone()
        if not row:
            raise RecordNotFound
        return Topic.model_validate(row)

    def archive(self, actor: UUID, entity: str, record_id: UUID) -> None:
        # Identifiers are selected from this fixed mapping, never supplied by HTTP.
        query = {
            "course": "update courses set published=false where id=%s returning id",
            "topic": "update topics set published=false where id=%s returning id",
        }[entity]
        with self.connection(actor) as conn:
            if not conn.execute(query, (record_id,)).fetchone():
                raise RecordNotFound

    def tasks(self, actor: UUID, topic_id: UUID) -> list[Task]:
        with self.connection(actor) as conn:
            rows = conn.execute(
                "select id,topic_id,competency_id,task_type,prompt,options,source_url,verified_at "
                "from tasks where topic_id=%s and verification_status='APPROVED' "
                "order by position,id limit 100",
                (topic_id,),
            ).fetchall()
        return [Task.model_validate(row) for row in rows]

    def submit(self, actor: UUID, task_id: UUID, submission: Submission) -> Attempt:
        with self.connection(actor) as conn:
            row = conn.execute(
                "select * from private.submit_task(%s,%s,%s,%s)",
                (task_id, submission.answer_index, submission.answer_value, submission.request_id),
            ).fetchone()
        return Attempt.model_validate(row)

    def attempts(self, actor: UUID, offset: int = 0) -> list[Attempt]:
        with self.connection(actor) as conn:
            rows = conn.execute(
                "select * from task_attempts where user_id=%s "
                "order by attempt_no desc limit 50 offset %s",
                (actor, offset),
            ).fetchall()
        return [Attempt.model_validate(row) for row in rows]

    def recommendation(self, actor: UUID, course_id: UUID) -> Recommendation | None:
        with self.connection(actor) as conn:
            rows = conn.execute(
                """select q.id task_id,q.competency_id,q.position,q.task_type='numeric' as numeric,
                          coalesce(a.attempts,0) attempts,a.score,a.created_at last_at
                   from tasks q join topics t on t.id=q.topic_id
                   join courses c on c.id=t.course_id
                   left join lateral (
                       select score,created_at,count(*) over () attempts from task_attempts
                       where user_id=%s and task_id=q.id order by attempt_no desc limit 1
                   ) a on true
                   where c.id=%s and c.published and t.published
                     and q.verification_status='APPROVED'
                   order by t.position,t.id,q.position,q.id""",
                (actor, course_id),
            ).fetchall()
            choice = recommend([Candidate(**row) for row in rows])
            if not choice:
                return None
            row = conn.execute(
                """select to_jsonb(t) topic,to_jsonb(q) task from tasks q
                   join topics t on t.id=q.topic_id join courses c on c.id=t.course_id
                   where q.id=%s and c.id=%s and c.published and t.published
                     and q.verification_status='APPROVED'""",
                (choice.item.task_id, course_id),
            ).fetchone()
        if not row:
            return None
        return Recommendation(**row, reason=choice.reason, level=choice.item.level)

    def save_automation(
        self, actor: UUID, request_id: UUID, skill: str, value: str, passed: bool
    ) -> None:
        digest = sha256(value.encode()).hexdigest()
        with self.connection(actor) as conn:
            conn.execute(
                """insert into automation_attempts(user_id,request_id,skill,answer_hash,passed)
                   values (%s,%s,%s,%s,%s) on conflict (user_id,request_id) do nothing""",
                (actor, request_id, skill, digest, passed),
            )
            previous = conn.execute(
                """select skill,answer_hash from automation_attempts
                   where user_id=%s and request_id=%s""",
                (actor, request_id),
            ).fetchone()
            if previous != {"skill": skill, "answer_hash": digest}:
                raise RecordConflict

    def automation_progress(self, actor: UUID) -> dict:
        with self.connection(actor) as conn:
            rows = conn.execute(
                """select skill,bool_or(passed) as passed,count(*) as tries
                   from automation_attempts where user_id=%s group by skill""",
                (actor,),
            ).fetchall()
        return {r["skill"]: {"passed": r["passed"], "tries": r["tries"]} for r in rows}

    def save_scenario(self, actor: UUID, submission: ScenarioSubmission) -> ScenarioAttempt:
        checks = evaluate(submission.graph)
        with self.connection(actor) as conn:
            conn.execute(
                """insert into scenario_attempts(user_id,request_id,mode,graph,checks,score)
                   values (%s,%s,%s,%s,%s,%s) on conflict (user_id,request_id) do nothing""",
                (
                    actor,
                    submission.request_id,
                    submission.mode,
                    Jsonb(submission.graph.model_dump()),
                    Jsonb(checks),
                    sum(checks.values()),
                ),
            )
            row = conn.execute(
                """select id,request_id,mode,graph,checks,score,created_at from scenario_attempts
                   where user_id=%s and request_id=%s""",
                (actor, submission.request_id),
            ).fetchone()
            attempt = ScenarioAttempt.model_validate(row)
            if attempt.mode != submission.mode or attempt.graph != submission.graph:
                raise RecordConflict
        return attempt

    def scenario_history(self, actor: UUID, offset: int) -> list[ScenarioAttempt]:
        with self.connection(actor) as conn:
            rows = conn.execute(
                """select id,request_id,mode,graph,checks,score,created_at from scenario_attempts
                   where user_id=%s order by created_at desc,id limit 10 offset %s""",
                (actor, offset),
            ).fetchall()
        return [ScenarioAttempt.model_validate(row) for row in rows]

    def progress(self, actor: UUID) -> list[Progress]:
        with self.connection(actor) as conn:
            rows = conn.execute(
                """select c.id as competency_id,c.title,
                          coalesce(avg(coalesce(last_answer.score,0)),0) as mastery,
                          coalesce(p.attempts,0) as attempts
                   from competencies c
                   left join skill_progress p on p.competency_id=c.id and p.user_id=%s
                   left join tasks q on q.competency_id=c.id and q.verification_status='APPROVED'
                   left join lateral (
                       select a.score from task_attempts a where a.user_id=%s and a.task_id=q.id
                       order by a.attempt_no desc limit 1
                   ) last_answer on true
                   group by c.id,p.attempts order by c.code""",
                (actor, actor),
            ).fetchall()
        return [Progress.model_validate(row) for row in rows]

    def visible_chunks(self, actor: UUID, limit: int) -> list[SourceFragment]:
        # RLS on material_chunks restricts even administrators to published material.
        with self.connection(actor) as conn:
            rows = conn.execute(
                "select m.id,m.topic_id,m.title,m.content,t.source_url,t.verified_at,"
                "encode(sha256(convert_to(t.title || E'\\n' || t.body,'UTF8')),'hex') "
                "as content_sha256,0 as rank "
                "from material_chunks m join topics t on t.id=m.topic_id "
                "where m.content not like 'Дополнительный источник: %%' "
                "order by m.topic_id,m.position limit %s",
                (limit,),
            ).fetchall()
        return [SourceFragment.model_validate(row) for row in rows]

    def search(self, actor: UUID, query: str, limit: int = 5) -> SearchResults:
        with self.connection(actor) as conn:
            rows = conn.execute(
                "select m.id,m.topic_id,m.title,m.content,t.source_url,t.verified_at,"
                "encode(sha256(convert_to(t.title || E'\\n' || t.body,'UTF8')),'hex') "
                "as content_sha256,ts_rank_cd(m.search_vector,q.query) as rank "
                "from material_chunks m join topics t on t.id=m.topic_id "
                "cross join websearch_to_tsquery('russian',"
                "public.search_normalize(%s)) as q(query) "
                "where m.search_vector @@ q.query "
                "and numnode(q.query)>0 and querytree(q.query)<>'T' "
                "and m.content not like 'Дополнительный источник: %%' "
                "order by rank desc,m.topic_id,m.position limit %s",
                (query, limit),
            ).fetchall()
        return SearchResults(fragments=[SourceFragment.model_validate(row) for row in rows])
