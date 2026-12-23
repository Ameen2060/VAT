"""VAT201: multi-file / folder / ZIP uploads and FTA Audit File (FAF) workbooks."""

from __future__ import annotations

import io
import zipfile
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.main import app
from app.vat201 import bundle as bundle_mod
from app.vat201.bundle import parse_bundle
from app.vat201.importer import parse_transactions

HEADER = "Date,Type,Party,Invoice No,Emirate,Tax Code,Taxable Amount,VAT Amount\n"
SALES = (HEADER + "2026-11-05,Sales Invoice,Cust A,INV-1,Dubai,SR,1000,50\n").encode()
PURCHASES = (HEADER + "2026-11-06,Purchase Bill,Supp B,BILL-1,,SR,400,20\n").encode()
LEDGER = b"Ledger,,Some Company\nAccount,,2511\n"
FORM = {"period_start": "2026-09-01", "period_end": "2026-11-30"}

_DOC = "Tax Invoice/Tax credit note"
_LEAD = ["Transaction Type", "Taxpayer TRN", "Company Name / Member Company Name (If applicable)", f"{_DOC} No"]
_TRN = "100123456700003"


def _zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _faf() -> bytes:
    wb = Workbook()
    wb.active.title = "VAT Return"
    wb.active.append(["Box", "Amount (AED)", "VAT Amount (AED)"])
    wb.active.append(["1b", 999999, 999999])  # summary must never be counted
    b1 = wb.create_sheet("Box 1")
    b1.append([*_LEAD, f"{_DOC} Date", f"{_DOC} Amount AED (before VAT)", "VAT Amount AED", "Customer Name", "Customer TRN"])
    b1.append(["01 Invoice", _TRN, "Us", "S1", "03-Nov-2026", 5000, 250, "Cust", None])
    b1.append(["02 Credit Note", _TRN, "Us", "S2", "05-Nov-2026", 1000, -50, "Cust", None])
    b1.append(["01 Invoice", _TRN, "Us", "S3", "06-Nov-2026", 2000, -100, "Cust", None])  # wrong VAT sign
    b4 = wb.create_sheet("Box 4")  # has no VAT column
    b4.append([*_LEAD, f"{_DOC} Date", f"{_DOC} Amount AED (before VAT)", "Customer Name"])
    b4.append(["Invoice", _TRN, "Us", "Z1", date(2026, 11, 1), 180000, "Buyer"])
    b4.append(["Credit Memo", _TRN, "Us", "Z2", date(2026, 11, 2), -30000, "Buyer"])
    b4.cell(row=5000, column=1).number_format = "0.00"  # formatted-but-empty tail
    b9 = wb.create_sheet("Box 9")
    b9.append([*_LEAD, f"{_DOC} Date", f"{_DOC} Received Date", f"{_DOC} Amount AED (before VAT)", "Supplier Name",
               "Supplier TRN", "VAT Amount AED", "VAT Amount Recovered AED"])
    b9.append(["01 Invoice", _TRN, "Us", "P1", "12-Nov-2026", "20-Dec-2026", 300, "Supp", "100429181900003", 15, 10])
    for name, amount in (("Box 3", 800), ("Box 10", 800)):
        ws = wb.create_sheet(name)
        ws.append([*_LEAD, f"{_DOC} Date", f"{_DOC} Amount AED (before VAT)", "Supplier Name", "VAT Amount AED"])
        ws.append(["01 Invoice", _TRN, "Us", "R1", "12-Nov-2026", amount, "Overseas", 40])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _post(files, **extra):
    with TestClient(app) as client:
        return client.post("/api/vat201/generate", files=files, data={**FORM, **extra})


def _box(ret, code):
    b = next(b for b in ret["boxes"] if b["box"] == code)
    return b["amount"], b["vat"]


def test_faf_rows_land_in_the_box_of_their_sheet():
    resp = _post([("files", ("faf.xlsx", _faf(), None))])
    assert resp.status_code == 200, resp.text
    ret = resp.json()["return"]
    assert _box(ret, "1b") == ("6000.00", "300.00")       # 5000 − 1000 + 2000
    assert _box(ret, "4") == ("150000.00", "0.00")        # amount is not mistaken for VAT
    assert _box(ret, "9") == ("300.00", "10.00")          # recovered VAT only
    assert _box(ret, "3") == ("800.00", "40.00")          # not doubled by the Box 10 sheet
    assert _box(ret, "10") == ("800.00", "40.00")
    assert ret["transaction_count"] == 8
    conflicts = [v for v in ret["validations"] if v["code"] == "SIGN_CONFLICT"]
    assert [(v["invoice_number"], v["row_index"]) for v in conflicts] == [("S3", 4)]


