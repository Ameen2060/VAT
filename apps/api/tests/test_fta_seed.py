"""FTA Update-Log seed integrity.

These guard the class of bug that slipped past SQLite (which does NOT enforce VARCHAR
length) but failed on production PostgreSQL: a seed value longer than its model column.
They also verify the seed is idempotent and that the alert/effective-date logic behaves.
"""

from __future__ import annotations

import datetime as _dt

import pytest
from sqlalchemy import String, inspect

from app.core.database import Base, SessionLocal, engine
from app.fta import service
from app.fta.seed import SEED_RULE_UPDATES, SEED_UPDATES, seed_fta_updates
from app.models import FtaUpdate, VatRuleVersion


@pytest.fixture()
def db_session():
    """A session over the throwaway SQLite (conftest), with the FTA tables emptied so
    each test sees a clean Update Log."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    db.query(VatRuleVersion).delete()
    db.query(FtaUpdate).delete()
    db.commit()
    try:
        yield db
    finally:
        db.rollback()
        db.close()


def _varchar_limits(model) -> dict[str, int]:
    limits: dict[str, int] = {}
    for col in inspect(model).columns:
        t = col.type
        if isinstance(t, String) and t.length:
            limits[col.key] = t.length
    return limits


def test_seed_update_values_fit_model_columns() -> None:
    """Every string in SEED_UPDATES must fit its model's VARCHAR length (PostgreSQL
    rejects overlong values with StringDataRightTruncation)."""
    limits = _varchar_limits(FtaUpdate)
    for u in SEED_UPDATES:
        for field, value in u.items():
            if isinstance(value, str) and field in limits:
                assert len(value) <= limits[field], (
                    f"SEED_UPDATES[{u['title'][:30]!r}].{field} is {len(value)} chars, "
                    f"exceeds FtaUpdate.{field} VARCHAR({limits[field]})"
                )


def test_seed_rule_update_values_fit_model_columns() -> None:
    limits = _varchar_limits(VatRuleVersion)
    for r in SEED_RULE_UPDATES:
        for field, value in r.items():
            if field.startswith("_") or field == "supersede":
                continue
            if isinstance(value, str) and field in limits:
                assert len(value) <= limits[field], (
                    f"SEED_RULE_UPDATES[{r['rule_key']!r}].{field} is {len(value)} chars, "
                    f"exceeds VatRuleVersion.{field} VARCHAR({limits[field]})"
                )


def test_seed_fta_updates_populates_and_is_idempotent(db_session) -> None:
    first = seed_fta_updates(db_session)
    assert first["updates_added"] == len(SEED_UPDATES)
    assert first["rule_updates_added"] == len(SEED_RULE_UPDATES)

    # Second run adds nothing (keyed by title / rule_key).
    second = seed_fta_updates(db_session)
    assert second == {"updates_added": 0, "rule_updates_added": 0}

    assert db_session.query(FtaUpdate).count() == len(SEED_UPDATES)


def test_alerts_flag_effective_and_validation(db_session) -> None:
    seed_fta_updates(db_session)
    out = service.alerts(db_session)
    assert out["count"] >= 1
    kinds = {a["kind"] for a in out["alerts"]}
    # Rules recorded from official sources but held out of engine logic must be flagged.
    assert "rule_requires_validation" in kinds


def test_due_diligence_rule_respects_effective_date(db_session) -> None:
    """Historical protection: Decision 13/2026's rule is not in force before 1 Oct 2026."""
    seed_fta_updates(db_session)
    before = service.rule_as_of(db_session, "input_recovery_due_diligence", "2026-09-30")
    on = service.rule_as_of(db_session, "input_recovery_due_diligence", "2026-10-01")
    assert before is None
    assert on is not None and on.effective_from == "2026-10-01"


def test_no_publication_before_effective_is_negative_gap() -> None:
    """Sanity: where both dates are real ISO dates, publication precedes effective."""
    for u in SEED_UPDATES:
        pub, eff = u.get("publication_date"), u.get("effective_date")
        if pub and eff and len(pub) == 10 and len(eff) == 10:
            assert _dt.date.fromisoformat(pub) <= _dt.date.fromisoformat(eff), u["title"]
