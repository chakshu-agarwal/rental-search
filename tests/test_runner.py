from pathlib import Path
from unittest.mock import patch

from rental_screener.pipeline.runner import run_pipeline, SOURCES
from rental_screener.models import PipelineRun

FIXTURES = Path(__file__).parent / "fixtures"


def test_sources_list_is_ordered():
    names = [s["name"] for s in SOURCES]
    assert names == ["crosswalk", "redfin", "zillow", "census", "bls", "hud", "insurance", "regulations", "merge"]


def test_run_pipeline_logs_to_pipeline_runs(db_session):
    run_pipeline(
        db_session,
        data_dir=FIXTURES,
        skip={"crosswalk", "redfin", "zillow", "census", "bls", "hud", "merge"},
    )

    runs = db_session.query(PipelineRun).all()
    assert len(runs) == 2  # insurance + regulations
    sources = {r.source for r in runs}
    assert sources == {"insurance", "regulations"}
    assert all(r.status == "completed" for r in runs)
    assert all(r.started_at is not None for r in runs)
    assert all(r.completed_at is not None for r in runs)


def test_run_pipeline_skip_flag(db_session):
    run_pipeline(
        db_session,
        data_dir=FIXTURES,
        skip={"crosswalk", "redfin", "zillow", "census", "bls", "hud", "insurance", "regulations", "merge"},
    )

    runs = db_session.query(PipelineRun).all()
    assert len(runs) == 0


def test_run_pipeline_only_flag(db_session):
    run_pipeline(
        db_session,
        data_dir=FIXTURES,
        only={"insurance"},
    )

    runs = db_session.query(PipelineRun).all()
    assert len(runs) == 1
    assert runs[0].source == "insurance"


def test_run_pipeline_records_failure(db_session):
    with patch("rental_screener.pipeline.runner._run_crosswalk", side_effect=RuntimeError("download failed")):
        run_pipeline(
            db_session,
            data_dir=FIXTURES,
            only={"crosswalk"},
        )

    runs = db_session.query(PipelineRun).all()
    assert len(runs) == 1
    assert runs[0].source == "crosswalk"
    assert runs[0].status == "failed"