def test_faf_counterparty_trn_is_not_the_filers():
    txns, _ = parse_transactions("faf.xlsx", _faf())
    by_no = {t.invoice_number: t for t in txns}
    assert by_no["P1"].trn == "100429181900003" and by_no["P1"].date == "2026-11-12"
    assert by_no["S1"].trn is None


def test_missing_vat_column_does_not_turn_the_amount_into_vat():
    txns, m = parse_transactions("a.csv", b"Date,Type,Party,Taxable Amount\n2026-11-01,Sales Invoice,A,1000\n")
    assert "vat_amount" not in m
    assert (txns[0].taxable_amount, txns[0].vat_amount) == (1000, 0)


def test_multiple_files_and_zip_are_combined():
    archive = _zip({"in/purchases.csv": PURCHASES, "in/scan.pdf": b"%PDF-1.4 x", "__MACOSX/in/._p.csv": b"junk"})
    resp = _post([
        ("files", ("Nov/sales.csv", SALES, "text/csv")),
        ("files", ("Nov/docs.zip", archive, "application/zip")),
        ("files", ("Nov/ledger.csv", LEDGER, "text/csv")),
        ("files", ("Nov/copy of sales.csv", SALES, "text/csv")),
    ])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    ret = body["return"]
    assert _box(ret, "1b") == ("1000.00", "50.00")  # the identical copy is not counted again
    assert _box(ret, "9") == ("400.00", "20.00")
    assert {s["filename"]: s["status"] for s in ret["sources"]} == {
        "Nov/sales.csv": "used",
        "Nov/docs.zip/in/purchases.csv": "used",
        "Nov/docs.zip/in/scan.pdf": "supporting",
        "Nov/ledger.csv": "not_transactions",
        "Nov/copy of sales.csv": "duplicate",
    }


def test_unreadable_file_is_reported_as_an_error_not_hidden():
    resp = _post([("files", ("sales.csv", SALES, None)), ("files", ("bad.xlsx", b"PK\x03\x04broken", None))])
    assert resp.status_code == 200, resp.text
    errors = [v for v in resp.json()["return"]["validations"] if v["code"] == "FILE_NOT_READ"]
    assert len(errors) == 1 and errors[0]["severity"] == "error" and "bad.xlsx" in errors[0]["message"]


def test_same_invoice_in_two_files_is_flagged():
    other = SALES + b"2026-11-07,Sales Invoice,Cust C,INV-9,Dubai,SR,10,0.5\n"
    resp = _post([("files", ("a.csv", SALES, None)), ("files", ("b.csv", other, None))])
    codes = [(v["code"], v["invoice_number"]) for v in resp.json()["return"]["validations"]]
    assert ("DUPLICATE_ACROSS_FILES", "INV-1") in codes
    assert ("DUPLICATE_ACROSS_FILES", "INV-9") not in codes


def test_original_single_file_field_still_works():
    resp = _post({"file": ("sales.csv", SALES, "text/csv")})
    assert resp.status_code == 200 and _box(resp.json()["return"], "1b") == ("1000.00", "50.00")


@pytest.mark.parametrize("files", [
    [],
    [("files", ("scan.pdf", b"%PDF-1.4 x", "application/pdf"))],
    [("files", ("broken.zip", b"not a zip", "application/zip"))],
    [("files", ("empty.zip", _zip({}), "application/zip"))],
])
def test_nothing_usable_is_a_clear_400(files):
    resp = _post(files)
    assert resp.status_code == 400
    assert "file" in resp.json()["detail"].lower()


def test_unreadable_workbook_states_the_reason():
    resp = _post([("files", ("bad.xlsx", b"PK\x03\x04broken", None))])
    assert resp.status_code == 400 and "BadZipFile" in resp.json()["detail"]


def test_upload_size_after_unzipping_is_limited(monkeypatch):
    monkeypatch.setattr(bundle_mod, "MAX_TOTAL_BYTES", 100)
    with pytest.raises(ValueError, match="Too much data"):
        parse_bundle([("a.zip", _zip({"a.csv": SALES}))])
