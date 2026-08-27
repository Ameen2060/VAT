"""FTA update workflow, dashboard and effective-dated rule resolution."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import FtaSource, FtaUpdate, VatRuleVersion

# NEW -> UNDER_REVIEW -> APPROVED -> IMPLEMENTED (+ REJECTED). Nothing hits the live
# engine before APPROVED (requirement #5).
STATUS_FLOW: dict[str, set[str]] = {
    "new": {"under_review", "rejected"},
    "under_review": {"approved", "rejected", "new"},
    "approved": {"implemented", "under_review"},
    "implemented": set(),
    "rejected": {"new"},
}


class TransitionError(ValueError):
    pass


def transition(db: Session, update: FtaUpdate, new_status: str, actor: str | None) -> FtaUpdate:
    """Move an update through the review workflow, enforcing allowed transitions."""
    current = update.status
    if new_status == current:
        return update
    allowed = STATUS_FLOW.get(current, set())
    if new_status not in allowed:
        raise TransitionError(
            f"Cannot move from '{current}' to '{new_status}'. Allowed: {sorted(allowed) or 'none'}."
        )
    update.status = new_status
    if new_status == "approved":
        update.approved_by = actor
    if new_status == "implemented":
        update.implemented_at = datetime.now(timezone.utc)
        # Requirement #8: validate the live engine after implementing.
        from .validation import run_compliance_validation

        update.validation_json = run_compliance_validation()
    db.commit()
    db.refresh(update)
    return update


def dashboard(db: Session) -> dict:
    """Counts + highlights for the dashboard FTA VAT Updates section (requirement #6)."""
    rows = db.execute(select(FtaUpdate.status, func.count()).group_by(FtaUpdate.status)).all()
    by_status = {s: n for s, n in rows}
    today = date.today().isoformat()

    upcoming = list(
        db.execute(
            select(FtaUpdate)
            .where(
                FtaUpdate.effective_date.is_not(None),
                FtaUpdate.effective_date >= today,
                FtaUpdate.status != "implemented",
            )
            .order_by(FtaUpdate.effective_date)
            .limit(10)
        ).scalars()
    )
    critical = list(
        db.execute(
            select(FtaUpdate)
            .where(FtaUpdate.critical.is_(True), FtaUpdate.status != "implemented")
            .order_by(FtaUpdate.created_at.desc())
            .limit(10)
        ).scalars()
    )
    modules = [
        m for (m,) in db.execute(
            select(FtaUpdate.affected_module).where(FtaUpdate.affected_module.is_not(None)).distinct()
        ).all()
    ]
    src = db.execute(select(FtaSource.last_status, func.count()).group_by(FtaSource.last_status)).all()

    return {
        "new": by_status.get("new", 0),
        "under_review": by_status.get("under_review", 0),
        "approved": by_status.get("approved", 0),
        "implemented": by_status.get("implemented", 0),
        "rejected": by_status.get("rejected", 0),
        "critical": db.scalar(
            select(func.count()).select_from(FtaUpdate).where(
                FtaUpdate.critical.is_(True), FtaUpdate.status != "implemented"
            )
        ) or 0,
        "total": db.scalar(select(func.count()).select_from(FtaUpdate)) or 0,
        "affected_modules": [m for m in modules if m],
        "upcoming_effective": [
            {"id": u.id, "title": u.title, "effective_date": u.effective_date,
             "status": u.status, "affected_module": u.affected_module, "critical": u.critical}
            for u in upcoming
        ],
        "critical_pending": [
            {"id": u.id, "title": u.title, "status": u.status, "effective_date": u.effective_date,
             "affected_module": u.affected_module}
            for u in critical
        ],
        "sources": {s: n for s, n in src},
    }


def alerts(db: Session) -> dict:
    """Automatic flags whenever a rule the system uses has been amended/superseded, a
    new rule awaits SME validation, or a legally-effective update is in force but not yet
    reflected in the engine. Powers the dashboard/Update-Log alert banner."""
    today = date.today().isoformat()
    out: list[dict] = []

    for v in db.scalars(select(VatRuleVersion).where(VatRuleVersion.status == "superseded")).all():
        out.append({
            "level": "info", "kind": "rule_superseded", "ref": v.rule_key,
            "title": f"Rule amended: {v.title}",
            "message": f"Superseded (in force until {v.effective_to or 'n/a'}); a newer version applies to "
                       f"current-dated transactions. Historical version retained for past periods.",
            "source_ref": v.source_ref,
        })

    for v in db.scalars(
        select(VatRuleVersion).where(VatRuleVersion.requires_validation.is_(True))
    ).all():
        in_force = (v.effective_from or "9999") <= today
        out.append({
            "level": "warning" if in_force else "info",
            "kind": "rule_requires_validation", "ref": v.rule_key,
            "title": f"SME validation required: {v.title}",
            "message": f"Effective {v.effective_from}. Recorded from an official source but held OUT of the "
                       f"automatic engine logic until a registered tax agent validates it.",
            "source_ref": v.source_ref,
        })

    for u in db.scalars(
        select(FtaUpdate).where(
            FtaUpdate.classification == "legally_effective",
            FtaUpdate.effective_date.is_not(None),
            FtaUpdate.effective_date <= today,
            FtaUpdate.status != "implemented",
        ).order_by(FtaUpdate.effective_date)
    ).all():
        out.append({
            "level": "critical", "kind": "update_in_force_not_implemented", "ref": u.id,
            "title": f"In force but not implemented: {u.title}",
            "message": f"Legally effective {u.effective_date}. Affected: {u.affected_module or 'review'}. "
                       f"Review and implement (or record the SOP) so the system reflects current law.",
            "source_ref": u.source_ref,
        })

    for u in db.scalars(
        select(FtaUpdate).where(
            FtaUpdate.critical.is_(True),
            FtaUpdate.effective_date.is_not(None),
            FtaUpdate.effective_date > today,
            FtaUpdate.status != "implemented",
        ).order_by(FtaUpdate.effective_date)
    ).all():
        out.append({
            "level": "warning", "kind": "update_upcoming_critical", "ref": u.id,
            "title": f"Upcoming: {u.title}",
            "message": f"Becomes effective {u.effective_date}. Prepare {u.affected_module or 'affected modules'}.",
            "source_ref": u.source_ref,
        })

    order = {"critical": 0, "warning": 1, "info": 2}
    out.sort(key=lambda a: order.get(a["level"], 3))
    return {"count": len(out), "critical": sum(1 for a in out if a["level"] == "critical"), "alerts": out}


def rule_as_of(db: Session, rule_key: str, on: str | None = None) -> VatRuleVersion | None:
    """The rule version in force on a given date — historical protection (requirement #7)."""
    on = on or date.today().isoformat()
    candidates = db.execute(
        select(VatRuleVersion)
        .where(VatRuleVersion.rule_key == rule_key, VatRuleVersion.effective_from <= on)
        .order_by(VatRuleVersion.effective_from.desc())
    ).scalars()
    for v in candidates:
        if v.effective_to is None or v.effective_to >= on:
            return v
    return None
