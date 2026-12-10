import datetime as dt

from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, text
from sqlalchemy.orm import declared_attr, relationship

from .database import Base, JsonType


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def utc_now_naive() -> dt.datetime:
    return utc_now().replace(tzinfo=None)


class Workspace(Base):
    __tablename__ = "workspaces"

    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class WorkspaceOwned:
    @declared_attr
    def workspace_id(cls):
        return Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String(80), unique=True, nullable=False)
    password_hash = Column(String(120), nullable=False)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False, default="admin")
    active = Column(Boolean, nullable=False, default=True)
    team_member_id = Column(
        String(36),
        ForeignKey("team_members.id", ondelete="SET NULL"),
        nullable=True,
    )
    permissions = Column(JsonType, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class AppState(Base):
    __tablename__ = "app_state"

    id = Column(Integer, primary_key=True)
    data = Column(JsonType, nullable=False)
    updated_at = Column(DateTime(), default=utc_now_naive, onupdate=utc_now_naive)


class Vendor(WorkspaceOwned, Base):
    __tablename__ = "vendors"
    __table_args__ = (
        Index("ix_vendors_name", "name"),
        Index("ix_vendors_deleted_at", "deleted_at"),
    )

    id = Column(String(36), primary_key=True)
    name = Column(String(160), nullable=False)
    company = Column(String(160))
    email = Column(String(254))
    whatsapp = Column(String(80))
    country = Column(String(100))
    website = Column(String(500))
    niche = Column(Text)
    dr = Column(Numeric(5, 2))
    da = Column(Numeric(5, 2))
    traffic = Column(Integer)
    rds = Column(Integer)
    price = Column(Numeric(12, 2))
    niche_edit_price = Column(Numeric(12, 2))
    payment_details = Column(Text)
    status = Column(String(30), nullable=False, default="Active")
    notes = Column(Text)
    position = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    deleted_at = Column(DateTime(timezone=True))

    orders = relationship("VendorOrder", back_populates="vendor")


class VendorOrder(WorkspaceOwned, Base):
    __tablename__ = "vendor_orders"
    __table_args__ = (
        Index("ix_vendor_orders_vendor_id", "vendor_id"),
        Index("ix_vendor_orders_status_deadline", "status", "deadline"),
        Index("ix_vendor_orders_deleted_at", "deleted_at"),
    )

    id = Column(String(36), primary_key=True)
    client_id = Column(
        String(36),
        ForeignKey("clients.id", ondelete="SET NULL", name="fk_vendor_orders_client_id_clients"),
    )
    vendor_id = Column(String(36), ForeignKey("vendors.id", ondelete="SET NULL"))
    vendor_label = Column(String(160))
    client_name = Column(String(160), nullable=False)
    site = Column(String(500), nullable=False)
    url = Column(String(1000))
    niche = Column(String(200))
    country = Column(String(100))
    dr = Column(Numeric(5, 2))
    da = Column(Numeric(5, 2))
    traffic = Column(Integer)
    target = Column(String(1000))
    anchor = Column(String(500))
    title = Column(String(500))
    article_document = Column(String(1000))
    article_requirements = Column(Text)
    order_date = Column(Date)
    deadline = Column(Date)
    submitted_date = Column(Date)
    publication_date = Column(Date)
    live = Column(String(1000))
    delivered = Column(Date)
    price = Column(Numeric(12, 2))
    cost = Column(Numeric(12, 2))
    profit_margin = Column(Numeric(12, 2))
    payment_status = Column(String(30), nullable=False, default="Unpaid")
    status = Column(String(40), nullable=False, default="Order Placed")
    notes = Column(Text)
    position = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    deleted_at = Column(DateTime(timezone=True))

    vendor = relationship("Vendor", back_populates="orders")
    client = relationship("Client", back_populates="orders")
    status_history = relationship(
        "VendorOrderStatusHistory",
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="VendorOrderStatusHistory.changed_at",
    )


class VendorOrderStatusHistory(WorkspaceOwned, Base):
    __tablename__ = "vendor_order_status_history"
    __table_args__ = (Index("ix_order_status_history_order_time", "order_id", "changed_at"),)

    id = Column(Integer, primary_key=True)
    order_id = Column(String(36), ForeignKey("vendor_orders.id", ondelete="CASCADE"), nullable=False)
    old_status = Column(String(40))
    new_status = Column(String(40), nullable=False)
    changed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    changed_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    note = Column(Text)

    order = relationship("VendorOrder", back_populates="status_history")


class Client(WorkspaceOwned, Base):
    __tablename__ = "clients"
    __table_args__ = (
        Index("ix_clients_name", "name"),
        Index("ix_clients_email", "email"),
        Index("ix_clients_deleted_at", "deleted_at"),
    )

    id = Column(String(36), primary_key=True)
    name = Column(String(160), nullable=False)
    company = Column(String(160))
    email = Column(String(254))
    website = Column(String(500))
    country = Column(String(100))
    niche = Column(String(200))
    contact_person = Column(String(160))
    assigned_member = Column(String(160))
    lead_source = Column(String(100))
    status = Column(String(40), nullable=False, default="New Prospect")
    outreach_stage = Column(String(40))
    services = Column(Text)
    budget = Column(Numeric(12, 2))
    last_contact = Column(Date)
    next_follow_up = Column(Date)
    notes = Column(Text)
    position = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    deleted_at = Column(DateTime(timezone=True))

    orders = relationship("VendorOrder", back_populates="client")
    notes_history = relationship("ClientNote", back_populates="client")
    backlinks = relationship("Backlink", back_populates="client")


class ClientNote(WorkspaceOwned, Base):
    __tablename__ = "client_notes"
    __table_args__ = (Index("ix_client_notes_client_time", "client_id", "note_date"),)

    id = Column(String(36), primary_key=True)
    client_id = Column(String(36), ForeignKey("clients.id", ondelete="SET NULL"))
    client_label = Column(String(160))
    channel = Column(String(80), nullable=False)
    note_date = Column(Date)
    details = Column(Text, nullable=False)
    position = Column(Integer, nullable=False, default=0)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    deleted_at = Column(DateTime(timezone=True))

    client = relationship("Client", back_populates="notes_history")


class TeamMember(WorkspaceOwned, Base):
    __tablename__ = "team_members"
    __table_args__ = (
        Index("ix_team_members_email", "email"),
        Index("ix_team_members_deleted_at", "deleted_at"),
    )

    id = Column(String(36), primary_key=True)
    name = Column(String(160), nullable=False)
    email = Column(String(254))
    niches = Column(Text)
    countries = Column(Text)
    daily_target = Column(Integer)
    emails_sent_today = Column(Integer, nullable=False, default=0)
    followups_today = Column(Integer, nullable=False, default=0)
    websites_researched_today = Column(Integer, nullable=False, default=0)
    position = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    deleted_at = Column(DateTime(timezone=True))

    tasks = relationship("TeamTask", back_populates="assignee")


class TeamTask(WorkspaceOwned, Base):
    __tablename__ = "team_tasks"
    __table_args__ = (
        Index("ix_team_tasks_assignee_id", "assignee_id"),
        Index("ix_team_tasks_status_deadline", "status", "deadline"),
        Index("ix_team_tasks_deleted_at", "deleted_at"),
    )

    id = Column(String(36), primary_key=True)
    assignee_id = Column(String(36), ForeignKey("team_members.id", ondelete="SET NULL"))
    assignee_label = Column(String(160))
    title = Column(String(500), nullable=False)
    description = Column(Text)
    priority = Column(String(20), nullable=False, default="Medium")
    deadline = Column(Date)
    status = Column(String(20), nullable=False, default="To Do")
    position = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    deleted_at = Column(DateTime(timezone=True))

    assignee = relationship("TeamMember", back_populates="tasks")


class Website(WorkspaceOwned, Base):
    __tablename__ = "websites"
    __table_args__ = (
        Index(
            "uq_websites_domain_active",
            "workspace_id",
            "domain",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_websites_niche_country", "niche", "country"),
        Index("ix_websites_outreach", "outreach"),
        Index("ix_websites_deleted_at", "deleted_at"),
    )

    id = Column(String(36), primary_key=True)
    domain = Column(String(255), nullable=False)
    url = Column(String(1000))
    niche = Column(String(200))
    country = Column(String(100))
    language = Column(String(100))
    dr = Column(Numeric(5, 2))
    da = Column(Numeric(5, 2))
    traffic = Column(Integer)
    rds = Column(Integer)
    spam = Column(Numeric(5, 2))
    traffic_country = Column(String(100))
    price = Column(Numeric(12, 2))
    gp = Column(String(10))
    ne = Column(String(10))
    sponsored = Column(String(10))
    news = Column(String(10))
    source = Column(String(160))
    researcher = Column(String(160))
    outreach = Column(String(40), nullable=False, default="Not Contacted")
    notes = Column(Text)
    date_added = Column(Date)
    position = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    deleted_at = Column(DateTime(timezone=True))

    contacts = relationship("WebsiteContact", back_populates="website", cascade="all, delete-orphan")


class WebsiteContact(WorkspaceOwned, Base):
    __tablename__ = "website_contacts"
    __table_args__ = (Index("ix_website_contacts_website", "website_id"),)

    id = Column(Integer, primary_key=True)
    website_id = Column(String(36), ForeignKey("websites.id", ondelete="CASCADE"), nullable=False)
    contact_person = Column(String(160))
    email = Column(String(254))
    whatsapp = Column(String(80))
    is_primary = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    website = relationship("Website", back_populates="contacts")


class Backlink(WorkspaceOwned, Base):
    __tablename__ = "backlinks"
    __table_args__ = (
        Index(
            "uq_backlinks_url_active",
            "workspace_id",
            "published_url",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
            sqlite_where=text("deleted_at IS NULL"),
        ),
        Index("ix_backlinks_client_id", "client_id"),
        Index("ix_backlinks_vendor_id", "vendor_id"),
        Index("ix_backlinks_indexing_status", "indexing_status"),
        Index("ix_backlinks_deleted_at", "deleted_at"),
    )

    id = Column(String(36), primary_key=True)
    client_id = Column(String(36), ForeignKey("clients.id", ondelete="SET NULL"))
    vendor_id = Column(String(36), ForeignKey("vendors.id", ondelete="SET NULL"))
    order_id = Column(String(36), ForeignKey("vendor_orders.id", ondelete="SET NULL"))
    client_label = Column(String(160))
    vendor_label = Column(String(160))
    target_website = Column(String(500))
    published_url = Column(String(1000), nullable=False)
    target_url = Column(String(1000))
    anchor_text = Column(String(500))
    publication_date = Column(Date)
    last_checked = Column(Date)
    indexing_status = Column(String(40), nullable=False, default="Pending Publication")
    link_status = Column(String(40), nullable=False, default="Pending Publication")
    notes = Column(Text)
    position = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    deleted_at = Column(DateTime(timezone=True))

    client = relationship("Client", back_populates="backlinks")
    vendor = relationship("Vendor")
    order = relationship("VendorOrder")
    checks = relationship("IndexingCheck", back_populates="backlink", cascade="all, delete-orphan")


class IndexingCheck(WorkspaceOwned, Base):
    __tablename__ = "indexing_checks"
    __table_args__ = (Index("ix_indexing_checks_backlink_time", "backlink_id", "checked_at"),)

    id = Column(Integer, primary_key=True)
    backlink_id = Column(String(36), ForeignKey("backlinks.id", ondelete="CASCADE"), nullable=False)
    source = Column(String(160), nullable=False)
    checked_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    status = Column(String(40), nullable=False)
    details = Column(Text)

    backlink = relationship("Backlink", back_populates="checks")


class OAuthState(WorkspaceOwned, Base):
    __tablename__ = "oauth_states"

    state_hash = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    code_verifier_encrypted = Column(Text, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class EmailAccount(WorkspaceOwned, Base):
    __tablename__ = "email_accounts"
    __table_args__ = (
        Index("uq_email_accounts_owner_email_active", "owner_id", "account_email", unique=True, postgresql_where=text("deleted_at IS NULL"), sqlite_where=text("deleted_at IS NULL")),
        Index("ix_email_accounts_deleted_at", "deleted_at"),
    )

    id = Column(String(36), primary_key=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    account_email = Column(String(254), nullable=False)
    encrypted_credentials = Column(Text, nullable=False)
    scopes = Column(JsonType, nullable=False, default=list)
    status = Column(String(30), nullable=False, default="Connected")
    last_synced_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)
    deleted_at = Column(DateTime(timezone=True))

    threads = relationship("EmailThread", back_populates="account", cascade="all, delete-orphan")
    messages = relationship("EmailMessage", back_populates="account", cascade="all, delete-orphan")


class EmailThread(WorkspaceOwned, Base):
    __tablename__ = "email_threads"
    __table_args__ = (
        Index("uq_email_threads_account_gmail_id", "account_id", "gmail_thread_id", unique=True),
        Index("ix_email_threads_client_time", "client_id", "last_message_at"),
        Index("ix_email_threads_vendor_time", "vendor_id", "last_message_at"),
    )

    id = Column(String(36), primary_key=True)
    account_id = Column(String(36), ForeignKey("email_accounts.id", ondelete="CASCADE"), nullable=False)
    gmail_thread_id = Column(String(128), nullable=False)
    subject = Column(String(1000))
    participants = Column(JsonType, nullable=False, default=list)
    message_count = Column(Integer, nullable=False, default=0)
    last_message_at = Column(DateTime(timezone=True))
    client_id = Column(String(36), ForeignKey("clients.id", ondelete="SET NULL"))
    vendor_id = Column(String(36), ForeignKey("vendors.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    account = relationship("EmailAccount", back_populates="threads")
    messages = relationship("EmailMessage", back_populates="thread", cascade="all, delete-orphan")


class EmailMessage(WorkspaceOwned, Base):
    __tablename__ = "email_messages"
    __table_args__ = (
        Index("uq_email_messages_account_gmail_id", "account_id", "gmail_message_id", unique=True),
        Index("ix_email_messages_thread_date", "thread_id", "sent_at"),
        Index("ix_email_messages_client_date", "client_id", "sent_at"),
        Index("ix_email_messages_vendor_date", "vendor_id", "sent_at"),
    )

    id = Column(String(36), primary_key=True)
    account_id = Column(String(36), ForeignKey("email_accounts.id", ondelete="CASCADE"), nullable=False)
    thread_id = Column(String(36), ForeignKey("email_threads.id", ondelete="CASCADE"), nullable=False)
    gmail_message_id = Column(String(128), nullable=False)
    gmail_thread_id = Column(String(128), nullable=False)
    reply_classification = Column(String(40))
    sender = Column(String(1000))
    recipients = Column(JsonType, nullable=False, default=list)
    cc_recipients = Column(JsonType, nullable=False, default=list)
    subject = Column(String(1000))
    body_text = Column(Text, nullable=False, default="")
    sent_at = Column(DateTime(timezone=True), nullable=False)
    labels = Column(JsonType, nullable=False, default=list)
    attachments = Column(JsonType, nullable=False, default=list)
    client_id = Column(String(36), ForeignKey("clients.id", ondelete="SET NULL"))
    vendor_id = Column(String(36), ForeignKey("vendors.id", ondelete="SET NULL"))
    synced_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)

    account = relationship("EmailAccount", back_populates="messages")
    thread = relationship("EmailThread", back_populates="messages")


class OutreachCampaign(WorkspaceOwned, Base):
    __tablename__ = "outreach_campaigns"
    __table_args__ = (
        Index("ix_outreach_campaigns_status", "status"),
        Index("ix_outreach_campaigns_created_at", "created_at"),
    )

    id = Column(String(36), primary_key=True)
    name = Column(String(200), nullable=False)
    subject_template = Column(String(500), nullable=False, default="")
    body_template = Column(Text, nullable=False, default="")
    account_id = Column(String(36), ForeignKey("email_accounts.id", ondelete="SET NULL"))
    assigned_member = Column(String(160))
    status = Column(String(30), nullable=False, default="Draft")
    sending_enabled = Column(Boolean, nullable=False, default=False)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class OutreachRecord(WorkspaceOwned, Base):
    __tablename__ = "outreach_records"
    __table_args__ = (
        Index("ix_outreach_records_campaign", "campaign_id"),
        Index("ix_outreach_records_client", "client_id"),
        Index("ix_outreach_records_status", "status"),
    )

    id = Column(String(36), primary_key=True)
    campaign_id = Column(String(36), ForeignKey("outreach_campaigns.id", ondelete="CASCADE"), nullable=False)
    client_id = Column(String(36), ForeignKey("clients.id", ondelete="SET NULL"))
    email = Column(String(254), nullable=False)
    stage = Column(String(40), nullable=False, default="Initial Email")
    status = Column(String(30), nullable=False, default="Pending")
    scheduled_at = Column(DateTime(timezone=True))
    sent_at = Column(DateTime(timezone=True))
    gmail_message_id = Column(String(128))
    error = Column(Text)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class FollowUp(WorkspaceOwned, Base):
    __tablename__ = "follow_ups"

    id = Column(String(36), primary_key=True)
    client_id = Column(String(36), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False)
    campaign_id = Column(String(36), ForeignKey("outreach_campaigns.id", ondelete="SET NULL"))
    stage = Column(String(40), nullable=False)
    scheduled_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(30), nullable=False, default="Scheduled")
    completed_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Notification(WorkspaceOwned, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_read", "user_id", "is_read"),
        Index("ix_notifications_created_at", "created_at"),
    )

    id = Column(String(36), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    type = Column(String(40), nullable=False)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    link = Column(String(500))
    is_read = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Payment(WorkspaceOwned, Base):
    __tablename__ = "payments"
    __table_args__ = (
        Index("ix_payments_kind_status", "kind", "status"),
        Index("ix_payments_payment_date", "payment_date"),
    )

    id = Column(String(36), primary_key=True)
    kind = Column(String(30), nullable=False)
    party = Column(String(160), nullable=False)
    vendor_id = Column(String(36), ForeignKey("vendors.id", ondelete="SET NULL"))
    client_id = Column(String(36), ForeignKey("clients.id", ondelete="SET NULL"))
    order_id = Column(String(36), ForeignKey("vendor_orders.id", ondelete="SET NULL"))
    invoice_number = Column(String(100))
    amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(10), nullable=False, default="USD")
    payment_date = Column(Date)
    method = Column(String(100))
    status = Column(String(30), nullable=False, default="Unpaid")
    notes = Column(Text)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class GoogleSheetIntegration(WorkspaceOwned, Base):
    __tablename__ = "google_sheet_integrations"

    id = Column(String(36), primary_key=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    account_email = Column(String(254), nullable=False)
    encrypted_credentials = Column(Text, nullable=False)
    spreadsheet_id = Column(String(255))
    worksheet_name = Column(String(255))
    status = Column(String(30), nullable=False, default="Connected")
    last_synced_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now)


class SyncLog(WorkspaceOwned, Base):
    __tablename__ = "sync_logs"

    id = Column(String(36), primary_key=True)
    integration_id = Column(String(36), ForeignKey("google_sheet_integrations.id", ondelete="CASCADE"), nullable=False)
    direction = Column(String(20), nullable=False)
    collection = Column(String(40), nullable=False)
    records_affected = Column(Integer, nullable=False, default=0)
    status = Column(String(30), nullable=False, default="Pending")
    details = Column(Text)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class ActivityLog(WorkspaceOwned, Base):
    __tablename__ = "activity_logs"

    id = Column(String(36), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    action = Column(String(100), nullable=False)
    entity_type = Column(String(100))
    entity_id = Column(String(100))
    details = Column(JsonType)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class VendorPortalAccount(WorkspaceOwned, Base):
    __tablename__ = "vendor_portal_accounts"

    id = Column(String(36), primary_key=True)
    vendor_id = Column(String(36), ForeignKey("vendors.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class PushSubscription(WorkspaceOwned, Base):
    __tablename__ = "push_subscriptions"
    __table_args__ = (Index("ix_push_subscriptions_user", "user_id"),)

    id = Column(String(36), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    endpoint = Column(Text, nullable=False)
    p256dh = Column(Text, nullable=False)
    auth = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class GmailWatch(WorkspaceOwned, Base):
    __tablename__ = "gmail_watches"

    id = Column(String(36), primary_key=True)
    account_id = Column(String(36), ForeignKey("email_accounts.id", ondelete="CASCADE"), nullable=False)
    topic_name = Column(String(500), nullable=False)
    history_id = Column(String(100))
    expiration = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
