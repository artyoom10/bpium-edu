import secrets

from pwdlib import PasswordHash

from bpium_edu.repositories.postgres import InvalidSession, PostgresRepository

password_hasher = PasswordHash.recommended()
# Equal-cost verification for unknown users reduces username timing differences.
dummy_hash = password_hasher.hash("not-a-user-password")


class AuthService:
    def __init__(self, repository: PostgresRepository):
        self.repository = repository

    def register(self, username: str, password: str) -> None:
        self.repository.register(username, password_hasher.hash(password))

    def login(self, username: str, password: str) -> str:
        row = self.repository.credentials(username)
        valid = password_hasher.verify(password, row["password_hash"] if row else dummy_hash)
        if not valid or not row:
            raise InvalidSession
        token = secrets.token_urlsafe(32)
        self.repository.create_session(row["id"], token)
        return token
