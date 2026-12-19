from fastapi import Request

from core.db import Database
from repositories.jobs_repo import JobsRepository
from repositories.profiles_repo import AssessmentProfilesRepository


def get_db(request: Request) -> Database:
    """Return the application Database instance."""
    return request.app.state.db


def get_jobs_repo(request: Request) -> JobsRepository:
    """Return a JobsRepository bound to the application Database."""
    return JobsRepository(get_db(request))


def get_profiles_repo(request: Request) -> AssessmentProfilesRepository:
    """Return an AssessmentProfilesRepository bound to the application Database."""
    return AssessmentProfilesRepository(get_db(request))
