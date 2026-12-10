from datetime import date as Date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=72)


class SignupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=10, max_length=72)


class VendorInput(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: UUID | None = None
    name: str = Field(min_length=1, max_length=160)
    company: str | None = Field(default=None, max_length=160)
    email: str | None = Field(default=None, max_length=254)
    whatsapp: str | None = Field(default=None, max_length=80)
    country: str | None = Field(default=None, max_length=100)
    website: str | None = Field(default=None, max_length=500)
    niche: str | None = None
    dr: Decimal | None = Field(default=None, ge=0, le=100)
    da: Decimal | None = Field(default=None, ge=0, le=100)
    traffic: int | None = Field(default=None, ge=0)
    rds: int | None = Field(default=None, ge=0)
    price: Decimal | None = Field(default=None, ge=0)
    niche_edit_price: Decimal | None = Field(default=None, ge=0)
    payment_details: str | None = None
    status: str = Field(default="Active", max_length=30)
    notes: str | None = None

    @field_validator("id", mode="before")
    @classmethod
    def empty_id_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("dr", "da", "traffic", "rds", "price", "niche_edit_price", mode="before")
    @classmethod
    def empty_number_is_missing(cls, value):
        return None if value == "" else value


OrderStatus = Literal[
    "Order Placed",
    "Article Preparation",
    "Article Ready",
    "Article Submitted",
    "Under Review",
    "Revision Required",
    "Approved",
    "Published",
    "Live Link Received",
    "Indexing Pending",
    "Indexed",
    "Not Indexed",
    "Rejected",
    "Cancelled",
]
PaymentStatus = Literal["Unpaid", "Partial", "Partially Paid", "Paid", "Overdue", "Refunded"]


class OrderInput(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: UUID | None = None
    client_id: UUID | None = None
    vendor_id: UUID | None = None
    client: str = Field(min_length=1, max_length=160)
    vendor: str | None = Field(default=None, max_length=160)
    site: str = Field(min_length=1, max_length=500)
    url: str | None = Field(default=None, max_length=1000)
    niche: str | None = Field(default=None, max_length=200)
    country: str | None = Field(default=None, max_length=100)
    dr: Decimal | None = Field(default=None, ge=0, le=100)
    da: Decimal | None = Field(default=None, ge=0, le=100)
    traffic: int | None = Field(default=None, ge=0)
    target: str | None = Field(default=None, max_length=1000)
    anchor: str | None = Field(default=None, max_length=500)
    title: str | None = Field(default=None, max_length=500)
    article_document: str | None = Field(default=None, max_length=1000)
    article_requirements: str | None = None
    date: Date | None = None
    deadline: Date | None = None
    submitted_date: Date | None = None
    publication_date: Date | None = None
    live: str | None = Field(default=None, max_length=1000)
    delivered: Date | None = None
    price: Decimal | None = Field(default=None, ge=0)
    cost: Decimal | None = Field(default=None, ge=0)
    pay: PaymentStatus = "Unpaid"
    status: OrderStatus = "Order Placed"
    notes: str | None = None

    @field_validator("id", "client_id", "vendor_id", mode="before")
    @classmethod
    def empty_id_is_missing(cls, value):
        return None if value == "" else value

    @field_validator(
        "dr",
        "da",
        "traffic",
        "price",
        "cost",
        mode="before",
    )
    @classmethod
    def empty_number_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("date", "deadline", "submitted_date", "publication_date", "delivered", mode="before")
    @classmethod
    def empty_date_is_missing(cls, value):
        return None if value == "" else value


ClientStatus = Literal[
    "New Prospect",
    "Contacted",
    "Email Sent",
    "Follow-up Required",
    "Replied",
    "Interested",
    "Negotiation",
    "Proposal Sent",
    "Converted",
    "Not Interested",
    "Lost",
]
OutreachStage = Literal[
    "Initial Email",
    "First Follow-up",
    "Second Follow-up",
    "Third Follow-up",
    "Final Follow-up",
]


class ClientInput(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: UUID | None = None
    name: str = Field(min_length=1, max_length=160)
    company: str | None = Field(default=None, max_length=160)
    email: str | None = Field(default=None, max_length=254)
    website: str | None = Field(default=None, max_length=500)
    country: str | None = Field(default=None, max_length=100)
    niche: str | None = Field(default=None, max_length=200)
    contact_person: str | None = Field(default=None, max_length=160)
    member: str | None = Field(default=None, max_length=160)
    source: str | None = Field(default=None, max_length=100)
    status: ClientStatus = "New Prospect"
    stage: OutreachStage | None = None
    services: str | None = None
    budget: Decimal | None = Field(default=None, ge=0)
    last: Date | None = None
    next: Date | None = None
    notes: str | None = None

    @field_validator("id", mode="before")
    @classmethod
    def empty_id_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("budget", mode="before")
    @classmethod
    def empty_budget_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("last", "next", mode="before")
    @classmethod
    def empty_date_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("stage", mode="before")
    @classmethod
    def empty_stage_is_missing(cls, value):
        return None if value == "" else value


class WebsiteInput(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: UUID | None = None
    domain: str = Field(min_length=1, max_length=255)
    url: str | None = Field(default=None, max_length=1000)
    niche: str | None = Field(default=None, max_length=200)
    country: str | None = Field(default=None, max_length=100)
    language: str | None = Field(default=None, max_length=100)
    dr: Decimal | None = Field(default=None, ge=0, le=100)
    da: Decimal | None = Field(default=None, ge=0, le=100)
    traffic: int | None = Field(default=None, ge=0)
    rds: int | None = Field(default=None, ge=0)
    spam: Decimal | None = Field(default=None, ge=0, le=100)
    traffic_country: str | None = Field(default=None, max_length=100)
    contact_person: str | None = Field(default=None, max_length=160)
    email: str | None = Field(default=None, max_length=254)
    whatsapp: str | None = Field(default=None, max_length=80)
    price: Decimal | None = Field(default=None, ge=0)
    gp: Literal["Yes", "No"] | None = None
    ne: Literal["Yes", "No"] | None = None
    sponsored: Literal["Yes", "No"] | None = None
    news: Literal["Yes", "No"] | None = None
    source: str | None = Field(default=None, max_length=160)
    researcher: str | None = Field(default=None, max_length=160)
    outreach: Literal["Not Contacted", "Contacted", "Replied", "Interested", "Not Interested"] = "Not Contacted"
    notes: str | None = None
    date_added: Date | None = None

    @field_validator("id", mode="before")
    @classmethod
    def empty_id_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("domain", mode="before")
    @classmethod
    def normalize_domain(cls, value):
        if not isinstance(value, str):
            return value
        domain = value.strip().casefold().rstrip(".")
        for prefix in ("https://", "http://"):
            if domain.startswith(prefix):
                domain = domain[len(prefix):]
                break
        domain = domain.split("/", 1)[0].split(":", 1)[0]
        if domain.startswith("www."):
            domain = domain[4:]
        return domain

    @field_validator("dr", "da", "traffic", "rds", "spam", "price", mode="before")
    @classmethod
    def empty_number_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("date_added", mode="before")
    @classmethod
    def empty_date_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("gp", "ne", "sponsored", "news", mode="before")
    @classmethod
    def empty_optional_flag_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("outreach", mode="before")
    @classmethod
    def empty_outreach_uses_default(cls, value):
        return "Not Contacted" if value == "" else value


BacklinkStatus = Literal[
    "Pending",
    "Pending Publication",
    "Live",
    "Indexing Pending",
    "Indexed",
    "Not Indexed",
    "Check Again",
    "Needs Recheck",
    "Lost Link",
    "Broken Link",
]


class BacklinkInput(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: UUID | None = None
    client_id: UUID | None = None
    vendor_id: UUID | None = None
    order_id: UUID | None = None
    url: str = Field(min_length=1, max_length=1000)
    target: str | None = Field(default=None, max_length=1000)
    anchor: str | None = Field(default=None, max_length=500)
    vendor: str | None = Field(default=None, max_length=160)
    client: str | None = Field(default=None, max_length=160)
    site: str | None = Field(default=None, max_length=500)
    pub: Date | None = None
    checked: Date | None = None
    status: BacklinkStatus = "Pending"
    link_status: BacklinkStatus = "Pending"
    notes: str | None = None

    @field_validator("id", "client_id", "vendor_id", "order_id", mode="before")
    @classmethod
    def empty_id_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("pub", "checked", mode="before")
    @classmethod
    def empty_date_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("status", "link_status", mode="before")
    @classmethod
    def empty_status_uses_default(cls, value):
        return "Pending" if value == "" else value


class CommunicationInput(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: UUID | None = None
    party: str = Field(min_length=1, max_length=160)
    type: Literal["Client", "Vendor"]
    channel: str = Field(min_length=1, max_length=80)
    date: Date | None = None
    note: str

    @field_validator("id", mode="before")
    @classmethod
    def empty_id_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("date", mode="before")
    @classmethod
    def empty_date_is_missing(cls, value):
        return None if value == "" else value


class TeamMemberInput(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: UUID | None = None
    name: str = Field(min_length=1, max_length=160)
    email: str | None = Field(default=None, max_length=254)
    niches: str | None = None
    countries: str | None = None
    target: int | None = Field(default=None, ge=0)
    sent: int = Field(default=0, ge=0)
    fups: int = Field(default=0, ge=0)
    sites: int = Field(default=0, ge=0)

    @field_validator("id", mode="before")
    @classmethod
    def empty_id_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("target", mode="before")
    @classmethod
    def empty_target_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("sent", "fups", "sites", mode="before")
    @classmethod
    def empty_count_uses_zero(cls, value):
        return 0 if value == "" else value


TaskPriority = Literal["Low", "Medium", "High"]
TaskStatus = Literal["To Do", "In Progress", "Completed"]


class TaskInput(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: UUID | None = None
    member_id: UUID | None = None
    member: str | None = Field(default=None, max_length=160)
    title: str = Field(min_length=1, max_length=500)
    desc: str | None = None
    priority: TaskPriority = "Medium"
    deadline: Date | None = None
    status: TaskStatus = "To Do"

    @field_validator("id", "member_id", mode="before")
    @classmethod
    def empty_id_is_missing(cls, value):
        return None if value == "" else value

    @field_validator("deadline", mode="before")
    @classmethod
    def empty_date_is_missing(cls, value):
        return None if value == "" else value


class EmailSendInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    to: str = Field(min_length=3, max_length=2000)
    cc: str | None = Field(default=None, max_length=2000)
    subject: str = Field(min_length=1, max_length=1000)
    body: str = Field(max_length=100000)
    thread_id: str | None = Field(default=None, max_length=128)
