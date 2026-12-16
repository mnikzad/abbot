# Abbot

Automated job-intake, extraction, evaluation, and human-in-the-loop application pipeline backed by an event-sourced Postgres model, **n8n** workflows, and **Toolkit** browser tools.

## Pipeline & Data

**Job**:
Canonical discovered job posting (`jobs` row) holding raw source metadata, URLs, and extracted descriptions without mutable stage status columns.
_Avoid_: Ad, listing, posting record

**Job Event**:
Append-only business history entry (`job_events`) recording a stage transition across `intake`, `filter`, `extract`, `assess`, or `apply`.
_Avoid_: Audit log, checkpoint

**Job Snapshot**:
Projected read model (`job_current_state`) holding the latest `(created_at, id)` status per stage for queue selection.
_Avoid_: Status cache, job state table

**Toolkit**:
Orchestrator-agnostic FastAPI service (`abbot-toolkit`) providing non-workflow capabilities n8n lacks natively, such as Playwright/CDP browser scraping.
_Avoid_: Workflow engine, AI proxy

## Assessment & Triage

**Assessment Profile**:
Versioned configuration (`assessment_profiles`) containing a candidate summary, **Knockout Rules**, **Weighted Criteria**, and **Triage Thresholds**.
_Avoid_: Rubric config, prompt settings

**Knockout Rule**:
Hard binary eligibility constraint evaluated before or alongside **Weighted Criteria**, optionally carrying deterministic company or keyword matchers.
_Avoid_: Pre-filter, hard reject (belongs to `filter` stage)

**Weighted Criterion**:
Soft preference scored from `0` to `100` (or `null` when unknown) with textual evidence and a positive weight.
_Avoid_: Filter rule, threshold

**Job Assessment**:
Analytical evaluation of a **Job** against an **Assessment Profile**, producing knockout verdicts, criterion scores, weighted score, confidence, highlights, red flags, and open questions.
_Avoid_: Triage, shortlist routing

**Triage Threshold**:
Policy cutoff applied after **Job Assessment** to classify a scored **Job** into an actionable **Assess Status** bucket without re-running evaluation.
_Avoid_: Assessment score, filter bar

**Assess Status**:
Canonical outcome written by `assess.job_post`: `shortlisted`, `maybe`, `skipped`, or `incomplete`.
_Avoid_: `fit`, `scored`, `rejected` (`rejected` belongs to `filter_status`)

**Fact Source**:
Provenance label distinguishing whether a **Job Assessment** evaluated an `extracted_page` description or email/intake `metadata`.
_Avoid_: Intake source
