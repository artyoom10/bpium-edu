from collections import OrderedDict
from threading import Lock
from time import monotonic
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from bpium_edu.api.security import get_repository, get_token, require_api_key
from bpium_edu.repositories.postgres import PostgresRepository
from bpium_edu.schemas.auth import Credentials, Session
from bpium_edu.services.auth import AuthService

router = APIRouter(prefix="/api/v1/auth", tags=["auth"], dependencies=[Depends(require_api_key)])
Repository = Annotated[PostgresRepository, Depends(get_repository)]


class AuthRateLimit:
    """Single-process bounded limiter. Deploy one worker for the local demo."""

    def __init__(self):
        self.entries = OrderedDict()
        self.lock = Lock()

    def allow(self, key: str) -> bool:
        now = monotonic()
        with self.lock:
            count, deadline = self.entries.pop(key, (0, now + 60))
            if now >= deadline:
                count, deadline = 0, now + 60
            self.entries[key] = (count + 1, deadline)
            if len(self.entries) > 10000:
                self.entries.popitem(last=False)
            return count < 20


def throttle(request: Request) -> None:
    host = request.client.host if request.client else "unknown"
    if not request.app.state.auth_limiter.allow(host):
        raise HTTPException(
            status_code=429, detail="Too many attempts", headers={"Retry-After": "60"}
        )


@router.post("/register", status_code=201, dependencies=[Depends(throttle)])
def register(credentials: Credentials, repository: Repository) -> dict:
    AuthService(repository).register(credentials.username, credentials.password.get_secret_value())
    return {"status": "registered"}


@router.post("/login", response_model=Session, dependencies=[Depends(throttle)])
def login(credentials: Credentials, repository: Repository, response: Response) -> Session:
    token = AuthService(repository).login(
        credentials.username, credentials.password.get_secret_value()
    )
    response.headers["Cache-Control"] = "no-store"
    return Session(access_token=token)


@router.post("/logout", status_code=204)
def logout(token: Annotated[str, Depends(get_token)], repository: Repository) -> Response:
    repository.logout(token)
    return Response(status_code=204)
