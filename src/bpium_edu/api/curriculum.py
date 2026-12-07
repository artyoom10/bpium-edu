from typing import Annotated

from fastapi import APIRouter, Depends, Query

from bpium_edu.api.security import admin_user, current_user, get_repository, require_api_key
from bpium_edu.domain.users import User
from bpium_edu.repositories.postgres import PostgresRepository
from bpium_edu.schemas.curriculum import Course, CourseCreate

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_api_key)])
Repository = Annotated[PostgresRepository, Depends(get_repository)]
Learner = Annotated[User, Depends(current_user)]
Admin = Annotated[User, Depends(admin_user)]


@router.get("/me", response_model=User, tags=["auth"])
def me(user: Learner) -> User:
    return user


@router.get("/courses", response_model=list[Course], tags=["curriculum"])
def courses(
    user: Learner,
    repository: Repository,
    offset: int = Query(default=0, ge=0, le=10000),
) -> list[Course]:
    return repository.courses(user.id, offset)


@router.post("/admin/courses", response_model=Course, status_code=201, tags=["admin"])
def create_course(course: CourseCreate, user: Admin, repository: Repository) -> Course:
    return repository.create_course(user.id, course)
