import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from bpium_edu.domain.users import User
from bpium_edu.repositories.postgres import PostgresRepository

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
bearer = HTTPBearer(auto_error=False)


def require_api_key(request: Request, key: Annotated[str | None, Depends(api_key_header)]) -> None:
    secret = request.app.state.settings.api_token
    expected = secret.get_secret_value() if secret else ""
    if expected and not secrets.compare_digest(key or "", expected):
        raise HTTPException(status_code=401, detail="Invalid API key")


def get_repository(request: Request) -> PostgresRepository:
    return request.app.state.repository


def get_token(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
    if not credentials or len(credentials.credentials) > 256:
        raise HTTPException(status_code=401, detail="Authentication required")
    return credentials.credentials


def current_user(
    token: Annotated[str, Depends(get_token)],
    repository: Annotated[PostgresRepository, Depends(get_repository)],
) -> User:
    return repository.user(token)


def admin_user(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator role required")
    return user
