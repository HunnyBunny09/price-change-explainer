from decimal import Decimal as D

from pce.quality import classify_reason
from pce.suppliers import SupplierMatcher

VENDORS = {"100018": {"name": "HO CHI MINH HARDWARE JSC"},
           "100016": {"name": "TEXAS POLYMER RESINS INC"},
           "100002": {"name": "PERKASA INDUSTRIES SDN BHD"}}


def test_supplier_abbreviations_match():
    m = SupplierMatcher(VENDORS)
    assert m.match("Ho Chi").vendor_id == "100018"
    assert m.match("Texas Polymer").vendor_id == "100016"
    assert m.match("Perkasa Industries").vendor_id == "100002"


def test_unknown_supplier_is_not_guessed():
    assert SupplierMatcher(VENDORS).match("Kedah Metalcraft").vendor_id is None


def test_blank_reason():
    assert classify_reason("-", D(1), D(2)) == ["NO_REASON_RECORDED"]
    assert classify_reason("", D(1), D(2)) == ["NO_REASON_RECORDED"]


def test_contradiction_detected():
    assert "REASON_CONTRADICTS_CHANGE" in classify_reason("supplier said cost up", D("2.72"), D("2.61"))
    assert "REASON_CONTRADICTS_CHANGE" in classify_reason("No change", D(10), D(11))


def test_cannot_hold_price_is_not_contradiction():
    assert classify_reason("Copper cost surge, cannot hold price", D("9.66"), D("10.66")) == []


def test_uncertain_and_vague():
    assert "REASON_UNCERTAIN" in classify_reason("Promo price ?", D("2.65"), D("2.51"))
    assert "VAGUE_REASON" in classify_reason("see email", D(1), D("1.1"))
