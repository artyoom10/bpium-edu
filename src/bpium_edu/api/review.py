from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from bpium_edu.api.curriculum import Admin, Repository
from bpium_edu.api.security import require_api_key
from bpium_edu.repositories.postgres import RecordConflict
from bpium_edu.repositories.review import ReviewRepository
from bpium_edu.schemas.review import Decision, NewDraft, Review, ReviewTarget, Status
from bpium_edu.services.colab import ColabResult

router = APIRouter(
    prefix="/api/v1/admin/reviews", tags=["moderation"], dependencies=[Depends(require_api_key)]
)


def get_reviews(user: Admin, repository: Repository) -> ReviewRepository:
    return ReviewRepository(repository, user.id)


Reviews = Annotated[ReviewRepository, Depends(get_reviews)]


@router.get("/targets")
def targets(reviews: Reviews) -> list[ReviewTarget]:
    return reviews.targets()


@router.post("", status_code=201)
def submit(body: NewDraft, reviews: Reviews) -> Review:
    return reviews.submit(body)


@router.get("")
def queue(
    reviews: Reviews, status: Status = "DRAFT", offset: int = Query(0, ge=0, le=10000)
) -> list[Review]:
    return reviews.queue(status, offset)


@router.post("/colab", status_code=201)
def import_colab(result: ColabResult, reviews: Reviews) -> Review:
    draft = result.draft(reviews.targets())
    if draft is None:
        raise RecordConflict
    return reviews.submit(draft)


@router.post("/{draft_id}/decision")
def decide(draft_id: UUID, body: Decision, reviews: Reviews) -> Review:
    return reviews.decide(draft_id, body)
