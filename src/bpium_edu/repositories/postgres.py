from contextlib import contextmanager
from hashlib import sha256
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from bpium_edu.core.config import Settings
from bpium_edu.domain.users import User
from bpium_edu.schemas.curriculum import Course, CourseCreate


class StorageUnavailable(Exception):
    pass


class InvalidSession(Exception):
    pass


class AccessDenied(Exception):
    pass


class RecordConflict(Exception):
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
        except psycopg.errors.UniqueViolation:
            raise RecordConflict from None
        except psycopg.errors.InsufficientPrivilege:
            raise AccessDenied from None
        except psycopg.Error:
            raise StorageUnavailable from None

    def health(self) -> bool:
        with self.connection() as conn:
            # Also check that schema migrations have created the expected tables.
            conn.execute("select id from public.courses limit 0")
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
