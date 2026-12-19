from typing import Annotated

from fastapi import APIRouter, Depends

from api.deps import get_profiles_repo
from api.schemas import AssessmentProfileResponse
from repositories.profiles_repo import AssessmentProfilesRepository

router = APIRouter(prefix="/assessment-profiles", tags=["assessment-profiles"])


@router.get("/active")
async def get_active_assessment_profile(
    repo: Annotated[AssessmentProfilesRepository, Depends(get_profiles_repo)],
) -> AssessmentProfileResponse:
    """Return the active assessment profile configuration."""
    record = await repo.get_active_profile()
    return AssessmentProfileResponse.from_domain(record)
