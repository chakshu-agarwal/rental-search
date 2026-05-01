from rental_screener.pipeline.insurance import load_insurance
from rental_screener.models import ZipData


def test_load_insurance_sets_known_states(db_session):
    """Insurance lookup sets annual premium for ZIPs with known states."""
    db_session.add(ZipData(zip_code="44105", state="OH"))
    db_session.add(ZipData(zip_code="33101", state="FL"))
    db_session.commit()

    stats = load_insurance(db_session)

    oh_zip = db_session.query(ZipData).filter_by(zip_code="44105").one()
    fl_zip = db_session.query(ZipData).filter_by(zip_code="33101").one()

    assert oh_zip.insurance_annual is not None
    assert fl_zip.insurance_annual is not None
    assert fl_zip.insurance_annual > oh_zip.insurance_annual
    assert stats["records_processed"] == 2


def test_load_insurance_skips_unknown_states(db_session):
    """ZIPs in states not in the lookup table get None for insurance."""
    db_session.add(ZipData(zip_code="00901", state="PR"))
    db_session.commit()

    load_insurance(db_session)

    pr_zip = db_session.query(ZipData).filter_by(zip_code="00901").one()
    assert pr_zip.insurance_annual is None


def test_insurance_lookup_is_idempotent(db_session):
    """Running insurance twice doesn't create duplicates or change values."""
    db_session.add(ZipData(zip_code="44105", state="OH"))
    db_session.commit()

    load_insurance(db_session)
    value_first = db_session.query(ZipData).filter_by(zip_code="44105").one().insurance_annual

    load_insurance(db_session)
    value_second = db_session.query(ZipData).filter_by(zip_code="44105").one().insurance_annual

    assert value_first == value_second
