from rental_screener.pipeline.regulations import load_regulations
from rental_screener.models import StateRegulation


def test_load_regulations_seeds_excluded_states(db_session):
    stats = load_regulations(db_session)

    excluded = (
        db_session.query(StateRegulation)
        .filter(StateRegulation.is_excluded == True)
        .all()
    )
    excluded_codes = {r.state_code for r in excluded}
    assert excluded_codes == {"CA", "NY", "OR", "NJ", "MD", "DC", "MN", "ME"}
    assert stats["records_processed"] == 8


def test_load_regulations_is_idempotent(db_session):
    load_regulations(db_session)
    load_regulations(db_session)

    count = db_session.query(StateRegulation).count()
    assert count == 8
