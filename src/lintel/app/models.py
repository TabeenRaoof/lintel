"""
The data model (Build Plan, "Data model"), as SQLAlchemy tables.

Rules the model enforces:
  - Every table a caseworker reads is reachable from an Agency, and every caseworker query is
    filtered by the caseworker's agency (guardrail 8).
  - The application date is set by the server when the application is created (decision 29).
  - Documents are never deleted: a replacement marks the old one "replaced" (Build Plan: one
    logical document; replacements kept, not deleted).
  - Check results store the full CheckResult as JSON, so the verdict can be explained later and
    re-judged without re-running a model.
"""

from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from lintel.app.db import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


def iso_utc(moment: datetime) -> str:
    """A stored time as ISO 8601 with its UTC offset. Postgres returns timezone-aware times;
    SQLite returns them without a zone, but we only ever store UTC, so the zone is added back."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.isoformat()


class Agency(Base):
    __tablename__ = "agency"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    province: Mapped[str] = mapped_column(String(2))

    settings: Mapped["AgencySettings"] = relationship(back_populates="agency", uselist=False)


class AgencySettings(Base):
    """One row per agency (Build Plan requirement 5)."""

    __tablename__ = "agency_settings"

    agency_id: Mapped[int] = mapped_column(ForeignKey("agency.id"), primary_key=True)
    valid_classes: Mapped[list] = mapped_column(JSON, default=lambda: ["noa", "reassessment"])
    early_window_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    cutoff_month: Mapped[int] = mapped_column(Integer, default=6)
    cutoff_day: Mapped[int] = mapped_column(Integer, default=1)
    block_on_fail: Mapped[bool] = mapped_column(Boolean, default=False)  # default: warn

    agency: Mapped[Agency] = relationship(back_populates="settings")


class Caseworker(Base):
    __tablename__ = "caseworker"

    id: Mapped[int] = mapped_column(primary_key=True)
    agency_id: Mapped[int] = mapped_column(ForeignKey("agency.id"), index=True)
    username: Mapped[str] = mapped_column(String(100), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))  # argon2, never the password
    display_name: Mapped[str] = mapped_column(String(200))

    agency: Mapped[Agency] = relationship()


class Application(Base):
    __tablename__ = "application"

    id: Mapped[int] = mapped_column(primary_key=True)
    agency_id: Mapped[int] = mapped_column(ForeignKey("agency.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    # Set by the server from created_at in Pacific time; only a caseworker can change it.
    application_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), default="open")
    contact_name: Mapped[str] = mapped_column(String(200))
    # SHA-256 of the private link token. The token itself is only shown to the applicant once.
    link_token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)

    agency: Mapped[Agency] = relationship()
    members: Mapped[list["HouseholdMember"]] = relationship(
        back_populates="application", order_by="HouseholdMember.id"
    )


class HouseholdMember(Base):
    __tablename__ = "household_member"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("application.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    date_of_birth: Mapped[date] = mapped_column(Date)
    full_time_student: Mapped[bool] = mapped_column(Boolean, default=False)  # declared
    student_verified: Mapped[bool | None] = mapped_column(Boolean, nullable=True)  # caseworker

    application: Mapped[Application] = relationship(back_populates="members")
    slots: Mapped[list["DocumentSlot"]] = relationship(
        back_populates="member", order_by="DocumentSlot.slot"
    )


class DocumentSlot(Base):
    """
    One adult's slot: A or B, an NOA each, whose accepted years are computed from the application
    date; or P (Proof of Income Statement) or I (ID or status document), optional and not checked
    (decision 78). services.SLOT_ORDER lists them.
    """

    __tablename__ = "document_slot"
    __table_args__ = (UniqueConstraint("member_id", "slot"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("household_member.id"), index=True)
    slot: Mapped[str] = mapped_column(String(1))  # "A", "B", "P" or "I"

    member: Mapped[HouseholdMember] = relationship(back_populates="slots")
    documents: Mapped[list["Document"]] = relationship(
        back_populates="slot", order_by="Document.id"
    )


class Document(Base):
    __tablename__ = "document"

    id: Mapped[int] = mapped_column(primary_key=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("document_slot.id"), index=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    # "current": the slot's document. "replaced": superseded by a newer upload (kept).
    # "blocked": failed a check while the agency blocks failures, so never became current.
    status: Mapped[str] = mapped_column(String(20), default="current")
    replaced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    slot: Mapped[DocumentSlot] = relationship(back_populates="documents")
    files: Mapped[list["DocumentFile"]] = relationship(
        back_populates="document", order_by="DocumentFile.page_order"
    )
    checks: Mapped[list["CheckRecord"]] = relationship(
        back_populates="document", order_by="CheckRecord.id"
    )
    overrides: Mapped[list["Override"]] = relationship(
        back_populates="document", order_by="Override.id"
    )


class DocumentFile(Base):
    __tablename__ = "document_file"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("document.id"), index=True)
    page_order: Mapped[int] = mapped_column(Integer)
    stored_name: Mapped[str] = mapped_column(String(100))  # random name; never the upload's name
    content_type: Mapped[str] = mapped_column(String(50))
    size_bytes: Mapped[int] = mapped_column(Integer)

    document: Mapped[Document] = relationship(back_populates="files")


class CheckRecord(Base):
    """One verification result: one per tier per document."""

    __tablename__ = "check_result"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("document.id"), index=True)
    tier: Mapped[str] = mapped_column(String(20))  # "fast" or "thorough"
    backend: Mapped[str] = mapped_column(String(100))
    result: Mapped[dict] = mapped_column(JSON)  # the full CheckResult
    applicant_warned: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    document: Mapped[Document] = relationship(back_populates="checks")


class Override(Base):
    __tablename__ = "override"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("document.id"), index=True)
    caseworker_id: Mapped[int] = mapped_column(ForeignKey("caseworker.id"))
    decision: Mapped[str] = mapped_column(String(10))  # "accept" or "reject"
    note: Mapped[str] = mapped_column(Text)  # required
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    document: Mapped[Document] = relationship(back_populates="overrides")
    caseworker: Mapped[Caseworker] = relationship()


class AuditLog(Base):
    """Who did what, when, and what changed (Build Plan requirement 4.4)."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    agency_id: Mapped[int] = mapped_column(ForeignKey("agency.id"), index=True)
    application_id: Mapped[int | None] = mapped_column(
        ForeignKey("application.id"), index=True, nullable=True
    )
    actor: Mapped[str] = mapped_column(String(100))  # "applicant", "system", "caseworker:<id>"
    action: Mapped[str] = mapped_column(String(50))
    target_type: Mapped[str] = mapped_column(String(50))
    target_id: Mapped[int] = mapped_column(Integer)
    before: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Job(Base):
    """Background work: the thorough check after upload (Build Plan: Postgres job table)."""

    __tablename__ = "job"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("document.id"), index=True)
    tier: Mapped[str] = mapped_column(String(20), default="thorough")
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class UploadBatch(Base):
    """
    A batch upload (decision 62): one adult's files, each page labelled, grouped into documents,
    with a proposed slot for each. Nothing reaches a slot until the applicant confirms; then each
    confirmed document goes through the usual upload and check (upload_document).
    """

    __tablename__ = "upload_batch"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("application.id"), index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("household_member.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    status: Mapped[str] = mapped_column(String(20), default="proposed")  # or "confirmed"
    classifier: Mapped[str] = mapped_column(String(100))  # which page classifier labelled it
    files: Mapped[list] = mapped_column(JSON)  # stored name, type, size, pages, uploaded name
    pages: Mapped[list] = mapped_column(JSON)  # one PageReading per page
    documents: Mapped[list] = mapped_column(JSON)  # page indexes, type, year, proposed slot
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    application: Mapped[Application] = relationship()
