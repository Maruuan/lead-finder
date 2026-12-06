"""SQLAlchemy mappings for the Menes Lab tables (migration menes_lab_m0). Drift-checked by tests."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, Boolean, Date, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import ARRAY, ENUM, JSONB, NUMERIC, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

TS = TIMESTAMP(timezone=True)


def _enum(name: str, *values: str) -> ENUM:
    return ENUM(*values, name=name, create_type=False)


ClinicStatus = _enum("clinic_status", "new", "researching", "qualified", "deprioritized", "client", "closed")
DataClassE = _enum("data_class", "P", "B")
Channel = _enum("contact_channel", "email", "phone", "whatsapp", "instagram_dm", "linkedin")
SourceKindE = _enum("source_kind", "website", "directory", "maps", "instagram", "searxng", "field_visit", "manual", "import")
PermMethod = _enum("permission_method", "field_visit", "inbound", "written", "form")
PermStatus = _enum("permission_status", "active", "withdrawn", "expired")
SuppScope = _enum("suppression_scope", "clinic", "contact", "contact_point")
CampaignStatusE = _enum("campaign_status", "draft", "pending_approval", "approved", "paused", "archived")
TemplateStatusE = _enum("template_status", "draft", "pending_approval", "approved", "retired")
VisitStatusE = _enum("visit_status", "planned", "done", "cancelled")
VisitOutcomeE = _enum("visit_outcome", "decision_maker_met", "referred_to_marketing", "permission_obtained", "asked_to_return",
                      "no_relevant_person", "not_interested", "requested_no_contact")
InteractionChannelE = _enum("interaction_channel", "email", "call", "visit", "whatsapp", "meeting", "inbound")
ReplyClassE = _enum("reply_class", "interested", "referral_to_marketing", "wrong_contact", "info_request", "not_interested",
                    "unsubscribe", "no_response")
OutreachStateE = _enum("outreach_state", "researched", "channel_checked", "drafted", "approved", "eligible", "sent",
                       "replied", "escalated", "blocked")


class Source(Base):
    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(SourceKindE)
    url: Mapped[str | None] = mapped_column(String)
    note: Mapped[str | None] = mapped_column(String)
    captured_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    captured_by: Mapped[str] = mapped_column(String)
    snapshot_ref: Mapped[str | None] = mapped_column(String)


class Clinic(Base):
    __tablename__ = "clinics"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String)
    name_normalized: Mapped[str] = mapped_column(String)
    specialties: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    type: Mapped[str | None] = mapped_column(String)
    website: Mapped[str | None] = mapped_column(String)
    website_domain: Mapped[str | None] = mapped_column(String)
    status: Mapped[str] = mapped_column(ClinicStatus, default="new")
    owner_notes: Mapped[str] = mapped_column(String, default="")
    source_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TS, default=func.now(), onupdate=func.now())


class Branch(Base):
    __tablename__ = "branches"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    clinic_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("clinics.id", ondelete="CASCADE"))
    name: Mapped[str | None] = mapped_column(String)
    address: Mapped[str | None] = mapped_column(String)
    area: Mapped[str | None] = mapped_column(String)
    city: Mapped[str | None] = mapped_column(String)
    lat: Mapped[Decimal | None] = mapped_column(NUMERIC(9, 6))
    lng: Mapped[Decimal | None] = mapped_column(NUMERIC(9, 6))
    maps_url: Mapped[str | None] = mapped_column(String)
    public_phone: Mapped[str | None] = mapped_column(String)
    opening_hours: Mapped[str | None] = mapped_column(String)
    source_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TS, default=func.now(), onupdate=func.now())


class Contact(Base):
    __tablename__ = "contacts"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    clinic_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("clinics.id", ondelete="CASCADE"))
    branch_id: Mapped[int | None] = mapped_column(BigInteger)
    full_name: Mapped[str | None] = mapped_column(String)
    role: Mapped[str | None] = mapped_column(String)
    role_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verification_method: Mapped[str | None] = mapped_column(String)
    data_class: Mapped[str] = mapped_column(DataClassE, default="P")
    source_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TS, default=func.now(), onupdate=func.now())


class ContactPoint(Base):
    __tablename__ = "contact_points"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    clinic_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("clinics.id", ondelete="CASCADE"))
    contact_id: Mapped[int | None] = mapped_column(BigInteger)
    channel: Mapped[str] = mapped_column(Channel)
    value: Mapped[str] = mapped_column(String)
    value_hash: Mapped[str] = mapped_column(String)
    is_business_listing: Mapped[bool] = mapped_column(Boolean, default=False)
    data_class: Mapped[str] = mapped_column(DataClassE, default="P")
    source_id: Mapped[int | None] = mapped_column(BigInteger)
    verified_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class Permission(Base):
    __tablename__ = "permissions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    contact_point_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("contact_points.id"))
    channel: Mapped[str] = mapped_column(Channel)
    purpose: Mapped[str] = mapped_column(String)
    method: Mapped[str] = mapped_column(PermMethod)
    obtained_at: Mapped[datetime] = mapped_column(TS)
    evidence_text: Mapped[str] = mapped_column(String)
    evidence_file: Mapped[str | None] = mapped_column(String)
    scope: Mapped[str] = mapped_column(String)
    recorded_by: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(PermStatus, default="active")
    withdrawn_at: Mapped[datetime | None] = mapped_column(TS)
    last_communication_at: Mapped[datetime | None] = mapped_column(TS)
    retain_until: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class SuppressionEntry(Base):
    __tablename__ = "suppression_list"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    scope: Mapped[str] = mapped_column(SuppScope)
    ref_id: Mapped[int | None] = mapped_column(BigInteger)
    value_hash: Mapped[str | None] = mapped_column(String)
    reason: Mapped[str] = mapped_column(String)
    source: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    actor: Mapped[str] = mapped_column(String)
    action: Mapped[str] = mapped_column(String)
    entity: Mapped[str] = mapped_column(String)
    entity_id: Mapped[str | None] = mapped_column(String)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class SystemFlag(Base):
    __tablename__ = "system_flags"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    value: Mapped[bool] = mapped_column(Boolean)
    note: Mapped[str] = mapped_column(String, default="")
    updated_by: Mapped[str] = mapped_column(String, default="system")
    updated_at: Mapped[datetime] = mapped_column(TS, default=func.now(), onupdate=func.now())


class Campaign(Base):
    __tablename__ = "campaigns"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String)
    channel: Mapped[str] = mapped_column(Channel)
    targeting_rules: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    purpose: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(CampaignStatusE, default="draft")
    approved_by: Mapped[str | None] = mapped_column(String)
    approved_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TS, default=func.now(), onupdate=func.now())


class CampaignTemplate(Base):
    __tablename__ = "campaign_templates"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("campaigns.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    language: Mapped[str] = mapped_column(String, default="en")
    body: Mapped[str] = mapped_column(String)
    variables: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    status: Mapped[str] = mapped_column(TemplateStatusE, default="draft")
    approved_by: Mapped[str | None] = mapped_column(String)
    approved_at: Mapped[datetime | None] = mapped_column(TS)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class OutreachMessage(Base):
    __tablename__ = "outreach_messages"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    campaign_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("campaigns.id", ondelete="CASCADE"))
    template_version_id: Mapped[int | None] = mapped_column(BigInteger)
    clinic_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("clinics.id", ondelete="CASCADE"))
    contact_point_id: Mapped[int | None] = mapped_column(BigInteger)
    state: Mapped[str] = mapped_column(OutreachStateE, default="researched")
    blocked_reason: Mapped[str | None] = mapped_column(String)
    draft_body: Mapped[str | None] = mapped_column(String)
    sent_at: Mapped[datetime | None] = mapped_column(TS)
    gate_checked_at: Mapped[datetime | None] = mapped_column(TS)
    gate_reasons: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    approved_by: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TS, default=func.now(), onupdate=func.now())


class DiscoveryRun(Base):
    __tablename__ = "discovery_runs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    criteria: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    sources: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    counts: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    cost_usd: Mapped[Decimal] = mapped_column(NUMERIC(10, 4), default=Decimal(0))
    job_id: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())



class ResearchProfile(Base):
    __tablename__ = "research_profiles"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    clinic_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("clinics.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    findings: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    hypotheses: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    opportunity_summary: Mapped[str | None] = mapped_column(String)
    provider: Mapped[str | None] = mapped_column(String)
    model: Mapped[str | None] = mapped_column(String)
    prompt_version: Mapped[str | None] = mapped_column(String)
    data_classes_sent: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class LeadScore(Base):
    __tablename__ = "lead_scores"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    clinic_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("clinics.id", ondelete="CASCADE"))
    commercial: Mapped[int] = mapped_column(Integer)
    marketing_opportunity: Mapped[int] = mapped_column(Integer)
    scale_growth: Mapped[int] = mapped_column(Integer)
    decision_maker_access: Mapped[int] = mapped_column(Integer)
    geography: Mapped[int] = mapped_column(Integer)
    total: Mapped[int] = mapped_column(Integer)
    band: Mapped[str] = mapped_column(String)
    rationale: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    computed_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class FieldVisit(Base):
    __tablename__ = "field_visits"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    clinic_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("clinics.id", ondelete="CASCADE"))
    branch_id: Mapped[int | None] = mapped_column(BigInteger)
    assigned_to: Mapped[str | None] = mapped_column(String)
    planned_for: Mapped[date | None] = mapped_column(Date)
    route_cluster: Mapped[str | None] = mapped_column(String)
    brief_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(VisitStatusE, default="planned")
    outcome: Mapped[str | None] = mapped_column(VisitOutcomeE)
    person_reached: Mapped[str | None] = mapped_column(String)
    next_action: Mapped[str | None] = mapped_column(String)
    follow_up_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(TS, default=func.now(), onupdate=func.now())


class Interaction(Base):
    __tablename__ = "interactions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    clinic_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("clinics.id", ondelete="CASCADE"))
    contact_id: Mapped[int | None] = mapped_column(BigInteger)
    channel: Mapped[str] = mapped_column(InteractionChannelE)
    direction: Mapped[str] = mapped_column(String)
    summary: Mapped[str] = mapped_column(String)
    classification: Mapped[str | None] = mapped_column(ReplyClassE)
    classified_by: Mapped[str | None] = mapped_column(String)
    outreach_message_id: Mapped[int | None] = mapped_column(BigInteger)
    ai_suggestion: Mapped[str | None] = mapped_column(ReplyClassE)
    ai_note: Mapped[str | None] = mapped_column(String)
    occurred_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
