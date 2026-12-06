"""M1: CSV clinic import — dedupe, branches, data classes, suppression, provenance."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.clinics.importer import import_csv, map_headers
from app.clinics.normalize import instagram_handle, normalize_name, website_domain
from app.compliance.normalize import value_hash
from tests.conftest import needs_services

CSV = """﻿Clinic Name,Branch,Address,City,Phone,Website,Instagram,Specialty,Contact Name,Contact Role,Contact Phone,Random Column
Smile Dental Clinic,Heliopolis,12 Baghdad St,Cairo,+20 2 2418 0000,https://www.smiledental.eg/,@smile.dental,Dental,Dr. Mona Adel,Owner,+20 100 555 1212,x
Smile Dental,Maadi,9 Road 9,Cairo,02 2358 0000,smiledental.eg,,Dental,,,,y
عيادة النور لطب الأسنان,,شارع التحرير,الجيزة,0020-2-3333-4444,,https://instagram.com/alnoor.dent/,أسنان,,,,
عياده النور لطب الاسنان,,شارع التحرير,الجيزة,,,,,,,,
Skin Lab,,5 Street 9,Alexandria,+20 3 111 2222,,skinlab.alex,Dermatology,,,,
Blocked Clinic,,1 Main,Cairo,+20 2 9999 0000,,,,,,,
,,no name row,Cairo,,,,,,,,
Glow Derma Center,,7 Nile St,Cairo,+20 2 2418 0000,,,Dermatology,,,,
"""


@pytest.fixture
def s() -> Iterator[Session]:
    from app.db import engine

    conn = engine().connect()
    tx = conn.begin()
    session = Session(bind=conn)
    yield session
    session.close()
    tx.rollback()
    conn.close()


def test_normalizers() -> None:
    assert normalize_name("Smile Dental Clinic") == normalize_name("smile  dental") == "smile dental"
    assert normalize_name("عيادة النور لطب الأسنان") == normalize_name("عياده النور لطب الاسنان")
    assert website_domain("https://www.smiledental.eg/") == website_domain("smiledental.eg") == "smiledental.eg"
    assert website_domain("https://facebook.com/x") is None
    assert instagram_handle("https://instagram.com/alnoor.dent/") == "alnoor.dent" == instagram_handle("@AlNoor.Dent")
    mapping, unknown = map_headers(["Clinic Name", "المدينة", "Contact Phone", "Random Column"])
    assert mapping == {"Clinic Name": "name", "المدينة": "city", "Contact Phone": "contact_phone"} and unknown == ["Random Column"]


@needs_services
def test_import_dedupes_and_classifies(s: Session) -> None:
    from app.models import Account
    from app.models_menes import AuditLog, Branch, Clinic, Contact, ContactPoint, SuppressionEntry

    s.add(SuppressionEntry(scope="contact_point", value_hash=value_hash("phone", "+20 2 9999 0000"),
                           reason="requested_no_contact", source="field visit"))
    s.flush()
    r = import_csv(s, CSV, filename="clinics.csv", actor="test")
    assert r.rows == 8
    # Smile x2 (same domain) -> 1 clinic, 2 branches; Noor x2 (Arabic spelling variants, same city) -> 1;
    # Skin Lab; Glow Derma shares Smile's phone but a different name -> separate clinic, flagged for review.
    assert r.clinics_created == 4, r
    assert r.matched_by == {"website": 1, "name+city": 1}
    assert len(r.possible_duplicates) == 1 and r.possible_duplicates[0]["name"] == "Glow Derma Center"
    assert r.suppressed_skipped == 1
    assert {x["reason"] for x in r.skipped} == {"on suppression list", "no clinic name"}
    assert r.unknown_columns == ["Random Column"]

    smile = s.execute(select(Clinic).where(Clinic.website_domain == "smiledental.eg")).scalar_one()
    assert s.execute(select(func.count()).select_from(Branch).where(Branch.clinic_id == smile.id)).scalar() == 2
    pts = s.execute(select(ContactPoint).where(ContactPoint.clinic_id == smile.id)).scalars().all()
    business = [p for p in pts if p.is_business_listing]
    personal = [p for p in pts if not p.is_business_listing]
    assert {p.data_class for p in business} == {"B"} and {p.data_class for p in personal} == {"P"}
    assert [p.value for p in personal] == ["+20 100 555 1212"]
    mona = s.execute(select(Contact).where(Contact.clinic_id == smile.id)).scalar_one()
    assert mona.full_name == "Dr. Mona Adel" and mona.role_verified is False and mona.data_class == "P"
    assert s.execute(select(Account.clinic_id).where(Account.username == "smile.dental")).scalar() == smile.id
    assert s.execute(select(Account.clinic_id).where(Account.username == "skinlab.alex")).scalar() is not None
    assert all(c.source_id is not None for c in s.execute(select(Clinic)).scalars())  # provenance
    assert s.execute(select(AuditLog.action).where(AuditLog.action == "import_clinics")).scalar() == "import_clinics"

    # Re-importing the same file creates nothing new (idempotent dedupe against the DB).
    r2 = import_csv(s, CSV, filename="clinics.csv", actor="test")
    assert r2.clinics_created == 0 and r2.branches_created == 0 and r2.contact_points_created == 0, r2


@needs_services
def test_missing_name_column_is_a_clear_error(s: Session) -> None:
    with pytest.raises(ValueError, match="No clinic-name column"):
        import_csv(s, "foo,bar\n1,2\n", filename="x.csv", actor="test")
