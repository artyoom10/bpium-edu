import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from bpium_edu.api.security import admin_user, current_user, get_repository, require_api_key
from bpium_edu.domain import automation, routing
from bpium_edu.domain.users import User
from bpium_edu.repositories.postgres import PostgresRepository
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
from bpium_edu.schemas.nli import CheckText
from bpium_edu.schemas.scenario import ScenarioAttempt, ScenarioSubmission
from bpium_edu.schemas.search import Alignment, SearchResults
from bpium_edu.services import coach, guidance, semantic
from bpium_edu.services.nli import load_rubrics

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


@router.put("/admin/courses/{course_id}", response_model=Course, tags=["admin"])
def update_course(course_id: UUID, course: CourseCreate, user: Admin, repository: Repository):
    return repository.update_course(user.id, course_id, course)


@router.delete("/admin/courses/{course_id}", status_code=204, tags=["admin"])
def archive_course(course_id: UUID, user: Admin, repository: Repository):
    repository.archive(user.id, "course", course_id)
    return Response(status_code=204)


@router.get("/courses/{course_id}/topics", response_model=list[Topic], tags=["curriculum"])
def topics(course_id: UUID, user: Learner, repository: Repository):
    return repository.topics(user.id, course_id)


@router.post("/admin/topics", response_model=Topic, status_code=201, tags=["admin"])
def create_topic(topic: TopicCreate, user: Admin, repository: Repository):
    return repository.save_topic(user.id, topic)


@router.put("/admin/topics/{topic_id}", response_model=Topic, tags=["admin"])
def update_topic(topic_id: UUID, topic: TopicCreate, user: Admin, repository: Repository):
    return repository.save_topic(user.id, topic, topic_id)


@router.delete("/admin/topics/{topic_id}", status_code=204, tags=["admin"])
def archive_topic(topic_id: UUID, user: Admin, repository: Repository):
    repository.archive(user.id, "topic", topic_id)
    return Response(status_code=204)


@router.get("/topics/{topic_id}/tasks", response_model=list[Task], tags=["learning"])
def tasks(topic_id: UUID, user: Learner, repository: Repository):
    return repository.tasks(user.id, topic_id)


@router.post("/tasks/{task_id}/attempts", response_model=Attempt, tags=["learning"])
def submit(task_id: UUID, submission: Submission, user: Learner, repository: Repository):
    return repository.submit(user.id, task_id, submission)


@router.get("/attempts", response_model=list[Attempt], tags=["learning"])
def attempts(user: Learner, repository: Repository, offset: int = Query(default=0, ge=0, le=10000)):
    return repository.attempts(user.id, offset)


@router.get("/courses/{course_id}/recommendation", tags=["learning"])
def recommendation(course_id: UUID, user: Learner, repository: Repository) -> Recommendation | None:
    return repository.recommendation(user.id, course_id)


@router.post("/automation/attempts", tags=["learning"])
def submit_automation(
    answer: automation.Submission, user: Learner, repository: Repository
) -> automation.Verdict:
    result = automation.check(answer)
    repository.save_automation(
        user.id, answer.request_id, answer.skill, answer.value, result.passed
    )
    return result


@router.post("/automation/hints", tags=["learning"])
def hints(request: Request, item: guidance.Query) -> list[guidance.Suggestion]:
    if request.app.state.settings.ml_mode != "local":
        raise HTTPException(503, "Local model disabled")
    try:
        return guidance.suggest(item)
    except semantic.ModelUnavailable as exc:
        raise HTTPException(503, "Local model unavailable") from exc


@router.post("/automation/control", tags=["learning"])
def submit_route(control: routing.Control, user: Learner, repository: Repository) -> routing.Report:
    report = routing.grade(control.plan)
    repository.save_automation(
        user.id,
        control.request_id,
        "control",
        json.dumps(control.plan.model_dump(), sort_keys=True),
        report.score == len(report.checks),
    )
    return report


@router.get("/automation/attempts", tags=["learning"])
def automation_progress(user: Learner, repository: Repository) -> dict:
    return repository.automation_progress(user.id)


@router.post("/scenarios/purchase/attempts", tags=["learning"])
def save_scenario(
    submission: ScenarioSubmission, user: Learner, repository: Repository
) -> ScenarioAttempt:
    return repository.save_scenario(user.id, submission)


@router.get("/scenarios/purchase/attempts", tags=["learning"])
def scenario_history(
    user: Learner, repository: Repository, offset: int = Query(default=0, ge=0, le=10000)
) -> list[ScenarioAttempt]:
    return repository.scenario_history(user.id, offset)


@router.get("/progress", response_model=list[Progress], tags=["learning"])
def progress(user: Learner, repository: Repository):
    return repository.progress(user.id)


@router.get("/materials/search", response_model=SearchResults, tags=["search"])
def search(
    request: Request,
    user: Learner,
    repository: Repository,
    q: str = Query(min_length=2, max_length=300),
    limit: int = Query(default=5, ge=1, le=10),
    by_meaning: bool = False,
):
    if by_meaning:
        if request.app.state.settings.ml_mode == "local" and semantic.installed() and q.strip():
            chunks = repository.visible_chunks(user.id, semantic.MAX_PASSAGES + 1)
            try:
                return semantic.rank(q.strip(), chunks, limit)
            except semantic.ModelUnavailable:
                pass
        fallback = repository.search(user.id, q.strip(), limit)
        return fallback.model_copy(update={"method": "lexical_fallback"})
    return repository.search(user.id, q.strip(), limit)


@router.post("/reasoning/review", tags=["learning"])
def review_solution(request: Request, item: coach.ReviewRequest) -> coach.Review:
    rubric = load_rubrics().get(item.code)
    if rubric is None:
        raise HTTPException(422, "Unknown exercise")
    scorer = semantic.score if request.app.state.settings.ml_mode == "local" else None
    try:
        return coach.review(item, rubric, scorer)
    except ValueError as exc:
        raise HTTPException(422, "Expected 1–24 sentences") from exc


@router.post("/reasoning/passages", tags=["learning"])
def match_passages(request: Request, item: CheckText) -> Alignment:
    rubric = load_rubrics().get(item.code)
    if rubric is None:
        raise HTTPException(422, "Unknown exercise")
    if request.app.state.settings.ml_mode != "local":
        raise HTTPException(503, "Local model disabled")
    try:
        return semantic.align(item.text, list(rubric.criteria))
    except ValueError as exc:
        raise HTTPException(422, "Expected 2–24 sentences") from exc
    except semantic.ModelUnavailable as exc:
        raise HTTPException(503, "Local model unavailable") from exc
