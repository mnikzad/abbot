from uuid import uuid4

import pytest

from domain.models import (
    CommitStageCommand,
    JobPatch,
    JobUpsert,
    Stage,
    StageEventInput,
)


def test_commit_stage_command_accepts_upsert_without_job_id():
    cmd = CommitStageCommand(
        job_upsert=JobUpsert(source="gmail", raw_url="https://example.com/jobs/1"),
        event=StageEventInput(stage=Stage.FILTER, status="pending", only_if_missing_stage=True),
    )
    assert cmd.job_id is None
    assert cmd.job_upsert is not None


def test_commit_stage_command_rejects_upsert_and_patch_together():
    with pytest.raises(ValueError, match="cannot both be provided"):
        CommitStageCommand(
            job_id=uuid4(),
            job_upsert=JobUpsert(source="gmail", raw_url="https://example.com/jobs/1"),
            job_patch=JobPatch(title="Engineer"),
            event=StageEventInput(stage=Stage.EXTRACT, status="extracted"),
        )


def test_commit_stage_command_requires_job_id_without_upsert():
    with pytest.raises(ValueError, match="job_id is required"):
        CommitStageCommand(
            job_patch=JobPatch(title="Engineer"),
            event=StageEventInput(stage=Stage.EXTRACT, status="extracted"),
        )


def test_commit_stage_command_rejects_blank_status():
    with pytest.raises(ValueError, match="non-empty"):
        CommitStageCommand(
            job_id=uuid4(),
            event=StageEventInput(stage=Stage.FILTER, status="   "),
        )
