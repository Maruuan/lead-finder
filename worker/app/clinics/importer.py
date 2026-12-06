"""Import clinics from CSV into clinics / branches / contacts / contact_points / sources.

Dedupe order (first match wins): website domain -> exact normalized name + city -> business phone ->
Instagram handle. A phone/Instagram match with a clearly different name is NOT merged: it is listed
as a possible duplicate for human review.
A matching row at a different address becomes a new branch of the same clinic.
Person-level columns (contact name/role/phone/email) are stored as class P (personal).
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clinics.normalize import instagram_handle, normalize_name, website_domain
from app.compliance.audit import audit
from app.compliance.normalize import normalize_value, value_hash
from app.models import Account
from app.models_menes import Branch, Clinic, Contact, ContactPoint, Source, SuppressionEntry

# Accepted header spellings (lowercased, spaces/underscores ignored) -> field.
ALIASES: dict[str, list[str]] = {
    "name": ["name", "clinic", "clinicname", "clinic_name", "اسم", "اسمالعيادة", "العيادة"],
    "branch": ["branch", "branchname", "فرع"],
    "address": ["address", "العنوان", "عنوان"],
    "area": ["area", "district", "neighborhood", "منطقة", "الحي"],
    "city": ["city", "المدينة", "مدينة", "محافظة"],
    "phone": ["phone", "telephone", "tel", "mobile", "clinicphone", "هاتف", "تليفون", "رقم"],
    "email": ["email", "mail", "clinicemail", "البريد", "ايميل"],
    "website": ["website", "site", "url", "web", "الموقع"],
    "instagram": ["instagram", "ig", "insta", "انستجرام"],
    "facebook": ["facebook", "fb", "فيسبوك"],
    "specialty": ["specialty", "speciality", "specialties", "category", "type", "التخصص", "تخصص"],
    "maps_url": ["maps", "mapsurl", "googlemaps", "maplink", "location", "خريطة"],
    "lat": ["lat", "latitude"],
    "lng": ["lng", "lon", "long", "longitude"],
    "contact_name": ["contactname", "contact", "owner", "manager", "doctor", "decisionmaker", "المسؤول", "المدير"],
    "contact_role": ["contactrole", "role", "title", "position", "الوظيفة"],
    "contact_phone": ["contactphone", "managerphone", "ownerphone"],
    "contact_email": ["contactemail", "manageremail", "owneremail"],
    "notes": ["notes", "note", "comments", "ملاحظات"],
}
_LOOKUP = {a: f for f, aliases in ALIASES.items() for a in aliases}


def name_similarity(a: str, b: str) -> float:
    """Token Jaccard on normalized names (0..1)."""
    ta, tb = set(normalize_name(a).split()), set(normalize_name(b).split())
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def _key(h: str) -> str:
    return h.strip().lower().replace(" ", "").replace("_", "").replace("-", "")


def map_headers(headers: list[str]) -> tuple[dict[str, str], list[str]]:
    mapping: dict[str, str] = {}
    unknown: list[str] = []
    for h in headers:
        f = _LOOKUP.get(_key(h)) or _LOOKUP.get(h.strip().lower())
        if f and f not in mapping.values():
            mapping[h] = f
        elif h.strip():
            unknown.append(h)
    return mapping, unknown


@dataclass
class ImportReport:
    rows: int = 0
    clinics_created: int = 0
    clinics_matched: int = 0
    branches_created: int = 0
    contacts_created: int = 0
    contact_points_created: int = 0
    instagram_linked: int = 0
    suppressed_skipped: int = 0
    skipped: list[dict[str, Any]] = field(default_factory=list)
    possible_duplicates: list[dict[str, Any]] = field(default_factory=list)
    matched_by: dict[str, int] = field(default_factory=dict)
    unknown_columns: list[str] = field(default_factory=list)


def _coord(v: str | None, limit: int) -> Decimal | None:
    try:
        d = Decimal(str(v).replace(",", ".")) if v else None
    except InvalidOperation:
        return None
    return d if d is not None and -limit <= d <= limit else None


def _clean(v: object) -> str | None:
    s = str(v).strip() if v is not None else ""
    return s or None


def _find_clinic(s: Session, row: dict[str, str | None], cache: dict[str, int]) -> tuple[Clinic | None, str | None]:
    """Each key is checked against this file (cache) and then the database, strictly in priority order."""
    dom = website_domain(row.get("website"))
    phone = row.get("phone")
    if phone and len(normalize_value("phone", phone)) < 7:
        phone = None
    ig = instagram_handle(row.get("instagram"))
    name_n = normalize_name(row["name"] or "")
    city = (row.get("city") or "").strip().lower()

    def by_domain() -> Clinic | None:
        return s.execute(select(Clinic).where(Clinic.website_domain == dom)).scalars().first()

    def by_name() -> Clinic | None:
        for c in s.execute(select(Clinic).where(Clinic.name_normalized == name_n)).scalars():
            cities = {(b.city or "").strip().lower() for b in s.execute(select(Branch).where(Branch.clinic_id == c.id)).scalars()}
            if not city or not cities or city in cities:
                return c
        return None

    def by_phone() -> Clinic | None:
        cp = s.execute(select(ContactPoint).where(ContactPoint.value_hash == value_hash("phone", phone or ""),
                                                  ContactPoint.is_business_listing.is_(True))).scalars().first()
        return s.get(Clinic, cp.clinic_id) if cp else None

    def by_ig() -> Clinic | None:
        acc = s.execute(select(Account).where(Account.username == ig, Account.clinic_id.is_not(None))).scalars().first()
        return s.get(Clinic, acc.clinic_id) if acc and acc.clinic_id else None

    checks: list[tuple[str, str | None, Callable[[], Clinic | None]]] = [
        ("website", f"d:{dom}" if dom else None, by_domain),
        ("name+city", f"n:{name_n}|{city}" if name_n else None, by_name),
        ("phone", f"p:{value_hash('phone', phone)}" if phone else None, by_phone),
        ("instagram", f"i:{ig}" if ig else None, by_ig),
    ]
    for how, key, db_lookup in checks:
        if key is None:
            continue
        if key in cache:
            return s.get(Clinic, cache[key]), how
        found = db_lookup()
        if found is not None:
            return found, how
    return None, None


def _remember(cache: dict[str, int], c: Clinic, row: dict[str, str | None]) -> None:
    dom = website_domain(row.get("website"))
    if dom:
        cache[f"d:{dom}"] = c.id
    if row.get("phone"):
        cache[f"p:{value_hash('phone', row['phone'] or '')}"] = c.id
    ig = instagram_handle(row.get("instagram"))
    if ig:
        cache[f"i:{ig}"] = c.id
    cache[f"n:{normalize_name(row['name'] or '')}|{(row.get('city') or '').strip().lower()}"] = c.id


def _suppressed(s: Session, row: dict[str, str | None]) -> bool:
    hashes = [value_hash("phone", row["phone"] or "")] if row.get("phone") else []
    if row.get("email"):
        hashes.append(value_hash("email", row["email"] or ""))
    return bool(hashes) and s.execute(select(SuppressionEntry.id).where(SuppressionEntry.value_hash.in_(hashes))).first() is not None


def _add_point(s: Session, clinic: Clinic, channel: str, value: str | None, *, contact: Contact | None,
               business: bool, source: Source, report: ImportReport) -> None:
    if not value:
        return
    h = value_hash(channel, value)
    exists = s.execute(select(ContactPoint.id).where(ContactPoint.clinic_id == clinic.id, ContactPoint.channel == channel,
                                                     ContactPoint.value_hash == h)).first()
    if exists:
        return
    s.add(ContactPoint(clinic_id=clinic.id, contact_id=contact.id if contact else None, channel=channel, value=value,
                       value_hash=h, is_business_listing=business, data_class="B" if business else "P", source_id=source.id))
    report.contact_points_created += 1


def import_csv(s: Session, content: str, *, filename: str, actor: str) -> ImportReport:
    report = ImportReport()
    reader = csv.DictReader(io.StringIO(content.lstrip("﻿")))
    mapping, report.unknown_columns = map_headers(list(reader.fieldnames or []))
    if "name" not in mapping.values():
        raise ValueError(f"No clinic-name column found. Columns seen: {', '.join(reader.fieldnames or [])}")
    source = Source(kind="import", note=f"CSV import: {filename}", captured_by=actor)
    s.add(source)
    s.flush()
    cache: dict[str, int] = {}
    for i, raw in enumerate(reader, start=2):  # row 1 is the header
        report.rows += 1
        row = {f: _clean(raw.get(h)) for h, f in mapping.items()}
        if not row.get("name"):
            report.skipped.append({"row": i, "reason": "no clinic name"})
            continue
        if _suppressed(s, row):
            report.suppressed_skipped += 1
            report.skipped.append({"row": i, "reason": "on suppression list"})
            continue
        clinic, how = _find_clinic(s, row, cache)
        if clinic is not None and how in ("phone", "instagram") and name_similarity(clinic.name, row["name"] or "") < 0.5:
            # Shared reception numbers / agency-run accounts would merge different businesses: keep
            # them separate and let a human decide.
            report.possible_duplicates.append(
                {"row": i, "name": row["name"], "same_" + how + "_as_clinic_id": clinic.id, "existing_name": clinic.name})
            clinic, how = None, None
        if clinic is None:
            clinic = Clinic(name=row["name"] or "", name_normalized=normalize_name(row["name"] or ""),
                            specialties=[x.strip() for x in (row.get("specialty") or "").replace("؛", ",").split(",") if x.strip()],
                            website=row.get("website"), website_domain=website_domain(row.get("website")),
                            owner_notes=row.get("notes") or "", source_id=source.id)
            s.add(clinic)
            s.flush()
            report.clinics_created += 1
        else:
            report.clinics_matched += 1
            report.matched_by[how or "?"] = report.matched_by.get(how or "?", 0) + 1
            clinic.website = clinic.website or row.get("website")
            clinic.website_domain = clinic.website_domain or website_domain(row.get("website"))
            for sp in [x.strip() for x in (row.get("specialty") or "").split(",") if x.strip()]:
                if sp not in clinic.specialties:
                    clinic.specialties = [*clinic.specialties, sp]
        _remember(cache, clinic, row)

        # Branch: one per distinct address (or city/area when there is no address).
        addr_key = (row.get("address") or f"{row.get('area') or ''} {row.get('city') or ''}").strip().lower()
        branches = s.execute(select(Branch).where(Branch.clinic_id == clinic.id)).scalars().all()
        branch = next((b for b in branches if (b.address or f"{b.area or ''} {b.city or ''}").strip().lower() == addr_key), None)
        if branch is None:
            branch = Branch(clinic_id=clinic.id, name=row.get("branch"), address=row.get("address"), area=row.get("area"),
                            city=row.get("city"), maps_url=row.get("maps_url"), public_phone=row.get("phone"),
                            lat=_coord(row.get("lat"), 90), lng=_coord(row.get("lng"), 180), source_id=source.id)
            s.add(branch)
            s.flush()
            report.branches_created += 1

        _add_point(s, clinic, "phone", row.get("phone"), contact=None, business=True, source=source, report=report)
        _add_point(s, clinic, "email", row.get("email"), contact=None, business=True, source=source, report=report)

        if row.get("contact_name") or row.get("contact_phone") or row.get("contact_email"):
            person = Contact(clinic_id=clinic.id, branch_id=branch.id, full_name=row.get("contact_name"),
                             role=row.get("contact_role"), role_verified=False, data_class="P", source_id=source.id)
            s.add(person)
            s.flush()
            report.contacts_created += 1
            _add_point(s, clinic, "phone", row.get("contact_phone"), contact=person, business=False, source=source, report=report)
            _add_point(s, clinic, "email", row.get("contact_email"), contact=person, business=False, source=source, report=report)

        ig = instagram_handle(row.get("instagram"))
        if ig:
            acc = s.execute(select(Account).where(Account.username == ig)).scalar_one_or_none()
            if acc is None:
                s.add(Account(username=ig, clinic_id=clinic.id, is_seed=False, match_reasons=[]))
                report.instagram_linked += 1
            elif acc.clinic_id is None:
                acc.clinic_id = clinic.id
                report.instagram_linked += 1
        s.flush()
    audit(s, actor=actor, action="import_clinics", entity="source", entity_id=source.id,
          after={"filename": filename, "rows": report.rows, "created": report.clinics_created, "matched": report.clinics_matched})
    return report
