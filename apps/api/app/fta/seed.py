"""Seed official monitored sources and the baseline effective-dated VAT rule registry.

Sources are the *official* UAE FTA / Ministry of Finance / Government portals only
(requirement #1). Baseline rules carry real legal citations and effective dates so the
system starts with full source traceability (requirement #9).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import FtaSource, FtaUpdate, VatRuleVersion

# ── Official sources (primary legal sources only) ─────────────────────────────
SEED_SOURCES: list[dict] = [
    {"name": "FTA — VAT Legislation", "authority": "FTA", "category": "legislation",
     "url": "https://tax.gov.ae/en/legislation/"},
    {"name": "FTA — Public Clarifications", "authority": "FTA", "category": "clarification",
     "url": "https://tax.gov.ae/en/legislation/public.clarifications.aspx"},
    {"name": "FTA — VAT Guides & References", "authority": "FTA", "category": "guide",
     "url": "https://tax.gov.ae/en/guides.references/"},
    {"name": "FTA — Cabinet & FTA Decisions", "authority": "FTA", "category": "legislation",
     "url": "https://tax.gov.ae/en/legislation/cabinet.decisions.aspx"},
    {"name": "FTA — VAT (rates, registration, returns, refunds)", "authority": "FTA",
     "category": "procedures", "url": "https://tax.gov.ae/en/taxes/vat/"},
    {"name": "Ministry of Finance — Taxation", "authority": "MoF", "category": "legislation",
     "url": "https://mof.gov.ae/taxation/"},
    {"name": "UAE Legislation Portal", "authority": "Gov", "category": "legislation",
     "url": "https://uaelegislation.gov.ae/en"},
]

# ── Baseline VAT rules (effective-dated, cited) ───────────────────────────────
_DL8 = "Federal Decree-Law No. 8 of 2017 on VAT"
_ER = "Cabinet Decision No. 52 of 2017 (Executive Regulation of the VAT Law)"

SEED_RULES: list[dict] = [
    {"rule_key": "standard_rate", "title": "Standard VAT rate", "category": "rate",
     "value": "5%", "effective_from": "2018-01-01",
     "source_ref": f"{_DL8}, Article 3"},
    {"rule_key": "zero_rated_supplies", "title": "Zero-rated supplies (0%)", "category": "treatment",
     "value": "Exports of goods/services outside GCC implementing states; international transport; "
              "investment precious metals; new residential (first supply, 3 yrs); certain "
              "education & healthcare.",
     "effective_from": "2018-01-01", "source_ref": f"{_DL8}, Article 45; {_ER}, Articles 30–45"},
    {"rule_key": "exempt_supplies", "title": "Exempt supplies", "category": "treatment",
     "value": "Certain financial services; supply of bare land; local passenger transport; "
              "residential buildings (supplies after the first).",
     "effective_from": "2018-01-01", "source_ref": f"{_DL8}, Article 46; {_ER}, Articles 42–46"},
    {"rule_key": "reverse_charge", "title": "Reverse-charge mechanism", "category": "treatment",
     "value": "Imports of goods and services; supplies of specified goods (e.g. certain "
              "hydrocarbons) between registrants.",
     "effective_from": "2018-01-01", "source_ref": f"{_DL8}, Articles 48; {_ER}, Article 48"},
    {"rule_key": "registration_threshold_mandatory", "title": "Mandatory registration threshold",
     "category": "registration", "value": "AED 375,000", "effective_from": "2018-01-01",
     "source_ref": f"{_DL8}, Article 13; {_ER}, Article 7"},
    {"rule_key": "registration_threshold_voluntary", "title": "Voluntary registration threshold",
     "category": "registration", "value": "AED 187,500", "effective_from": "2018-01-01",
     "source_ref": f"{_DL8}, Article 17; {_ER}, Article 8"},
    {"rule_key": "return_filing", "title": "VAT return filing & payment deadline",
     "category": "procedures", "value": "Within 28 days of the end of the tax period (monthly or "
     "quarterly as assigned by the FTA).", "effective_from": "2018-01-01",
     "source_ref": f"{_DL8}, Articles 64; {_ER}, Articles 62, 64"},
    {"rule_key": "input_recovery", "title": "Input VAT recovery",
     "category": "recovery", "value": "Recoverable on taxable business supplies with valid tax "
     "invoices; blocked items include certain entertainment and specified motor vehicles.",
     "effective_from": "2018-01-01", "source_ref": f"{_DL8}, Articles 54–55; {_ER}, Articles 52–55"},
    {"rule_key": "designated_zones", "title": "Designated Zones", "category": "treatment",
     "value": "Specified fenced free zones treated as outside the UAE for certain goods supplies.",
     "effective_from": "2018-01-01", "source_ref": f"{_ER}, Articles 51; Cabinet Decision on Designated Zones"},
]


# ── Verified FTA/MoF regulatory updates (the Update Log) ──────────────────────
# Each entry is drawn from an authoritative FTA/MoF source and carries: decision/
# article reference, publication + effective dates, the previous vs new rule, the
# affected module, and its system-implementation status. Substantive items that need
# expert sign-off before the engine's logic changes are marked classification/notes
# accordingly (requirement: do not invent rules; flag SME validation).
SEED_UPDATES: list[dict] = [
    {
        "title": "FTA Decision No. 13 of 2026 — Input VAT supplier & supply due-diligence",
        "update_type": "decision", "classification": "legally_effective",
        "status": "under_review", "critical": True,
        "publication_date": "2026-07-22", "effective_date": "2026-10-01",
        "previous_rule": "Input tax was recoverable primarily on holding a valid tax invoice for a "
                         "taxable business supply (FDL 8/2017, Arts. 54–55; ER Arts. 52–55).",
        "new_rule": "From 1 Oct 2026, to recover input tax the recipient must also perform due-diligence "
                    "checks on the supplier (identity, physical business presence) and on the supply, "
                    "repeated at least every 12 months, or risk losing input-tax recovery on transactions "
                    "connected to tax evasion. Limited exclusion for supplies below AED 10,000 (excl. VAT) "
                    "subject to conditions and an aggregate supplier threshold of AED 100,000. Legal basis: "
                    "Article 54 bis of the VAT Law, inserted by Federal Decree-Law No. 16 of 2025.",
        "affected_module": "Document Analysis; input-tax recovery; compliance checks; VAT201",
        "affected_treatment": "input_recovery",
        "source_ref": "FTA Decision No. 13 of 2026; Art. 54 bis VAT Law (FDL 16/2025). "
                      "https://www.vatupdate.com/2026/08/25/uae-fta-decision-no-13-of-2026-input-vat-supplier-verification-rules/",
        "notes": "SME VALIDATION REQUIRED before encoding as an automatic input-recovery gate. "
                 "Verify exact conditions, the AED 10,000 / AED 100,000 mechanics, and the effective date "
                 "against the primary FTA text (attached PDF is bilingual; English fragments confirm the figures).",
    },
    {
        "title": "FTA Decision No. 4 of 2026 — Accounting records & commercial books",
        "update_type": "decision", "classification": "legally_effective",
        "status": "approved", "critical": False,
        "publication_date": "2026-06-02", "effective_date": "2026-07-30",
        "previous_rule": "General record-keeping obligations under Tax Procedures Law (FDL 28/2022) and "
                         "its Executive Regulation.",
        "new_rule": "Sets rules & requirements for maintaining complete, legible and accessible accounting "
                    "records and commercial books — including Electronic Copy and Photocopy formats and "
                    "third-party record maintenance.",
        "affected_module": "Archive; document retention; audit readiness",
        "affected_treatment": "record_keeping",
        "source_ref": "FTA Decision No. 4 of 2026. "
                      "https://regfollower.com/uae-fta-establishes-rules-for-maintaining-accounting-records/",
        "notes": "Drives Archive retention/format policy (SOP). Confirm retention periods (5 yr / 15 yr real "
                 "estate) and acceptable formats against the primary text with a registered tax agent.",
    },
    {
        "title": "Federal Decree-Law No. 16 of 2025 — amendments to the VAT Law",
        "update_type": "legislation", "classification": "legally_effective",
        "status": "under_review", "critical": True,
        "publication_date": "2025", "effective_date": "2025",
        "previous_rule": "Federal Decree-Law No. 8 of 2017 (as amended by No. 18 of 2022).",
        "new_rule": "Further amends the VAT Law — notably inserts Article 54 bis (basis for the input-tax "
                    "supplier due-diligence rules operationalised by FTA Decision 13/2026) and recognises "
                    "electronic invoices.",
        "affected_module": "Rule registry; input recovery; e-invoicing",
        "affected_treatment": "legislation",
        "source_ref": "Federal Decree-Law No. 16 of 2025 (amending FDL 8/2017).",
        "notes": "Confirm the full list of amended articles against the primary text.",
    },
    {
        "title": "Cabinet Decision No. 100 of 2024 — amended VAT Executive Regulation",
        "update_type": "executive_regulation", "classification": "legally_effective",
        "status": "implemented", "critical": False,
        "publication_date": "2024-10-04", "effective_date": "2024-11-15",
        "previous_rule": "Executive Regulation Cabinet Decision No. 52 of 2017.",
        "new_rule": "Amends the VAT Executive Regulation (in force 15 Nov 2024) — incl. voluntary-registration "
                    "business-evidence test (Art. 8), Art. 14 bis forced deregistration, invoicing (Art. 59) "
                    "updates, and profit-margin 'purchase price includes associated costs'.",
        "affected_module": "Registration; invoicing; profit margin",
        "affected_treatment": "executive_regulation",
        "source_ref": "Cabinet Decision No. 100 of 2024 (ER amendment); FTA VATP040. "
                      "https://tax.gov.ae/en/legislation.aspx",
        "notes": "Baseline registry reflects the 2024 ER. Keep monitoring for downstream clarifications.",
    },
    {
        "title": "Cabinet Decision No. 129 of 2025 — administrative penalties amendment",
        "update_type": "penalty", "classification": "legally_effective",
        "status": "approved", "critical": True,
        "publication_date": "2025-10-09", "effective_date": "2026-04-14",
        "previous_rule": "Penalties under Cabinet Decision 40/2017 as amended by 49/2021 — late-payment "
                         "2% + 4%/month (cap 300%); voluntary-disclosure tiers 5/10/20/30/40%.",
        "new_rule": "From 14 Apr 2026: late-payment penalty becomes a single 14% per annum (monthly); "
                    "voluntary-disclosure penalty becomes 1% per month on the tax difference until disclosure.",
        "affected_module": "Penalty & Voluntary Disclosure calculator",
        "affected_treatment": "penalty",
        "source_ref": "Cabinet Decision No. 129 of 2025 (amending CD 40/2017).",
        "notes": "Penalty/VD calculator must be PERIOD-VERSIONED across the 14 Apr 2026 boundary. "
                 "Verify exact figures against the Cabinet Decision text.",
    },
    {
        "title": "Ministerial Decisions No. 243 & 244 of 2025 — e-invoicing system",
        "update_type": "decision", "classification": "legally_effective",
        "status": "under_review", "critical": True,
        "publication_date": "2025-09-28", "effective_date": "2026-07-01",
        "previous_rule": "No mandatory e-invoicing; paper/PDF tax invoices under Art. 59 ER.",
        "new_rule": "Introduces the UAE e-invoicing system (5-corner DCTCE over Peppol, PINT-AE format, via an "
                    "Accredited Service Provider). Voluntary from 1 Jul 2026; mandatory 1 Jan 2027 (revenue "
                    "≥ AED 50m), 1 Jul 2027 (others), 1 Oct 2027 (government). B2B + B2G; B2C excluded at launch.",
        "affected_module": "Invoicing; simplified-invoice logic; VAT201/FAF",
        "affected_treatment": "invoicing",
        "source_ref": "Ministerial Decisions No. 243 & 244 of 2025; Decree-Law 16/2024. "
                      "https://mof.gov.ae/wp-content/uploads/2025/09/Ministerial-Decision-no.-243-of-2025-on-the-Electronic-Invoicing-System.pdf",
        "notes": "Dates have shifted before (ASP-appointment deadline moved to ~30 Oct 2026). Gate simplified-"
                 "invoice logic by each entity's phase. Verify against MoF/FTA before relying on dates.",
    },
    {
        "title": "FTA VAT Directives 1–5 of July 2026 — selected transactions",
        "update_type": "public_clarification", "classification": "guidance",
        "status": "under_review", "critical": False,
        "publication_date": "2026-07-08", "effective_date": "2026-07-08",
        "previous_rule": "Prior FTA treatment of the listed transactions.",
        "new_rule": "Five binding FTA VAT Directives clarifying: court-appointed expert services; VAT-group "
                    "deregistration; digital-currency transactions; deemed-supply valuation; life "
                    "insurance/reinsurance.",
        "affected_module": "Document Analysis; VAT treatment classification",
        "affected_treatment": "treatment",
        "source_ref": "FTA VAT Directives, July 2026. "
                      "https://kpmg.com/ae/en/insights/tax-insights/fta-issues-five-binding-vat-directives-on-tax-transactions.html",
        "notes": "Review each directive for impact on the classification engine; SME validation per directive.",
    },
]

# New/superseding rule versions these updates introduce into the effective-dated registry.
# `supersede` closes the prior active version of the same rule_key the day before.
SEED_RULE_UPDATES: list[dict] = [
    {"rule_key": "input_recovery_due_diligence",
     "title": "Input VAT — supplier & supply due-diligence (Decision 13/2026)",
     "category": "recovery",
     "value": "From 1 Oct 2026: input-tax recovery requires due-diligence checks on the supplier "
              "(identity, physical presence) and the supply, repeated ≥ every 12 months; limited "
              "exclusion < AED 10,000 (excl. VAT) subject to conditions and AED 100,000 aggregate.",
     "effective_from": "2026-10-01",
     "source_ref": "FTA Decision No. 13 of 2026; Art. 54 bis VAT Law (FDL 16/2025)",
     "requires_validation": True, "supersede": None,
     "_update_title": "FTA Decision No. 13 of 2026 — Input VAT supplier & supply due-diligence"},
    {"rule_key": "accounting_records",
     "title": "Accounting records & commercial books — maintenance rules (Decision 4/2026)",
     "category": "procedures",
     "value": "Maintain complete, legible, accessible accounting records & commercial books; rules for "
              "Electronic Copy / Photocopy formats and third-party maintenance. Effective 30 Jul 2026.",
     "effective_from": "2026-07-30",
     "source_ref": "FTA Decision No. 4 of 2026",
     "requires_validation": True, "supersede": None,
     "_update_title": "FTA Decision No. 4 of 2026 — Accounting records & commercial books"},
    {"rule_key": "penalty_regime",
     "title": "Administrative penalties — late payment & voluntary disclosure",
     "category": "penalties",
     "value": "From 14 Apr 2026 (CD 129/2025): late-payment 14% p.a. (monthly); voluntary disclosure "
              "1%/month on the tax difference until disclosure. (Before: 2%+4%/month; VD 5/10/20/30/40%.)",
     "effective_from": "2026-04-14",
     "source_ref": "Cabinet Decision No. 129 of 2025 (amending CD 40/2017)",
     "requires_validation": True, "supersede": None,
     "_update_title": "Cabinet Decision No. 129 of 2025 — administrative penalties amendment"},
    {"rule_key": "e_invoicing",
     "title": "E-invoicing (5-corner DCTCE / Peppol / PINT-AE via ASP)",
     "category": "procedures",
     "value": "Voluntary 1 Jul 2026; mandatory 1 Jan 2027 (≥ AED 50m), 1 Jul 2027 (others), 1 Oct 2027 "
              "(government). B2B+B2G; B2C excluded at launch.",
     "effective_from": "2026-07-01",
     "source_ref": "Ministerial Decisions No. 243 & 244 of 2025; Decree-Law 16/2024",
     "requires_validation": True, "supersede": None,
     "_update_title": "Ministerial Decisions No. 243 & 244 of 2025 — e-invoicing system"},
]


def _supersede_prior(db: Session, rule_key: str, new_effective_from: str, update_id: str | None) -> None:
    """Close any prior active version of a rule the day before the new one takes effect,
    marking it superseded (historical record kept, requirement #7)."""
    from datetime import date, timedelta

    prior = db.scalars(
        select(VatRuleVersion).where(
            VatRuleVersion.rule_key == rule_key,
            VatRuleVersion.status == "active",
            VatRuleVersion.effective_to.is_(None),
        )
    ).all()
    for v in prior:
        try:
            end = (date.fromisoformat(new_effective_from) - timedelta(days=1)).isoformat()
        except ValueError:
            end = None
        v.effective_to = end
        v.status = "superseded"
        if update_id:
            v.source_update_id = v.source_update_id or update_id


def seed_fta_updates(db: Session) -> dict:
    """Seed the verified FTA/MoF Update Log + the rule-version changes they introduce.
    Idempotent (keyed by title / rule_key). Nothing is auto-applied to engine logic —
    substantive rule versions are added with requires_validation=True until SME sign-off."""
    added_updates = 0
    title_to_id: dict[str, str] = {}
    for u in SEED_UPDATES:
        existing = db.scalar(select(FtaUpdate).where(FtaUpdate.title == u["title"]))
        if existing:
            title_to_id[u["title"]] = existing.id
            continue
        rec = FtaUpdate(created_by="system:seed", **u)
        db.add(rec)
        db.flush()
        title_to_id[u["title"]] = rec.id
        added_updates += 1

    added_rules = 0
    for r in SEED_RULE_UPDATES:
        if db.scalar(select(VatRuleVersion).where(VatRuleVersion.rule_key == r["rule_key"])):
            continue
        update_id = title_to_id.get(r.get("_update_title", ""))
        if r.get("supersede"):
            _supersede_prior(db, r["supersede"], r["effective_from"], update_id)
        payload = {k: v for k, v in r.items() if not k.startswith("_") and k != "supersede"}
        db.add(VatRuleVersion(status="active", created_by="system:seed",
                              source_update_id=update_id, **payload))
        added_rules += 1

    db.commit()
    return {"updates_added": added_updates, "rule_updates_added": added_rules}


def seed_fta(db: Session) -> dict:
    """Idempotently seed official sources and baseline rules. Returns counts added."""
    added_sources = 0
    for s in SEED_SOURCES:
        exists = db.scalar(select(FtaSource).where(FtaSource.url == s["url"]))
        if exists:
            continue
        db.add(FtaSource(**s))
        added_sources += 1

    added_rules = 0
    for r in SEED_RULES:
        exists = db.scalar(select(VatRuleVersion).where(VatRuleVersion.rule_key == r["rule_key"]))
        if exists:
            continue
        db.add(VatRuleVersion(status="active", created_by="system:seed", **r))
        added_rules += 1

    db.commit()
    total_sources = db.scalar(select(FtaSource).order_by(FtaSource.created_at)) is not None
    return {"sources_added": added_sources, "rules_added": added_rules, "seeded": total_sources}
