import datetime as dt
import base64
import hashlib
import io
import asyncio
import json
import logging
import os
import re
import secrets
from contextlib import asynccontextmanager
from decimal import Decimal
from email import policy
from email.message import EmailMessage as MimeEmailMessage
from email.parser import BytesParser
from html.parser import HTMLParser
from pathlib import Path
from uuid import uuid4
from urllib import request as urllib_request

from cryptography.fernet import Fernet, InvalidToken
from fastapi import Body, Depends, FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.cors import CORSMiddleware
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import jwt
from pydantic import ValidationError
from sqlalchemy import event, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, with_loader_criteria

from backend.gbob.database import SessionLocal, engine, get_db
from backend.gbob.models import (
    ActivityLog,
    AppState,
    Backlink,
    Client,
    ClientNote,
    EmailAccount,
    EmailMessage,
    EmailThread,
    FollowUp,
    GoogleSheetIntegration,
    GmailWatch,
    Notification,
    OAuthState,
    OutreachCampaign,
    OutreachRecord,
    Payment,
    PushSubscription,
    SyncLog,
    TeamMember,
    TeamTask,
    User,
    VendorPortalAccount,
    Vendor,
    VendorOrder,
    VendorOrderStatusHistory,
    Website,
    WebsiteContact,
    Workspace,
    WorkspaceOwned,
)
from backend.gbob.schemas import (
    BacklinkInput,
    ClientInput,
    CommunicationInput,
    LoginRequest,
    OrderInput,
    SignupRequest,
    TaskInput,
    TeamMemberInput,
    VendorInput,
    WebsiteInput,
)
from backend.gbob.security import (
    check_login_rate_limit,
    check_signup_rate_limit,
    create_access_token,
    failed_logins,
    get_current_user,
    hash_password,
    record_failed_login,
    verify_password,
)

logger = logging.getLogger("gbob.notifications")

@event.listens_for(Session, "do_orm_execute")
def _scope_workspace_reads(execute_state) -> None:
    workspace_id = execute_state.session.info.get("workspace_id")
    if workspace_id is not None and execute_state.is_select and not (
        execute_state.is_column_load or execute_state.is_relationship_load
    ):
        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(
                WorkspaceOwned,
                lambda model: model.workspace_id == workspace_id,
                include_aliases=True,
            )
        )


def _google_callback_uri(setting: str, path: str, local_uri: str) -> str:
        configured = os.environ.get(setting, "").strip()
        if configured:
            return configured
        base_url = (
            os.environ.get("PUBLIC_BASE_URL", "").strip()
            or os.environ.get("RENDER_EXTERNAL_URL", "").strip()
        ).rstrip("/")
        return base_url + path if base_url else local_uri


@event.listens_for(Session, "before_flush")
def _assign_workspace_to_new_records(session: Session, flush_context, instances) -> None:
    workspace_id = session.info.get("workspace_id")
    for row in session.new:
        if isinstance(row, WorkspaceOwned):
            if workspace_id is not None:
                row.workspace_id = workspace_id
            elif row.workspace_id is None:
                raise RuntimeError("Workspace context is required to save business data")

NORMALIZED_STATE_KEYS = {
    "vendors",
    "orders",
    "clients",
    "websites",
    "backlinks",
    "team",
    "tasks",
}
PHASE2_STATE_KEYS = {"vendors", "orders", "clients", "websites", "backlinks"}
LEGACY_MARKERS = (
    "_phase1_core_migrated",
    "_phase2_crm_migrated",
    "_phase3_team_migrated",
)


async def _automation_loop():
    while True:
        await asyncio.sleep(60)
        try:
            with SessionLocal() as session:
                for workspace_id in session.scalars(select(Workspace.id)).all():
                    session.info["workspace_id"] = workspace_id
                    now = dt.datetime.now(dt.timezone.utc)
                    due = session.scalars(select(FollowUp).where(
                        FollowUp.status == "Scheduled",
                        FollowUp.scheduled_at <= now,
                    ).limit(50)).all()
                    admins = session.scalars(select(User).where(
                        User.role == "admin",
                        User.workspace_id == workspace_id,
                    )).all()
                    for follow_up in due:
                        client = session.get(Client, follow_up.client_id)
                        if client is None:
                            follow_up.status = "Cancelled"
                            continue
                        campaign = session.get(OutreachCampaign, follow_up.campaign_id) if follow_up.campaign_id else None
                        if campaign is not None and campaign.sending_enabled and campaign.status in ("Approved", "Active") and campaign.account_id:
                            account = session.get(EmailAccount, campaign.account_id)
                            if account is not None and account.deleted_at is None:
                                subject = campaign.subject_template.replace("{{name}}", client.name).replace("{{website}}", client.website or "")
                                body = campaign.body_template.replace("{{name}}", client.name).replace("{{website}}", client.website or "")
                                mime_message = MimeEmailMessage()
                                mime_message["To"] = client.email or ""
                                mime_message["From"] = account.account_email
                                mime_message["Subject"] = subject
                                mime_message.set_content(body)
                                raw = base64.urlsafe_b64encode(mime_message.as_bytes()).decode()
                                try:
                                    service = build("gmail", "v1", credentials=_gmail_credentials(account))
                                    service.users().messages().send(userId="me", body={"raw": raw}).execute()
                                except HttpError:
                                    follow_up.status = "Failed"
                                    continue
                                follow_up.status = "Sent"
                                follow_up.completed_at = now
                                for admin in admins:
                                    _notify(session, admin.id, "followup", "Follow-up sent", f"{client.name}: {follow_up.stage}", "/outreach")
                                continue
                        follow_up.status = "Reminder"
                        follow_up.completed_at = now
                        for admin in admins:
                            _notify(session, admin.id, "followup", "Follow-up due", f"{client.name}: {follow_up.stage}", "/clients")
                    session.commit()
        except Exception as error:
            import logging
            logging.getLogger("gbob.automation").exception("Follow-up automation error: %s", error)


@asynccontextmanager
async def lifespan(app: FastAPI):
    with SessionLocal() as session:
        workspace = session.scalar(select(Workspace).order_by(Workspace.id).limit(1))
        if workspace is None:
            workspace = Workspace(name="GBOB workspace")
            session.add(workspace)
            session.flush()
        if not session.scalar(select(User)):
            username = os.environ.get("ADMIN_USERNAME")
            password = os.environ.get("ADMIN_PASSWORD", "")
            if not username or len(password) < 10:
                raise RuntimeError("Set ADMIN_USERNAME and an ADMIN_PASSWORD of 10+ characters in .env")
            session.add(User(
                username=username,
                password_hash=hash_password(password),
                workspace_id=workspace.id,
                role="admin",
            ))
        if session.get(AppState, workspace.id) is None:
            session.add(AppState(id=workspace.id, data={}))
        session.commit()
    task = asyncio.create_task(_automation_loop())
    yield
    task.cancel()


app = FastAPI(title="GBOB Master", lifespan=lifespan)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; script-src 'self' 'unsafe-inline'",
        )
        if request.url.scheme == "https" or os.environ.get("FORCE_HTTPS", "").casefold() == "true":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


app.add_middleware(SecurityHeadersMiddleware)

allowed_origins = [
    origin.strip()
    for origin in os.environ.get("CORS_ALLOWED_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Gbob-Pubsub-Secret"],
)


def require_role(user: User, allowed_roles: tuple[str, ...]) -> None:
    if user.role not in allowed_roles:
        raise HTTPException(status_code=403, detail="Insufficient permissions")


def require_permission(user: User, permission: str) -> None:
    if user.role == "admin":
        return
    if user.role != "team" or permission not in set(user.permissions or []):
        raise HTTPException(status_code=403, detail="Module permission is not assigned")


def _validate_records(data: dict, key: str, schema):
    records = data.get(key, [])
    if not isinstance(records, list):
        raise HTTPException(status_code=422, detail=f"{key} must be a list")
    try:
        return [schema.model_validate(record) for record in records]
    except ValidationError as error:
        raise HTTPException(status_code=422, detail=jsonable_encoder(error.errors())) from error


def _unique_ids(records, collection: str) -> None:
    ids = [str(record.id) for record in records if record.id is not None]
    if len(ids) != len(set(ids)):
        raise HTTPException(status_code=422, detail=f"{collection} contains duplicate IDs")


def _set_vendor_fields(row: Vendor, record: VendorInput, position: int) -> None:
    for field in (
        "name",
        "company",
        "email",
        "whatsapp",
        "country",
        "website",
        "niche",
        "dr",
        "da",
        "traffic",
        "rds",
        "price",
        "niche_edit_price",
        "payment_details",
        "status",
        "notes",
    ):
        setattr(row, field, getattr(record, field))
    row.position = position
    row.deleted_at = None


def _sync_vendors(session: Session, records: list[VendorInput]) -> None:
    _unique_ids(records, "vendors")
    existing = {
        row.id: row
        for row in session.scalars(select(Vendor).where(Vendor.deleted_at.is_(None))).all()
    }
    active_ids: set[str] = set()
    for position, record in enumerate(records):
        vendor_id = str(record.id or uuid4())
        active_ids.add(vendor_id)
        row = session.get(Vendor, vendor_id)
        if row is None:
            row = Vendor(id=vendor_id)
            session.add(row)
        _set_vendor_fields(row, record, position)
    now = dt.datetime.now(dt.timezone.utc)
    for vendor_id, row in existing.items():
        if vendor_id not in active_ids:
            row.deleted_at = now


def _sync_clients(session: Session, records: list[ClientInput]) -> None:
    _unique_ids(records, "clients")
    existing = {
        row.id: row
        for row in session.scalars(select(Client).where(Client.deleted_at.is_(None))).all()
    }
    active_ids: set[str] = set()
    for position, record in enumerate(records):
        client_id = str(record.id or uuid4())
        active_ids.add(client_id)
        row = session.get(Client, client_id)
        if row is None:
            row = Client(id=client_id)
            session.add(row)
        row.name = record.name
        row.company = record.company
        row.email = record.email
        row.website = record.website
        row.country = record.country
        row.niche = record.niche
        row.contact_person = record.contact_person
        row.assigned_member = record.member
        row.lead_source = record.source
        row.status = record.status
        row.outreach_stage = record.stage
        row.services = record.services
        row.budget = record.budget
        row.last_contact = record.last
        row.next_follow_up = record.next
        row.notes = record.notes
        row.position = position
        row.deleted_at = None
    now = dt.datetime.now(dt.timezone.utc)
    for client_id, row in existing.items():
        if client_id not in active_ids:
            row.deleted_at = now


def _sync_websites(session: Session, records: list[WebsiteInput]) -> None:
    _unique_ids(records, "websites")
    domains = [record.domain for record in records]
    if len(domains) != len(set(domains)):
        raise HTTPException(status_code=422, detail="websites contains duplicate domains")

    existing = {
        row.id: row
        for row in session.scalars(select(Website).where(Website.deleted_at.is_(None))).all()
    }
    active_ids: set[str] = set()
    for position, record in enumerate(records):
        website_id = str(record.id or uuid4())
        active_ids.add(website_id)
        row = session.get(Website, website_id)
        if row is None:
            row = Website(id=website_id)
            session.add(row)
        row.domain = record.domain
        row.url = record.url
        row.niche = record.niche
        row.country = record.country
        row.language = record.language
        row.dr = record.dr
        row.da = record.da
        row.traffic = record.traffic
        row.rds = record.rds
        row.spam = record.spam
        row.traffic_country = record.traffic_country
        row.price = record.price
        row.gp = record.gp
        row.ne = record.ne
        row.sponsored = record.sponsored
        row.news = record.news
        row.source = record.source
        row.researcher = record.researcher
        row.outreach = record.outreach
        row.notes = record.notes
        row.date_added = record.date_added
        row.position = position
        row.deleted_at = None

        primary_contact = next((contact for contact in row.contacts if contact.is_primary), None)
        if any((record.contact_person, record.email, record.whatsapp)):
            if primary_contact is None:
                primary_contact = WebsiteContact(website_id=website_id, is_primary=True)
                session.add(primary_contact)
            primary_contact.contact_person = record.contact_person
            primary_contact.email = record.email
            primary_contact.whatsapp = record.whatsapp
        elif primary_contact is not None:
            session.delete(primary_contact)

    now = dt.datetime.now(dt.timezone.utc)
    for website_id, row in existing.items():
        if website_id not in active_ids:
            row.deleted_at = now


def _sync_orders(session: Session, records: list[OrderInput], actor: User | None) -> None:
    _unique_ids(records, "orders")
    vendors = session.scalars(select(Vendor)).all()
    vendors_by_id = {vendor.id: vendor for vendor in vendors}
    vendors_by_name: dict[str, list[Vendor]] = {}
    for vendor in vendors:
        if vendor.deleted_at is None:
            vendors_by_name.setdefault(vendor.name.casefold(), []).append(vendor)

    clients = session.scalars(select(Client)).all()
    clients_by_id = {client.id: client for client in clients}
    clients_by_name: dict[str, list[Client]] = {}
    for client in clients:
        if client.deleted_at is None:
            clients_by_name.setdefault(client.name.casefold(), []).append(client)

    existing = {
        row.id: row
        for row in session.scalars(select(VendorOrder).where(VendorOrder.deleted_at.is_(None))).all()
    }
    active_ids: set[str] = set()
    for position, record in enumerate(records):
        order_id = str(record.id or uuid4())
        active_ids.add(order_id)
        row = session.get(VendorOrder, order_id)
        is_new = row is None
        if is_new:
            row = VendorOrder(id=order_id)
            session.add(row)

        old_status = None if is_new else row.status
        if record.vendor_id:
            vendor = vendors_by_id.get(str(record.vendor_id))
            if vendor is None:
                raise HTTPException(status_code=422, detail="Order references an unknown vendor")
        elif record.vendor:
            matches = vendors_by_name.get(record.vendor.casefold(), [])
            if len(matches) > 1:
                raise HTTPException(
                    status_code=422,
                    detail=f"Vendor name '{record.vendor}' is ambiguous; select a specific vendor",
                )
            vendor = matches[0] if matches else None
        else:
            vendor = None

        if record.client_id:
            client = clients_by_id.get(str(record.client_id))
            if client is None:
                raise HTTPException(status_code=422, detail="Order references an unknown client")
        else:
            matches = clients_by_name.get(record.client.casefold(), [])
            if len(matches) > 1:
                raise HTTPException(
                    status_code=422,
                    detail=f"Client name '{record.client}' is ambiguous; select a specific client",
                )
            client = matches[0] if matches else None

        row.client_id = client.id if client else None
        row.vendor_id = vendor.id if vendor else None
        row.vendor_label = record.vendor or (vendor.name if vendor else None)
        row.client_name = client.name if client else record.client
        row.site = record.site
        row.url = record.url
        row.niche = record.niche
        row.country = record.country
        row.dr = record.dr
        row.da = record.da
        row.traffic = record.traffic
        row.target = record.target
        row.anchor = record.anchor
        row.title = record.title
        row.article_document = record.article_document
        row.article_requirements = record.article_requirements
        row.order_date = record.date
        row.deadline = record.deadline
        row.submitted_date = record.submitted_date
        row.publication_date = record.publication_date
        row.live = record.live
        row.delivered = record.delivered
        row.price = record.price
        row.cost = record.cost
        row.profit_margin = (
            record.price - record.cost
            if record.price is not None and record.cost is not None
            else None
        )
        row.payment_status = record.pay
        row.status = record.status
        row.notes = record.notes
        row.position = position
        row.deleted_at = None

        if old_status != row.status:
            session.add(
                VendorOrderStatusHistory(
                    order_id=order_id,
                    old_status=old_status,
                    new_status=row.status,
                    changed_by=actor.id if actor else None,
                )
            )
            if not is_new and row.status in ("Article Submitted", "Live Link Received"):
                for admin in session.scalars(select(User).where(User.role == "admin", User.active.is_(True))).all():
                    _notify(
                        session,
                        admin.id,
                        "order",
                        "Article or live link update",
                        f"{row.vendor_label or 'Vendor'} updated {row.site}: {row.status}",
                        "/orders",
                    )
        if is_new and row.vendor_id:
            portal_account = session.scalar(
                select(VendorPortalAccount).where(VendorPortalAccount.vendor_id == row.vendor_id)
            )
            if portal_account is not None:
                _notify(
                    session,
                    portal_account.user_id,
                    "order",
                    "New order assigned",
                    f"{row.client_name} assigned {row.site} for delivery",
                    "/",
                )

    now = dt.datetime.now(dt.timezone.utc)
    for order_id, row in existing.items():
        if order_id not in active_ids:
            row.deleted_at = now


def _sync_backlinks(session: Session, records: list[BacklinkInput]) -> None:
    _unique_ids(records, "backlinks")
    clients = session.scalars(select(Client)).all()
    vendors = session.scalars(select(Vendor)).all()
    orders = session.scalars(select(VendorOrder)).all()
    clients_by_id = {row.id: row for row in clients}
    vendors_by_id = {row.id: row for row in vendors}
    orders_by_id = {row.id: row for row in orders}
    clients_by_name: dict[str, list[Client]] = {}
    vendors_by_name: dict[str, list[Vendor]] = {}
    orders_by_live_url: dict[str, list[VendorOrder]] = {}
    for row in clients:
        if row.deleted_at is None:
            clients_by_name.setdefault(row.name.casefold(), []).append(row)
    for row in vendors:
        if row.deleted_at is None:
            vendors_by_name.setdefault(row.name.casefold(), []).append(row)
    for row in orders:
        if row.deleted_at is None and row.live:
            orders_by_live_url.setdefault(row.live.casefold(), []).append(row)

    published_urls = [record.url.casefold() for record in records]
    if len(published_urls) != len(set(published_urls)):
        raise HTTPException(status_code=422, detail="backlinks contains duplicate published URLs")

    existing = {
        row.id: row
        for row in session.scalars(select(Backlink).where(Backlink.deleted_at.is_(None))).all()
    }
    active_ids: set[str] = set()
    for position, record in enumerate(records):
        backlink_id = str(record.id or uuid4())
        active_ids.add(backlink_id)
        row = session.get(Backlink, backlink_id)
        if row is None:
            row = Backlink(id=backlink_id)
            session.add(row)

        client = clients_by_id.get(str(record.client_id)) if record.client_id else None
        if record.client_id and client is None:
            raise HTTPException(status_code=422, detail="Backlink references an unknown client")
        if client is None and record.client:
            matches = clients_by_name.get(record.client.casefold(), [])
            if len(matches) > 1:
                raise HTTPException(status_code=422, detail="Backlink client name is ambiguous")
            client = matches[0] if matches else None

        vendor = vendors_by_id.get(str(record.vendor_id)) if record.vendor_id else None
        if record.vendor_id and vendor is None:
            raise HTTPException(status_code=422, detail="Backlink references an unknown vendor")
        if vendor is None and record.vendor:
            matches = vendors_by_name.get(record.vendor.casefold(), [])
            if len(matches) > 1:
                raise HTTPException(status_code=422, detail="Backlink vendor name is ambiguous")
            vendor = matches[0] if matches else None

        order = orders_by_id.get(str(record.order_id)) if record.order_id else None
        if record.order_id and order is None:
            raise HTTPException(status_code=422, detail="Backlink references an unknown order")
        if order is None:
            matches = orders_by_live_url.get(record.url.casefold(), [])
            if len(matches) == 1:
                order = matches[0]

        row.client_id = client.id if client else None
        row.vendor_id = vendor.id if vendor else None
        row.order_id = order.id if order else None
        row.client_label = record.client or (client.name if client else None)
        row.vendor_label = record.vendor or (vendor.name if vendor else None)
        row.target_website = record.site or (order.site if order else None)
        row.published_url = record.url
        row.target_url = record.target
        row.anchor_text = record.anchor
        row.publication_date = record.pub
        row.last_checked = record.checked
        row.indexing_status = record.status
        row.link_status = record.link_status
        row.notes = record.notes
        row.position = position
        row.deleted_at = None

    now = dt.datetime.now(dt.timezone.utc)
    for backlink_id, row in existing.items():
        if backlink_id not in active_ids:
            row.deleted_at = now


def _sync_client_notes(
    session: Session,
    records: list[CommunicationInput],
    actor: User | None,
) -> None:
    client_notes = [record for record in records if record.type == "Client"]
    _unique_ids(client_notes, "client communications")
    clients = session.scalars(select(Client).where(Client.deleted_at.is_(None))).all()
    clients_by_name: dict[str, list[Client]] = {}
    for client in clients:
        clients_by_name.setdefault(client.name.casefold(), []).append(client)

    existing = {
        row.id: row
        for row in session.scalars(select(ClientNote).where(ClientNote.deleted_at.is_(None))).all()
    }
    active_ids: set[str] = set()
    for position, record in enumerate(client_notes):
        note_id = str(record.id or uuid4())
        active_ids.add(note_id)
        row = session.get(ClientNote, note_id)
        if row is None:
            row = ClientNote(id=note_id)
            session.add(row)
        matches = clients_by_name.get(record.party.casefold(), [])
        if len(matches) > 1:
            raise HTTPException(status_code=422, detail="Client communication party is ambiguous")
        client = matches[0] if matches else None
        row.client_id = client.id if client else None
        row.client_label = client.name if client else record.party
        row.channel = record.channel
        row.note_date = record.date
        row.details = record.note
        row.position = position
        row.created_by = actor.id if actor else None
        row.deleted_at = None

    now = dt.datetime.now(dt.timezone.utc)
    for note_id, row in existing.items():
        if note_id not in active_ids:
            row.deleted_at = now


def _sync_team_members(session: Session, records: list[TeamMemberInput]) -> None:
    _unique_ids(records, "team")
    existing = {
        row.id: row
        for row in session.scalars(select(TeamMember).where(TeamMember.deleted_at.is_(None))).all()
    }
    active_ids: set[str] = set()
    for position, record in enumerate(records):
        member_id = str(record.id or uuid4())
        active_ids.add(member_id)
        row = session.get(TeamMember, member_id)
        if row is None:
            row = TeamMember(id=member_id)
            session.add(row)
        row.name = record.name
        row.email = record.email
        row.niches = record.niches
        row.countries = record.countries
        row.daily_target = record.target
        row.emails_sent_today = record.sent
        row.followups_today = record.fups
        row.websites_researched_today = record.sites
        row.position = position
        row.deleted_at = None
    now = dt.datetime.now(dt.timezone.utc)
    for member_id, row in existing.items():
        if member_id not in active_ids:
            row.deleted_at = now


def _sync_tasks(session: Session, records: list[TaskInput]) -> None:
    _unique_ids(records, "tasks")
    members = session.scalars(select(TeamMember)).all()
    members_by_id = {member.id: member for member in members}
    members_by_name: dict[str, list[TeamMember]] = {}
    for member in members:
        if member.deleted_at is None:
            members_by_name.setdefault(member.name.casefold(), []).append(member)

    existing = {
        row.id: row
        for row in session.scalars(select(TeamTask).where(TeamTask.deleted_at.is_(None))).all()
    }
    active_ids: set[str] = set()
    for position, record in enumerate(records):
        task_id = str(record.id or uuid4())
        active_ids.add(task_id)
        row = session.get(TeamTask, task_id)
        if row is None:
            row = TeamTask(id=task_id)
            session.add(row)
        if record.member_id:
            member = members_by_id.get(str(record.member_id))
            if member is None:
                raise HTTPException(status_code=422, detail="Task references an unknown team member")
        else:
            matches = members_by_name.get(record.member.casefold(), []) if record.member else []
            if len(matches) > 1:
                raise HTTPException(
                    status_code=422,
                    detail=f"Team member name '{record.member}' is ambiguous; select a specific member",
                )
            member = matches[0] if matches else None
        row.assignee_id = member.id if member else None
        row.assignee_label = record.member or (member.name if member else None)
        row.title = record.title
        row.description = record.desc
        row.priority = record.priority
        row.deadline = record.deadline
        row.status = record.status
        row.position = position
        row.deleted_at = None
    now = dt.datetime.now(dt.timezone.utc)
    for task_id, row in existing.items():
        if task_id not in active_ids:
            row.deleted_at = now


def _number(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def _vendor_state(row: Vendor) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "company": row.company,
        "email": row.email,
        "whatsapp": row.whatsapp,
        "country": row.country,
        "website": row.website,
        "niche": row.niche,
        "dr": _number(row.dr),
        "da": _number(row.da),
        "traffic": row.traffic,
        "rds": row.rds,
        "price": _number(row.price),
        "niche_edit_price": _number(row.niche_edit_price),
        "payment_details": row.payment_details,
        "status": row.status,
        "notes": row.notes,
    }


def _order_state(row: VendorOrder) -> dict:
    history = [
        f"{item.changed_at.date().isoformat()} – {item.new_status}"
        for item in row.status_history
    ]
    return {
        "id": row.id,
        "client_id": row.client_id,
        "vendor_id": row.vendor_id,
        "client": row.client.name if row.client else row.client_name,
        "vendor": row.vendor.name if row.vendor else row.vendor_label,
        "site": row.site,
        "url": row.url,
        "niche": row.niche,
        "country": row.country,
        "dr": _number(row.dr),
        "da": _number(row.da),
        "traffic": row.traffic,
        "target": row.target,
        "anchor": row.anchor,
        "title": row.title,
        "article_document": row.article_document,
        "article_requirements": row.article_requirements,
        "date": row.order_date.isoformat() if row.order_date else None,
        "deadline": row.deadline.isoformat() if row.deadline else None,
        "submitted_date": row.submitted_date.isoformat() if row.submitted_date else None,
        "publication_date": row.publication_date.isoformat() if row.publication_date else None,
        "live": row.live,
        "delivered": row.delivered.isoformat() if row.delivered else None,
        "price": _number(row.price),
        "cost": _number(row.cost),
        "profit_margin": _number(row.profit_margin),
        "pay": row.payment_status,
        "status": row.status,
        "notes": row.notes,
        "hist": history,
    }


def _client_state(row: Client) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "company": row.company,
        "email": row.email,
        "website": row.website,
        "country": row.country,
        "niche": row.niche,
        "contact_person": row.contact_person,
        "member": row.assigned_member,
        "source": row.lead_source,
        "status": row.status,
        "stage": row.outreach_stage,
        "services": row.services,
        "budget": _number(row.budget),
        "last": row.last_contact.isoformat() if row.last_contact else None,
        "next": row.next_follow_up.isoformat() if row.next_follow_up else None,
        "notes": row.notes,
    }


def _website_state(row: Website) -> dict:
    primary = next((contact for contact in row.contacts if contact.is_primary), None)
    return {
        "id": row.id,
        "domain": row.domain,
        "url": row.url,
        "niche": row.niche,
        "country": row.country,
        "language": row.language,
        "dr": _number(row.dr),
        "da": _number(row.da),
        "traffic": row.traffic,
        "rds": row.rds,
        "spam": _number(row.spam),
        "traffic_country": row.traffic_country,
        "contact_person": primary.contact_person if primary else None,
        "email": primary.email if primary else None,
        "whatsapp": primary.whatsapp if primary else None,
        "price": _number(row.price),
        "gp": row.gp,
        "ne": row.ne,
        "sponsored": row.sponsored,
        "news": row.news,
        "source": row.source,
        "researcher": row.researcher,
        "outreach": row.outreach,
        "notes": row.notes,
        "date_added": row.date_added.isoformat() if row.date_added else None,
    }


def _backlink_state(row: Backlink) -> dict:
    return {
        "id": row.id,
        "client_id": row.client_id,
        "vendor_id": row.vendor_id,
        "order_id": row.order_id,
        "client": row.client.name if row.client else row.client_label,
        "vendor": row.vendor.name if row.vendor else row.vendor_label,
        "site": row.target_website,
        "url": row.published_url,
        "target": row.target_url,
        "anchor": row.anchor_text,
        "pub": row.publication_date.isoformat() if row.publication_date else None,
        "checked": row.last_checked.isoformat() if row.last_checked else None,
        "status": row.indexing_status,
        "link_status": row.link_status,
        "notes": row.notes,
    }


def _client_note_state(row: ClientNote) -> dict:
    return {
        "id": row.id,
        "party": row.client.name if row.client else row.client_label,
        "type": "Client",
        "channel": row.channel,
        "date": row.note_date.isoformat() if row.note_date else None,
        "note": row.details,
    }


def _team_member_state(row: TeamMember) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "email": row.email,
        "niches": row.niches,
        "countries": row.countries,
        "target": row.daily_target,
        "sent": row.emails_sent_today,
        "fups": row.followups_today,
        "sites": row.websites_researched_today,
    }


def _task_state(row: TeamTask) -> dict:
    return {
        "id": row.id,
        "member_id": row.assignee_id,
        "member": row.assignee.name if row.assignee else row.assignee_label,
        "title": row.title,
        "desc": row.description,
        "priority": row.priority,
        "deadline": row.deadline.isoformat() if row.deadline else None,
        "status": row.status,
    }


def _state_response(session: Session, other_state: dict) -> dict:
    state = {
        key: value
        for key, value in other_state.items()
        if key not in NORMALIZED_STATE_KEYS and key not in LEGACY_MARKERS
    }
    state["vendors"] = [
        _vendor_state(row)
        for row in session.scalars(
            select(Vendor)
            .where(Vendor.deleted_at.is_(None))
            .order_by(Vendor.position, Vendor.created_at)
        ).all()
    ]
    state["orders"] = [
        _order_state(row)
        for row in session.scalars(
            select(VendorOrder)
            .where(VendorOrder.deleted_at.is_(None))
            .order_by(VendorOrder.position, VendorOrder.created_at)
        ).all()
    ]
    state["clients"] = [
        _client_state(row)
        for row in session.scalars(
            select(Client)
            .where(Client.deleted_at.is_(None))
            .order_by(Client.position, Client.created_at)
        ).all()
    ]
    state["websites"] = [
        _website_state(row)
        for row in session.scalars(
            select(Website)
            .where(Website.deleted_at.is_(None))
            .order_by(Website.position, Website.created_at)
        ).all()
    ]
    state["backlinks"] = [
        _backlink_state(row)
        for row in session.scalars(
            select(Backlink)
            .where(Backlink.deleted_at.is_(None))
            .order_by(Backlink.position, Backlink.created_at)
        ).all()
    ]
    state["team"] = [
        _team_member_state(row)
        for row in session.scalars(
            select(TeamMember)
            .where(TeamMember.deleted_at.is_(None))
            .order_by(TeamMember.position, TeamMember.created_at)
        ).all()
    ]
    state["tasks"] = [
        _task_state(row)
        for row in session.scalars(
            select(TeamTask)
            .where(TeamTask.deleted_at.is_(None))
            .order_by(TeamTask.position, TeamTask.created_at)
        ).all()
    ]
    vendor_comms = state.get("comms", [])
    client_notes = [
        _client_note_state(row)
        for row in session.scalars(
            select(ClientNote)
            .where(ClientNote.deleted_at.is_(None))
            .order_by(ClientNote.position, ClientNote.created_at)
        ).all()
    ]
    if vendor_comms or client_notes:
        state["comms"] = vendor_comms + client_notes
    return state


@app.get("/api/health")
def health():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"ok": True}


@app.post("/api/login")
def login(body: LoginRequest, request: Request, session: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    check_login_rate_limit(ip)
    user = session.scalar(select(User).where(func.lower(User.username) == body.username.strip().casefold()))
    if not user or not user.active or not verify_password(body.password, user.password_hash):
        record_failed_login(ip)
        raise HTTPException(status_code=401, detail="Wrong username or password")
    failed_logins.pop(ip, None)
    return {"token": create_access_token(user)}


@app.post("/api/register", status_code=201)
def register(body: SignupRequest, request: Request, session: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    check_signup_rate_limit(ip)
    username = body.username.strip().casefold()
    existing = session.scalar(select(User).where(func.lower(User.username) == username))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Username already exists")

    workspace = Workspace(name=f"{username}'s workspace")
    session.add(workspace)
    session.flush()
    session.info["workspace_id"] = workspace.id
    user = User(
        username=username,
        password_hash=hash_password(body.password),
        workspace_id=workspace.id,
        role="admin",
        active=True,
    )
    session.add(user)
    session.add(AppState(id=workspace.id, data={}))
    try:
        session.flush()
        _activity(session, user, "user.registered", "workspace", str(workspace.id))
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail="Username already exists") from error
    return {"token": create_access_token(user), "username": user.username}


@app.post("/api/logout")
def logout(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    _activity(session, user, "user.logout")
    session.commit()
    return {"logged_out": True}


@app.get("/api/state")
def get_state(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    require_role(user, ("admin", "team"))
    if user.role == "team":
        allowed = set(user.permissions or [])
        # Team accounts receive only explicitly assigned modules.
        if "dashboard" not in allowed:
            allowed.add("dashboard")
    row = session.get(AppState, user.workspace_id)
    other_state = dict(row.data) if row and row.data else {}

    if row and not other_state.get("_phase2_crm_migrated"):
        if "vendors" in other_state:
            _sync_vendors(session, _validate_records(other_state, "vendors", VendorInput))
        if "clients" in other_state:
            _sync_clients(session, _validate_records(other_state, "clients", ClientInput))
        if "websites" in other_state:
            _sync_websites(session, _validate_records(other_state, "websites", WebsiteInput))
        session.flush()
        if "orders" in other_state:
            _sync_orders(session, _validate_records(other_state, "orders", OrderInput), None)
        if "backlinks" in other_state:
            _sync_backlinks(session, _validate_records(other_state, "backlinks", BacklinkInput))
        if "comms" in other_state:
            communications = _validate_records(other_state, "comms", CommunicationInput)
            _sync_client_notes(session, communications, None)
            other_state["comms"] = [
                communication.model_dump(mode="json")
                for communication in communications
                if communication.type == "Vendor"
            ]
        other_state = {
            key: value
            for key, value in other_state.items()
            if key not in PHASE2_STATE_KEYS and key not in LEGACY_MARKERS
        }
        other_state["_phase2_crm_migrated"] = True
        row.data = other_state
        session.commit()

    if row and not other_state.get("_phase3_team_migrated"):
        if "team" in other_state:
            _sync_team_members(session, _validate_records(other_state, "team", TeamMemberInput))
            session.flush()
        if "tasks" in other_state:
            _sync_tasks(session, _validate_records(other_state, "tasks", TaskInput))
        other_state = {
            key: value
            for key, value in other_state.items()
            if key not in NORMALIZED_STATE_KEYS and key not in LEGACY_MARKERS
        }
        other_state["_phase3_team_migrated"] = True
        row.data = other_state
        session.commit()

    state = _state_response(session, other_state)
    if user.role == "team":
        allowed = set(user.permissions or [])
        state = {
            key: value
            for key, value in state.items()
            if key in allowed
        }
    return state


@app.put("/api/state")
def put_state(
    data: dict = Body(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_role(user, ("admin", "team"))
    if user.role == "team":
        allowed = set(user.permissions or [])
        assigned_keys = {"vendors", "orders", "backlinks", "websites", "clients", "team", "tasks", "comms", "outreach", "finance"}
        for key in assigned_keys:
            if key in data and key not in allowed:
                raise HTTPException(status_code=403, detail=f"Permission not assigned for {key}")
    if len(json.dumps(data)) > 5_000_000:
        raise HTTPException(status_code=413, detail="Data too large")

    if "vendors" in data:
        _sync_vendors(session, _validate_records(data, "vendors", VendorInput))
    if "clients" in data:
        _sync_clients(session, _validate_records(data, "clients", ClientInput))
    if "websites" in data:
        _sync_websites(session, _validate_records(data, "websites", WebsiteInput))
    if "team" in data:
        _sync_team_members(session, _validate_records(data, "team", TeamMemberInput))
    if "comms" in data:
        communications = _validate_records(data, "comms", CommunicationInput)
        _sync_client_notes(session, communications, user)
        data["comms"] = [
            communication.model_dump(mode="json")
            for communication in communications
            if communication.type == "Vendor"
        ]
    session.flush()
    if "orders" in data:
        _sync_orders(session, _validate_records(data, "orders", OrderInput), user)
    if "tasks" in data:
        _sync_tasks(session, _validate_records(data, "tasks", TaskInput))
    if "backlinks" in data:
        session.flush()
        _sync_backlinks(session, _validate_records(data, "backlinks", BacklinkInput))

    row = session.get(AppState, user.workspace_id)
    if row is None:
        row = AppState(id=user.workspace_id, data={})
        session.add(row)
    row.data = {
        key: value
        for key, value in data.items()
        if key not in NORMALIZED_STATE_KEYS and key not in LEGACY_MARKERS
    }
    row.data["_phase2_crm_migrated"] = True
    row.data["_phase3_team_migrated"] = True
    _activity(session, user, "state.updated", "app_state", "1", {"keys": sorted(data.keys())})
    session.commit()
    return {"saved": True}


GMAIL_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]


def _oauth_encryption() -> Fernet:
    secret = os.environ.get("SECRET_KEY", "")
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest())
    return Fernet(key)


def _encrypt_secret(value: str) -> str:
    return _oauth_encryption().encrypt(value.encode()).decode()


def _decrypt_secret(value: str) -> str:
    try:
        return _oauth_encryption().decrypt(value.encode()).decode()
    except InvalidToken:
        raise HTTPException(status_code=500, detail="Stored Google credentials could not be decrypted")


def _gmail_config():
    client_id = os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "").strip()
    client_secret = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "").strip()
    redirect_uri = _google_callback_uri(
        "GOOGLE_OAUTH_REDIRECT_URI",
        "/api/gmail/oauth/callback",
        "http://127.0.0.1:8000/api/gmail/oauth/callback",
    )
    if not client_id or not client_secret:
        raise HTTPException(
            status_code=503,
            detail="Configure GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET in .env",
        )
    return {
        "web": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [redirect_uri],
        }
    }, redirect_uri


def _google_oauth_flow(
    client_config: dict,
    scopes: list[str],
    redirect_uri: str,
    code_verifier: str | None = None,
) -> Flow:
    return Flow.from_client_config(
        client_config,
        scopes=scopes,
        redirect_uri=redirect_uri,
        code_verifier=code_verifier,
        autogenerate_code_verifier=code_verifier is None,
    )


def _fetch_google_oauth_token(flow: Flow, code: str, required_scopes: list[str]) -> None:
    requested_scopes = flow.oauth2session.scope
    flow.oauth2session.scope = None
    try:
        flow.fetch_token(code=code)
    finally:
        flow.oauth2session.scope = requested_scopes

    granted_scope = flow.oauth2session.token.get("scope")
    if isinstance(granted_scope, str):
        granted_scopes = set(granted_scope.split())
    elif granted_scope is None:
        granted_scopes = set(required_scopes)
    else:
        granted_scopes = set(granted_scope)
    if not set(required_scopes).issubset(granted_scopes):
        raise HTTPException(status_code=403, detail="Google did not grant all requested permissions")


def _gmail_pubsub_topic_name() -> str:
    topic = os.environ.get("PUBSUB_TOPIC", "").strip() or os.environ.get("GMAIL_PUBSUB_TOPIC", "").strip()
    if not topic:
        return ""
    if topic.startswith("projects/"):
        return topic
    project_id = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip() or os.environ.get("GMAIL_PUBSUB_PROJECT_ID", "").strip()
    if not project_id:
        return ""
    return f"projects/{project_id}/topics/{topic}"


def _gmail_credentials(account: EmailAccount) -> Credentials:
    return Credentials.from_authorized_user_info(
        json.loads(_decrypt_secret(account.encrypted_credentials)),
        scopes=GMAIL_SCOPES,
    )


def _header(headers: list[dict], name: str) -> str:
    wanted = name.casefold()
    for header in headers or []:
        if str(header.get("name", "")).casefold() == wanted:
            return str(header.get("value", ""))
    return ""


def _gmail_notification_message(sender: str, recipients: str, account_email: str, subject: str) -> str:
    return "\n".join((
        f"From: {sender or 'Unknown sender'}",
        f"To: {recipients or '—'}",
        f"Gmail account: {account_email}",
        f"Subject: {subject or '(No subject)'}",
    ))


class _EmailHTMLTextParser(HTMLParser):
    _BLOCK_TAGS = {
        "address", "article", "blockquote", "br", "div", "footer", "h1", "h2",
        "h3", "h4", "h5", "h6", "hr", "li", "p", "section", "table", "tr",
    }

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._ignored_tag = None
        self._ignored_depth = 0

    def handle_starttag(self, tag, attrs):
        if self._ignored_tag:
            if tag == self._ignored_tag:
                self._ignored_depth += 1
            return
        if tag in {"head", "script", "style"}:
            self._ignored_tag = tag
            self._ignored_depth = 1
        elif tag in self._BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self._ignored_tag:
            if tag == self._ignored_tag:
                self._ignored_depth -= 1
                if not self._ignored_depth:
                    self._ignored_tag = None
            return
        if tag in self._BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._ignored_tag:
            self.parts.append(data)


def _clean_email_body(body: str) -> str:
    if not re.search(r"<\s*/?\s*(?:!doctype|html|head|body|style|script|div|p|br|table)\b", body, re.IGNORECASE):
        return body
    parser = _EmailHTMLTextParser()
    parser.feed(body)
    text = "".join(parser.parts)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _message_body(payload: dict) -> str:
    if not payload:
        return ""
    plain_text = []
    html_text = []

    def collect(part):
        mime_type = part.get("mimeType", "").casefold()
        data = part.get("body", {}).get("data")
        if data and mime_type in {"text/plain", "text/html"}:
            decoded = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")
            (plain_text if mime_type == "text/plain" else html_text).append(decoded)
        for child in part.get("parts", []) or []:
            collect(child)

    collect(payload)
    if plain_text:
        return "\n\n".join(plain_text)
    if html_text:
        return _clean_email_body("\n\n".join(html_text))
    return ""


def _match_email_party(session: Session, addresses: list[str]) -> tuple[str | None, str | None]:
    normalized = {
        email.casefold()
        for address in addresses
        for email in re.findall(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", address)
    }
    client_id = None
    vendor_id = None
    if normalized:
        client = session.scalar(select(Client).where(Client.deleted_at.is_(None)))
        for row in session.scalars(select(Client).where(Client.deleted_at.is_(None))).all():
            if row.email and row.email.casefold() in normalized:
                client_id = row.id
                break
        if client_id is None:
            client = None
        for row in session.scalars(select(Vendor).where(Vendor.deleted_at.is_(None))).all():
            if row.email and row.email.casefold() in normalized:
                vendor_id = row.id
                break
    return client_id, vendor_id


@app.get("/api/gmail/status")
def gmail_status(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    require_permission(user, "inbox")
    accounts = session.scalars(
        select(EmailAccount).where(
            EmailAccount.owner_id == user.id,
            EmailAccount.deleted_at.is_(None),
        ).order_by(EmailAccount.account_email)
    ).all()
    return {
        "configured": bool(
            os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "").strip()
            and os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "").strip()
        ),
        "accounts": [
            {
                "id": row.id,
                "email": row.account_email,
                "status": row.status,
                "last_synced_at": row.last_synced_at.isoformat() if row.last_synced_at else None,
            }
            for row in accounts
        ],
    }


@app.get("/api/gmail/oauth/start")
def gmail_oauth_start(token: str, session: Session = Depends(get_db)):
    try:
        claims = jwt.decode(token, os.environ.get("SECRET_KEY", ""), algorithms=["HS256"])
        user_id = claims.get("uid")
        user = session.get(User, user_id)
    except jwt.PyJWTError:
        user = None
    if not user or not user.active:
        raise HTTPException(status_code=401, detail="Not signed in")
    session.info["workspace_id"] = user.workspace_id
    config, redirect_uri = _gmail_config()
    flow = _google_oauth_flow(config, GMAIL_SCOPES, redirect_uri)
    authorization_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    if not flow.code_verifier:
        raise HTTPException(status_code=500, detail="Could not create a secure Google OAuth request")
    session.add(
        OAuthState(
            state_hash=hashlib.sha256(state.encode()).hexdigest(),
            user_id=user.id,
            code_verifier_encrypted=_encrypt_secret(flow.code_verifier),
            expires_at=dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=10),
        )
    )
    session.commit()
    return RedirectResponse(authorization_url)


@app.get("/api/gmail/oauth/callback")
def gmail_oauth_callback(
    request: Request,
    code: str,
    state: str,
    session: Session = Depends(get_db),
):
    state_hash = hashlib.sha256(state.encode()).hexdigest()
    oauth_state = session.get(OAuthState, state_hash)
    if (
        oauth_state is None
        or oauth_state.expires_at < dt.datetime.now(dt.timezone.utc)
    ):
        raise HTTPException(status_code=400, detail="OAuth state is missing or expired")
    session.info["workspace_id"] = oauth_state.workspace_id

    config, redirect_uri = _gmail_config()
    flow = _google_oauth_flow(
        config,
        GMAIL_SCOPES,
        redirect_uri,
        _decrypt_secret(oauth_state.code_verifier_encrypted),
    )
    _fetch_google_oauth_token(flow, code, GMAIL_SCOPES)
    credentials = flow.credentials
    oauth2 = build("oauth2", "v2", credentials=credentials)
    profile = oauth2.userinfo().get().execute()
    email_address = str(profile.get("email", "")).strip()
    if not email_address:
        raise HTTPException(status_code=400, detail="Google did not provide an account email")

    encrypted = _encrypt_secret(json.dumps(credentials_to_dict(credentials)))
    account = session.scalar(
        select(EmailAccount).where(
            EmailAccount.owner_id == oauth_state.user_id,
            EmailAccount.account_email == email_address,
        )
    )
    if account is None:
        account = EmailAccount(
            id=str(uuid4()),
            owner_id=oauth_state.user_id,
            account_email=email_address,
        )
        session.add(account)
    account.encrypted_credentials = encrypted
    account.scopes = GMAIL_SCOPES
    account.status = "Connected"
    account.deleted_at = None
    session.delete(oauth_state)
    session.commit()
    return RedirectResponse("/?gmail=connected")


def credentials_to_dict(credentials: Credentials) -> dict:
    return {
        "token": credentials.token,
        "refresh_token": credentials.refresh_token,
        "token_uri": credentials.token_uri,
        "client_id": credentials.client_id,
        "client_secret": credentials.client_secret,
        "scopes": credentials.scopes,
    }


@app.post("/api/gmail/accounts/{account_id}/disconnect")
def gmail_disconnect(
    account_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    account = session.scalar(
        select(EmailAccount).where(
            EmailAccount.id == account_id,
            EmailAccount.owner_id == user.id,
            EmailAccount.deleted_at.is_(None),
        )
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Gmail account not found")
    account.deleted_at = dt.datetime.now(dt.timezone.utc)
    account.status = "Disconnected"
    session.commit()
    return {"disconnected": True}


@app.get("/api/gmail/threads")
def gmail_threads(
    limit: int = 50,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    limit = max(1, min(limit, 100))
    threads = session.scalars(
        select(EmailThread)
        .join(EmailAccount)
        .where(
            EmailAccount.owner_id == user.id,
            EmailAccount.deleted_at.is_(None),
        )
        .order_by(EmailThread.last_message_at.desc())
        .limit(limit)
    ).all()
    latest_messages = (
        select(
            EmailMessage.thread_id.label("thread_id"),
            EmailMessage.sender.label("sender"),
            EmailMessage.recipients.label("recipients"),
            EmailMessage.cc_recipients.label("cc_recipients"),
            func.substr(EmailMessage.body_text, 1, 240).label("preview"),
            EmailMessage.labels.label("labels"),
            func.row_number().over(
                partition_by=EmailMessage.thread_id,
                order_by=(EmailMessage.sent_at.desc(), EmailMessage.id.desc()),
            ).label("message_rank"),
        )
        .where(EmailMessage.thread_id.in_([thread.id for thread in threads]))
        .subquery()
    ) if threads else None
    latest_by_thread = {}
    if latest_messages is not None:
        latest_rows = session.execute(
            select(
                latest_messages.c.thread_id,
                latest_messages.c.sender,
                latest_messages.c.recipients,
                latest_messages.c.cc_recipients,
                latest_messages.c.preview,
                latest_messages.c.labels,
            ).where(latest_messages.c.message_rank == 1)
        )
        latest_by_thread = {
            row.thread_id: {
                "sender": row.sender,
                "recipients": row.recipients or [],
                "cc_recipients": row.cc_recipients or [],
                "preview": " ".join((row.preview or "").split()),
                "labels": row.labels or [],
            }
            for row in latest_rows
        }
    client_ids = {row.client_id for row in threads if row.client_id}
    vendor_ids = {row.vendor_id for row in threads if row.vendor_id}
    client_names = {
        row.id: row.name
        for row in session.scalars(select(Client).where(Client.id.in_(client_ids))).all()
    } if client_ids else {}
    vendor_names = {
        row.id: row.name
        for row in session.scalars(select(Vendor).where(Vendor.id.in_(vendor_ids))).all()
    } if vendor_ids else {}
    return [
        {
            "id": row.id,
            "gmail_thread_id": row.gmail_thread_id,
            "subject": row.subject,
            "sender": latest_by_thread.get(row.id, {}).get("sender") or "",
            "recipients": latest_by_thread.get(row.id, {}).get("recipients", []),
            "cc_recipients": latest_by_thread.get(row.id, {}).get("cc_recipients", []),
            "account_email": row.account.account_email,
            "direction": (
                "Sent"
                if {"SENT", "Sent"} & set(latest_by_thread.get(row.id, {}).get("labels", []))
                else "Received"
                if {"INBOX", "Incoming"} & set(latest_by_thread.get(row.id, {}).get("labels", []))
                else "Email"
            ),
            "preview": latest_by_thread.get(row.id, {}).get("preview") or "",
            "unread": "UNREAD" in latest_by_thread.get(row.id, {}).get("labels", []),
            "participants": row.participants,
            "party_type": "client" if row.client_id else "vendor" if row.vendor_id else "other",
            "party_name": client_names.get(row.client_id) or vendor_names.get(row.vendor_id),
            "message_count": row.message_count,
            "last_message_at": row.last_message_at.isoformat() if row.last_message_at else None,
        }
        for row in threads
    ]


@app.post("/api/gmail/accounts/{account_id}/sync")
def gmail_sync(
    account_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    account = session.scalar(
        select(EmailAccount).where(
            EmailAccount.id == account_id,
            EmailAccount.owner_id == user.id,
            EmailAccount.deleted_at.is_(None),
        )
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Gmail account not found")
    return _sync_gmail_account(account, user, session)


def _sync_gmail_account(
    account: EmailAccount,
    user: User,
    session: Session,
    thread_ids: list[str] | None = None,
    full_resync: bool = False,
    commit: bool = True,
) -> dict:
    try:
        service = build("gmail", "v1", credentials=_gmail_credentials(account))
        if thread_ids is not None:
            response = {"threads": [{"id": item} for item in dict.fromkeys(thread_ids)]}
        elif full_resync:
            threads = []
            page_token = None
            while True:
                page = service.users().threads().list(
                    userId="me",
                    maxResults=100,
                    pageToken=page_token,
                ).execute()
                threads.extend(page.get("threads", []))
                page_token = page.get("nextPageToken")
                if not page_token:
                    break
            response = {"threads": threads}
        else:
            response = service.users().threads().list(userId="me", maxResults=30).execute()
    except HttpError as error:
        raise HTTPException(status_code=502, detail=f"Google Gmail API error: {error.reason}") from error

    imported = 0
    for item in response.get("threads", []):
        thread_id = item["id"]
        try:
            thread_data = service.users().threads().get(userId="me", id=thread_id, format="full").execute()
        except HttpError as error:
            if thread_ids is not None and getattr(error.resp, "status", None) == 404:
                continue
            raise
        messages = thread_data.get("messages", [])
        if not messages:
            continue
        headers = messages[0].get("payload", {}).get("headers", [])
        subject = _header(headers, "Subject")
        participants = list({
            value
            for message in messages
            for name in ("From", "To", "Cc")
            if (value := _header(message.get("payload", {}).get("headers", []), name))
        })
        last_timestamp = max(int(message.get("internalDate", 0)) for message in messages)
        last_message_at = dt.datetime.fromtimestamp(last_timestamp / 1000, dt.timezone.utc)
        client_id, vendor_id = _match_email_party(session, participants)
        thread = session.scalar(
            select(EmailThread).where(
                EmailThread.account_id == account.id,
                EmailThread.gmail_thread_id == thread_id,
            )
        )
        if thread is None:
            thread = EmailThread(
                id=str(uuid4()),
                account_id=account.id,
                gmail_thread_id=thread_id,
                subject=subject,
                participants=participants,
            )
            session.add(thread)
            session.flush()
        thread.subject = subject
        thread.participants = participants
        thread.message_count = len(messages)
        thread.last_message_at = last_message_at
        thread.client_id = client_id
        thread.vendor_id = vendor_id

        for message in messages:
            message_id = message["id"]
            existing = session.scalar(
                select(EmailMessage).where(
                    EmailMessage.account_id == account.id,
                    EmailMessage.gmail_message_id == message_id,
                )
            )
            if existing is not None:
                continue
            payload = message.get("payload", {})
            headers = payload.get("headers", [])
            sent_at = dt.datetime.fromtimestamp(
                int(message.get("internalDate", 0)) / 1000,
                dt.timezone.utc,
            )
            sender = _header(headers, "From")
            recipients = [value for value in re.split(r"\s*,\s*", _header(headers, "To")) if value]
            cc_recipients = [value for value in re.split(r"\s*,\s*", _header(headers, "Cc")) if value]
            attachment_names = [
                part.get("filename")
                for part in payload.get("parts", []) or []
                if part.get("filename")
            ]
            labels = message.get("labelIds", [])
            classification = "Incoming" if "INBOX" in labels else "Sent"
            if "SPAM" in labels:
                classification = "Spam"
            elif "TRASH" in labels:
                classification = "Trash"
            elif "SENT" in labels:
                classification = "Sent"
            body_text = _message_body(payload)
            reply_classification = classify_reply_ai(body_text) if "INBOX" in labels else None
            session.add(
                EmailMessage(
                    id=str(uuid4()),
                    account_id=account.id,
                    thread_id=thread.id,
                    gmail_message_id=message_id,
                    gmail_thread_id=thread_id,
                    sender=sender,
                    recipients=recipients,
                    cc_recipients=cc_recipients,
                    subject=_header(headers, "Subject"),
                    body_text=body_text,
                    sent_at=sent_at,
                    labels=labels + [classification],
                    attachments=attachment_names,
                    client_id=client_id,
                    vendor_id=vendor_id,
                    synced_by=user.id,
                    reply_classification=reply_classification,
                )
            )
            if classification == "Incoming":
                _notify(
                    session,
                    account.owner_id,
                    "email_reply",
                    "New Gmail message",
                    _gmail_notification_message(
                        sender,
                        _header(headers, "To"),
                        account.account_email,
                        _header(headers, "Subject"),
                    ),
                    "/inbox",
                )
            imported += 1

    account.last_synced_at = dt.datetime.now(dt.timezone.utc)
    account.status = "Connected"
    if commit:
        session.commit()
    return {"imported": imported}


@app.get("/api/gmail/threads/{thread_id}/messages")
def gmail_thread_messages(
    thread_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    thread = session.scalar(
        select(EmailThread)
        .join(EmailAccount)
        .where(
            EmailThread.id == thread_id,
            EmailAccount.owner_id == user.id,
            EmailAccount.deleted_at.is_(None),
        )
    )
    if thread is None:
        raise HTTPException(status_code=404, detail="Thread not found")
    messages = session.scalars(
        select(EmailMessage)
        .where(EmailMessage.thread_id == thread.id)
        .order_by(EmailMessage.sent_at)
    ).all()
    return [
        {
            "id": row.id,
            "gmail_message_id": row.gmail_message_id,
            "sender": row.sender,
            "recipients": row.recipients,
            "cc_recipients": row.cc_recipients,
            "subject": row.subject,
            "body_text": _clean_email_body(row.body_text),
            "account_email": thread.account.account_email,
            "sent_at": row.sent_at.isoformat(),
            "labels": row.labels,
            "attachments": row.attachments,
        }
        for row in messages
    ]


@app.post("/api/gmail/accounts/{account_id}/send")
def gmail_send(
    account_id: str,
    body: dict = Body(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    account = session.scalar(
        select(EmailAccount).where(
            EmailAccount.id == account_id,
            EmailAccount.owner_id == user.id,
            EmailAccount.deleted_at.is_(None),
        )
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Gmail account not found")
    to = str(body.get("to", "")).strip()
    subject = str(body.get("subject", "")).strip()
    text = str(body.get("text", "")).strip()
    thread_id = str(body.get("thread_id", "")).strip()
    if not to or not text:
        raise HTTPException(status_code=422, detail="Recipient and message text are required")

    gmail_thread_id = ""
    if thread_id:
        thread = session.scalar(
            select(EmailThread).where(
                EmailThread.account_id == account.id,
                (EmailThread.id == thread_id) | (EmailThread.gmail_thread_id == thread_id),
            )
        )
        if thread is not None:
            gmail_thread_id = thread.gmail_thread_id

    mime_message = MimeEmailMessage()
    mime_message["To"] = to
    mime_message["From"] = account.account_email
    mime_message["Subject"] = subject
    mime_message.set_content(text)
    if gmail_thread_id:
        last_message = session.scalar(
            select(EmailMessage)
            .where(
                EmailMessage.account_id == account.id,
                EmailMessage.thread_id == thread.id,
            )
            .order_by(EmailMessage.sent_at.desc())
            .limit(1)
        )
        if last_message and last_message.gmail_message_id:
            mime_message["In-Reply-To"] = last_message.gmail_message_id
            mime_message["References"] = last_message.gmail_message_id

    raw = base64.urlsafe_b64encode(mime_message.as_bytes()).decode()
    try:
        service = build("gmail", "v1", credentials=_gmail_credentials(account))
        sent = service.users().messages().send(
            userId="me",
            body={"raw": raw, "threadId": gmail_thread_id} if gmail_thread_id else {"raw": raw},
        ).execute()
    except HttpError as error:
        raise HTTPException(status_code=502, detail=f"Google Gmail API error: {error.reason}") from error
    return {"sent": True, "gmail_message_id": sent.get("id"), "gmail_thread_id": sent.get("threadId")}


@app.post("/api/gmail/accounts/{account_id}/draft")
def gmail_create_draft(
    account_id: str,
    body: dict = Body(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    account = session.scalar(
        select(EmailAccount).where(
            EmailAccount.id == account_id,
            EmailAccount.owner_id == user.id,
            EmailAccount.deleted_at.is_(None),
        )
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Gmail account not found")
    to = str(body.get("to", "")).strip()
    subject = str(body.get("subject", "")).strip()
    text = str(body.get("text", "")).strip()
    if not to or not text:
        raise HTTPException(status_code=422, detail="Recipient and message text are required")

    mime_message = MimeEmailMessage()
    mime_message["To"] = to
    mime_message["From"] = account.account_email
    mime_message["Subject"] = subject
    mime_message.set_content(text)
    raw = base64.urlsafe_b64encode(mime_message.as_bytes()).decode()
    try:
        service = build("gmail", "v1", credentials=_gmail_credentials(account))
        draft = service.users().drafts().create(
            userId="me",
            body={"message": {"raw": raw}},
        ).execute()
    except HttpError as error:
        raise HTTPException(status_code=502, detail=f"Google Gmail API error: {error.reason}") from error
    return {"drafted": True, "gmail_draft_id": draft.get("id")}


@app.post("/api/gmail/accounts/{account_id}/watch")
def gmail_watch(
    account_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    topic_name = _gmail_pubsub_topic_name()
    if not topic_name:
        raise HTTPException(status_code=503, detail="Set PUBSUB_TOPIC to an authorized Google Pub/Sub topic")
    account = session.scalar(select(EmailAccount).where(
        EmailAccount.id == account_id,
        EmailAccount.owner_id == user.id,
        EmailAccount.deleted_at.is_(None),
    ))
    if account is None:
        raise HTTPException(status_code=404, detail="Gmail account not found")
    service = build("gmail", "v1", credentials=_gmail_credentials(account))
    try:
        response = service.users().watch(
            userId="me",
            body={"topicName": topic_name, "labelIds": ["INBOX"]},
        ).execute()
    except HttpError as error:
        raise HTTPException(status_code=502, detail=f"Could not start Gmail watch: {error.reason}") from error
    expiration_ms = int(response.get("expiration", 0))
    expiration = dt.datetime.fromtimestamp(expiration_ms / 1000, dt.timezone.utc) if expiration_ms else None
    watch = session.scalar(select(GmailWatch).where(GmailWatch.account_id == account.id))
    if watch is None:
        watch = GmailWatch(id=str(uuid4()), account_id=account.id)
        session.add(watch)
    watch.topic_name = topic_name
    watch.history_id = str(response.get("historyId", "") or "")
    watch.expiration = expiration
    session.commit()
    return {"watching": True, "history_id": watch.history_id, "expiration": expiration.isoformat() if expiration else None}


@app.post("/api/gmail/pubsub")
def gmail_pubsub(request: Request, body: dict = Body(...), session: Session = Depends(get_db)):
    expected_secret = os.environ.get("GMAIL_PUBSUB_SECRET", "").strip()
    supplied_secret = request.headers.get("X-Gbob-Pubsub-Secret", "")
    if not expected_secret:
        raise HTTPException(
            status_code=503,
            detail="Set GMAIL_PUBSUB_SECRET before enabling Gmail Pub/Sub",
        )
    if not secrets.compare_digest(supplied_secret, expected_secret):
        raise HTTPException(status_code=401, detail="Invalid Pub/Sub secret")
    message = body.get("message", {})
    encoded = message.get("data")
    if not encoded:
        return {"accepted": True}
    data = json.loads(base64.b64decode(encoded).decode("utf-8"))
    email_address = str(data.get("emailAddress", "")).strip()
    accounts = session.scalars(select(EmailAccount).where(
        EmailAccount.account_email == email_address,
        EmailAccount.deleted_at.is_(None),
    )).all() if email_address else []
    if not accounts:
        return {"accepted": True}
    for account in accounts:
        owner = session.get(User, account.owner_id)
        if owner is not None:
            session.info["workspace_id"] = owner.workspace_id
            gmail_sync(account.id, owner, session)
    return {"accepted": True}


@app.post("/api/gmail/messages/{message_id}/classification")
def classify_gmail_message(
    message_id: str,
    body: dict = Body(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    message = session.scalar(
        select(EmailMessage)
        .join(EmailAccount)
        .where(
            EmailMessage.id == message_id,
            EmailAccount.owner_id == user.id,
        )
    )
    if message is None:
        raise HTTPException(status_code=404, detail="Email message not found")
    classification = str(body.get("classification", "")).strip()
    allowed = {
        "Interested", "Not Interested", "Price Negotiation",
        "Wants More Information", "Meeting Request",
        "General Reply", "Out of Office", "Unknown",
    }
    if classification:
        if classification not in allowed:
            raise HTTPException(status_code=422, detail="Invalid reply classification")
        message.reply_classification = classification
    else:
        message.reply_classification = classify_reply_ai(message.body_text)
    session.commit()
    return {"classification": message.reply_classification}


def _notify(session: Session, user_id: int, type: str, title: str, message: str, link: str | None = None):
    workspace_id = session.info.get("workspace_id")
    if workspace_id is None:
        raise RuntimeError("Workspace context is required to create notifications")
    state = session.get(AppState, workspace_id)
    state_data = state.data if state and isinstance(state.data, dict) else {}
    settings = state_data.get("settings", {})
    preferences = settings.get("notification_preferences", {}) if isinstance(settings, dict) else {}
    if not isinstance(preferences, dict):
        preferences = {}
    if preferences.get("in_app", True):
        session.add(Notification(
            id=str(uuid4()),
            user_id=user_id,
            type=type,
            title=title,
            message=message,
            link=link,
        ))
    if preferences.get("browser_push", True):
        session.info.setdefault("gbob_pending_notification_push", []).append({
            "user_id": user_id,
            "title": title,
            "body": message,
            "link": link or "/?view=notifications",
        })


def _send_browser_push(user_id: int, payload: dict) -> int:
    with SessionLocal() as push_session:
        owner = push_session.get(User, user_id)
        if owner is None:
            return 0
        push_session.info["workspace_id"] = owner.workspace_id
        state = push_session.get(AppState, owner.workspace_id)
        state_data = state.data if state and isinstance(state.data, dict) else {}
        settings = state_data.get("settings", {})
        preferences = settings.get("notification_preferences", {}) if isinstance(settings, dict) else {}
        if not isinstance(preferences, dict) or not preferences.get("browser_push", True):
            return 0
        subscriptions = push_session.scalars(
            select(PushSubscription).where(PushSubscription.user_id == user_id)
        ).all()
        if not subscriptions:
            return 0

        public_key = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
        private_key = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
        claims_email = os.environ.get("VAPID_CLAIMS_EMAIL", "").strip()
        if not public_key or not private_key or not claims_email:
            logger.warning("Browser push skipped because VAPID configuration is incomplete")
            return 0
        try:
            from pywebpush import webpush
        except ImportError as error:
            logger.error("Browser push skipped because pywebpush is not installed")
            raise RuntimeError("pywebpush is not installed") from error

        sent = 0
        for subscription in subscriptions:
            try:
                webpush(
                    subscription_info={
                        "endpoint": subscription.endpoint,
                        "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
                    },
                    data=json.dumps(payload),
                    vapid_private_key=private_key,
                    vapid_claims={"sub": "mailto:" + claims_email},
                )
                sent += 1
            except Exception as error:
                response = getattr(error, "response", None)
                status_code = getattr(response, "status_code", None)
                if status_code in (404, 410):
                    push_session.delete(subscription)
                    logger.info("Removed expired browser push subscription for user %s", user_id)
                else:
                    logger.warning(
                        "Browser push delivery failed for user %s (HTTP %s, %s)",
                        user_id,
                        status_code,
                        type(error).__name__,
                    )
        push_session.commit()
        if not sent:
            raise RuntimeError("No browser push subscriptions accepted the notification")
        return sent


@event.listens_for(Session, "after_commit")
def _deliver_committed_notification_push(session: Session) -> None:
    pending = session.info.pop("gbob_pending_notification_push", [])
    for payload in pending:
        try:
            _send_browser_push(payload["user_id"], payload)
        except Exception:
            logger.exception("Browser push dispatch failed after notification commit")


def classify_reply(text: str) -> str:
    lowered = text.casefold()
    rules = (
        ("Out of Office", ("out of office", "automatic reply", "away from")),
        ("Meeting Request", ("meeting", "schedule a call", "book a call", "available")),
        ("Price Negotiation", ("discount", "lower price", "negotiate", "budget", "cheaper")),
        ("Wants More Information", ("more information", "details", "send me", "specifications")),
        ("Not Interested", ("not interested", "no thanks", "do not contact", "unsubscribe")),
        ("Interested", ("interested", "yes", "let's proceed", "approved")),
    )
    for classification, terms in rules:
        if any(term in lowered for term in terms):
            return classification
    return "General Reply" if text.strip() else "Unknown"


def classify_reply_ai(text: str) -> str:
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    provider = os.environ.get("AI_CLASSIFICATION_PROVIDER", "").strip().casefold()
    if gemini_key and provider in ("gemini", "google", ""):
        model = os.environ.get("GEMINI_CLASSIFICATION_MODEL", "gemini-2.0-flash").strip()
        endpoint = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            + model
            + ":generateContent"
        )
        payload = json.dumps({
            "contents": [{
                "parts": [{
                    "text": (
                        "Classify this email reply into exactly one category: Interested, "
                        "Not Interested, Price Negotiation, Wants More Information, Meeting Request, "
                        "General Reply, Out of Office, or Unknown. Return only the category name.\n\n"
                        "Email:\n" + text[:6000]
                    )
                }]
            }]
        }).encode()
        http_request = urllib_request.Request(
            endpoint,
            data=payload,
            headers={
                "x-goog-api-key": gemini_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib_request.urlopen(http_request, timeout=20) as response:
                data = json.loads(response.read().decode("utf-8"))
            output = data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text", "")
            allowed = {
                "Interested", "Not Interested", "Price Negotiation",
                "Wants More Information", "Meeting Request",
                "General Reply", "Out of Office", "Unknown",
            }
            return next((item for item in allowed if item.casefold() in output.casefold()), "Unknown")
        except Exception:
            return classify_reply(text)

    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        return classify_reply(text)
    endpoint = os.environ.get("AI_CLASSIFICATION_ENDPOINT", "https://api.openai.com/v1/responses").strip()
    model = os.environ.get("AI_CLASSIFICATION_MODEL", "gpt-4o-mini").strip()
    payload = json.dumps({
        "model": model,
        "input": (
            "Classify this email reply into exactly one category: Interested, "
            "Not Interested, Price Negotiation, Wants More Information, Meeting Request, "
            "General Reply, Out of Office, or Unknown.\n\nEmail:\n" + text[:6000]
        ),
    }).encode()
    http_request = urllib_request.Request(
        endpoint,
        data=payload,
        headers={
            "Authorization": "Bearer " + api_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib_request.urlopen(http_request, timeout=20) as response:
            data = json.loads(response.read().decode())
        if endpoint.endswith("/responses"):
            output = data.get("output_text") or ""
            if not output:
                chunks = []
                for item in data.get("output", []):
                    for content in item.get("content", []):
                        if content.get("type") == "output_text":
                            chunks.append(content.get("text", ""))
                output = " ".join(chunks)
        else:
            output = data["choices"][0]["message"]["content"]
        allowed = {
            "Interested", "Not Interested", "Price Negotiation",
            "Wants More Information", "Meeting Request",
            "General Reply", "Out of Office", "Unknown",
        }
        classification = next((item for item in allowed if item.casefold() in output.casefold()), "Unknown")
        return classification
    except Exception:
        return classify_reply(text)


def _activity(session: Session, user: User | None, action: str, entity_type: str | None = None, entity_id: str | None = None, details: dict | None = None):
    session.add(ActivityLog(
        id=str(uuid4()),
        user_id=user.id if user else None,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details,
    ))


@app.get("/api/notifications")
def list_notifications(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    rows = session.scalars(
        select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(100)
    ).all()
    return [
        {
            "id": row.id,
            "type": row.type,
            "title": row.title,
            "message": row.message,
            "link": row.link,
            "is_read": row.is_read,
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


@app.post("/api/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    row = session.scalar(select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id))
    if row is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    row.is_read = True
    session.commit()
    return {"read": True}


@app.get("/api/events")
async def notification_events(token: str, session: Session = Depends(get_db)):
    try:
        claims = jwt.decode(token, os.environ["SECRET_KEY"], algorithms=["HS256"])
        user_id = claims.get("uid")
        user = session.get(User, user_id) if isinstance(user_id, int) else None
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Not signed in")
    if user is None or not user.active:
        raise HTTPException(status_code=401, detail="Not signed in")
    workspace_id = user.workspace_id
    user_id = user.id
    session.close()

    async def stream():
        last_unread_count = -1
        last_notification_id = None
        while True:
            with SessionLocal() as poll_session:
                poll_session.info["workspace_id"] = workspace_id
                unread = poll_session.scalar(
                    select(func.count(Notification.id)).where(
                        Notification.user_id == user_id,
                        Notification.is_read.is_(False),
                    )
                ) or 0
                latest = poll_session.scalar(
                    select(Notification)
                    .where(
                        Notification.user_id == user_id,
                        Notification.is_read.is_(False),
                    )
                    .order_by(Notification.created_at.desc())
                    .limit(1)
                )
                notification = ({
                    "id": latest.id,
                    "title": latest.title,
                    "message": latest.message,
                    "link": latest.link,
                } if latest else None)
            latest_id = notification["id"] if notification else None
            if unread != last_unread_count or latest_id != last_notification_id:
                last_unread_count = unread
                last_notification_id = latest_id
                yield f"event: notifications\ndata: {json.dumps({'unread': unread, 'notification': notification})}\n\n"
            await asyncio.sleep(15)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/api/settings")
def get_settings(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    require_role(user, ("admin",))
    row = session.get(AppState, user.workspace_id)
    data = row.data if row and isinstance(row.data, dict) else {}
    defaults = {
        "business_name": "",
        "business_email": "",
        "business_phone": "",
        "business_address": "",
        "default_currency": "USD",
        "notification_preferences": {
            "in_app": True,
            "browser_push": True,
            "email": False,
        },
    }
    saved = data.get("settings", {})
    defaults.update(saved if isinstance(saved, dict) else {})
    if isinstance(saved, dict):
        defaults["notification_preferences"] = {
            **defaults["notification_preferences"],
            **(saved.get("notification_preferences", {}) if isinstance(saved.get("notification_preferences"), dict) else {}),
        }
    return defaults


@app.put("/api/settings")
def update_settings(body: dict = Body(...), user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    require_role(user, ("admin",))
    row = session.get(AppState, user.workspace_id)
    if row is None:
        row = AppState(id=user.workspace_id, data={})
        session.add(row)
    data = dict(row.data) if isinstance(row.data, dict) else {}
    allowed = {
        "business_name",
        "business_email",
        "business_phone",
        "business_address",
        "default_currency",
        "notification_preferences",
    }
    settings = dict(data.get("settings", {})) if isinstance(data.get("settings"), dict) else {}
    for key in allowed:
        if key in body:
            settings[key] = body[key]
    data["settings"] = settings
    row.data = data
    _activity(session, user, "settings.updated", "settings", "1")
    session.commit()
    return settings


@app.get("/api/activity")
def list_activity(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    require_role(user, ("admin",))
    rows = session.scalars(select(ActivityLog).order_by(ActivityLog.created_at.desc()).limit(200)).all()
    return [
        {
            "id": row.id,
            "user_id": row.user_id,
            "action": row.action,
            "entity_type": row.entity_type,
            "entity_id": row.entity_id,
            "details": row.details,
            "created_at": row.created_at.isoformat(),
        }
        for row in rows
    ]


@app.get("/api/payments")
def list_payments(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    require_role(user, ("admin", "team"))
    rows = session.scalars(select(Payment).order_by(Payment.created_at.desc())).all()
    return [
        {
            "id": row.id,
            "kind": row.kind,
            "party": row.party,
            "vendor_id": row.vendor_id,
            "client_id": row.client_id,
            "order_id": row.order_id,
            "invoice_number": row.invoice_number,
            "amount": float(row.amount),
            "currency": row.currency,
            "payment_date": row.payment_date.isoformat() if row.payment_date else None,
            "method": row.method,
            "status": row.status,
            "notes": row.notes,
        }
        for row in rows
    ]


@app.post("/api/payments")
def create_payment(body: dict = Body(...), user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    require_role(user, ("admin", "team"))
    kind = str(body.get("kind", "")).strip()
    party = str(body.get("party", "")).strip()
    amount = Decimal(str(body.get("amount", "0")))
    if kind not in ("Client payment", "Vendor payment") or not party or amount < 0:
        raise HTTPException(status_code=422, detail="Valid kind, party, and non-negative amount are required")
    status = str(body.get("status", "Unpaid"))
    payment_date = dt.date.fromisoformat(body["payment_date"]) if body.get("payment_date") else None
    row = Payment(
        id=str(uuid4()),
        kind=kind,
        party=party,
        vendor_id=body.get("vendor_id") or None,
        client_id=body.get("client_id") or None,
        order_id=body.get("order_id") or None,
        invoice_number=str(body.get("invoice_number", "")).strip() or None,
        amount=amount,
        currency=str(body.get("currency", "USD")),
        payment_date=payment_date,
        method=str(body.get("method", "")).strip() or None,
        status=status,
        notes=str(body.get("notes", "")).strip() or None,
        created_by=user.id,
    )
    session.add(row)
    if status in ("Unpaid", "Partially Paid", "Overdue"):
        _notify(session, user.id, "payment", "Payment attention required", f"{kind}: {party} — {amount} {row.currency}", "/finance")
    _activity(session, user, "payment.created", "payment", row.id, {"party": party, "amount": str(amount)})
    session.commit()
    return {"id": row.id}


@app.put("/api/payments/{payment_id}")
def update_payment(
    payment_id: str,
    body: dict = Body(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_role(user, ("admin", "team"))
    row = session.get(Payment, payment_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    if "kind" in body:
        if body["kind"] not in ("Client payment", "Vendor payment"):
            raise HTTPException(status_code=422, detail="Invalid payment kind")
        row.kind = body["kind"]
    if "party" in body:
        party = str(body["party"]).strip()
        if not party:
            raise HTTPException(status_code=422, detail="Party is required")
        row.party = party
    if "amount" in body:
        try:
            amount = Decimal(str(body["amount"]))
        except Exception as error:
            raise HTTPException(status_code=422, detail="Invalid amount") from error
        if amount < 0:
            raise HTTPException(status_code=422, detail="Amount cannot be negative")
        row.amount = amount
    if "currency" in body:
        row.currency = str(body["currency"]).strip() or "USD"
    if "payment_date" in body:
        row.payment_date = dt.date.fromisoformat(body["payment_date"]) if body["payment_date"] else None
    if "method" in body:
        row.method = str(body["method"]).strip() or None
    if "status" in body:
        row.status = str(body["status"]).strip()
    if "invoice_number" in body:
        row.invoice_number = str(body["invoice_number"]).strip() or None
    if "notes" in body:
        row.notes = str(body["notes"]).strip() or None
    row.updated_at = dt.datetime.now(dt.timezone.utc)
    _activity(session, user, "payment.updated", "payment", row.id)
    session.commit()
    return {"updated": True}


@app.delete("/api/payments/{payment_id}")
def delete_payment(
    payment_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_role(user, ("admin",))
    row = session.get(Payment, payment_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    session.delete(row)
    _activity(session, user, "payment.deleted", "payment", payment_id)
    session.commit()
    return {"deleted": True}


@app.get("/api/campaigns")
def list_campaigns(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    rows = session.scalars(select(OutreachCampaign).order_by(OutreachCampaign.created_at.desc())).all()
    return [
        {
            "id": row.id,
            "name": row.name,
            "subject_template": row.subject_template,
            "body_template": row.body_template,
            "account_id": row.account_id,
            "assigned_member": row.assigned_member,
            "status": row.status,
            "sending_enabled": row.sending_enabled,
        }
        for row in rows
    ]


@app.post("/api/campaigns")
def create_campaign(body: dict = Body(...), user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    require_permission(user, "outreach")
    name = str(body.get("name", "")).strip()
    if not name:
        raise HTTPException(status_code=422, detail="Campaign name is required")
    account_id = str(body.get("account_id", "")).strip() or None
    if account_id:
        account = session.scalar(
            select(EmailAccount).where(
                EmailAccount.id == account_id,
                EmailAccount.owner_id == user.id,
                EmailAccount.deleted_at.is_(None),
            )
        )
        if account is None:
            raise HTTPException(status_code=422, detail="Connected Gmail account is unavailable")
    elif bool(body.get("sending_enabled", False)):
        raise HTTPException(status_code=422, detail="A Gmail account is required for approved sending")
    row = OutreachCampaign(
        id=str(uuid4()),
        name=name,
        subject_template=str(body.get("subject_template", "")).strip(),
        body_template=str(body.get("body_template", "")),
        account_id=account_id,
        assigned_member=str(body.get("assigned_member", "")).strip() or None,
        status=str(body.get("status", "Draft")),
        sending_enabled=bool(body.get("sending_enabled", False)),
        created_by=user.id,
    )
    session.add(row)
    session.flush()
    for target in body.get("client_ids", []) or []:
        client = session.get(Client, str(target))
        if client is None:
            continue
        record = OutreachRecord(
            id=str(uuid4()),
            campaign_id=row.id,
            client_id=client.id,
            email=client.email or "",
            stage="Initial Email",
            status="Pending",
        )
        session.add(record)
    _activity(session, user, "campaign.created", "campaign", row.id, {"name": name})
    session.commit()
    return {"id": row.id}


@app.post("/api/campaigns/{campaign_id}/send")
def send_campaign(campaign_id: str, user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    require_permission(user, "outreach")
    campaign = session.get(OutreachCampaign, campaign_id)
    if campaign is None:
        raise HTTPException(status_code=404, detail="Campaign not found")
    if not campaign.sending_enabled or campaign.status not in ("Approved", "Active"):
        raise HTTPException(status_code=409, detail="Campaign is not approved for sending")
    if not campaign.account_id:
        raise HTTPException(status_code=422, detail="A Gmail account is required")
    account = session.get(EmailAccount, campaign.account_id)
    if account is None or account.deleted_at is not None:
        raise HTTPException(status_code=422, detail="Connected Gmail account is unavailable")

    sent_count = 0
    service = build("gmail", "v1", credentials=_gmail_credentials(account))
    records = session.scalars(select(OutreachRecord).where(
        OutreachRecord.campaign_id == campaign_id,
        OutreachRecord.status == "Pending",
    )).all()
    for record in records:
        if not record.email:
            record.status = "Skipped"
            record.error = "Client has no email address"
            continue
        client = session.get(Client, record.client_id) if record.client_id else None
        subject = campaign.subject_template.replace("{{name}}", client.name if client else "").replace("{{website}}", client.website if client and client.website else "")
        body = campaign.body_template.replace("{{name}}", client.name if client else "").replace("{{website}}", client.website if client and client.website else "")
        mime_message = MimeEmailMessage()
        mime_message["To"] = record.email
        mime_message["From"] = account.account_email
        mime_message["Subject"] = subject
        mime_message.set_content(body)
        raw = base64.urlsafe_b64encode(mime_message.as_bytes()).decode()
        try:
            sent = service.users().messages().send(userId="me", body={"raw": raw}).execute()
        except HttpError as error:
            record.status = "Failed"
            record.error = str(error.reason)
            continue
        record.status = "Sent"
        record.sent_at = dt.datetime.now(dt.timezone.utc)
        record.gmail_message_id = sent.get("id")
        sent_count += 1
    campaign.status = "Active"
    _activity(session, user, "campaign.sent", "campaign", campaign.id, {"sent": sent_count})
    session.commit()
    return {"sent": sent_count}


@app.get("/api/reports/summary")
def reports_summary(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    require_role(user, ("admin", "team"))
    orders = session.scalars(select(VendorOrder).where(VendorOrder.deleted_at.is_(None))).all()
    paid_payments = session.scalars(select(Payment).where(Payment.status == "Paid")).all()
    pending_payments = session.scalars(select(Payment).where(Payment.status.in_(("Unpaid", "Partially Paid", "Overdue")))).all()
    clients = session.scalars(select(Client).where(Client.deleted_at.is_(None))).all()
    team = session.scalars(select(TeamMember).where(TeamMember.deleted_at.is_(None))).all()
    campaigns = session.scalars(select(OutreachCampaign)).all()
    records = session.scalars(select(OutreachRecord)).all()
    monthly: dict[str, float] = {}
    for order in orders:
        month = order.order_date.strftime("%Y-%m") if order.order_date else "Unknown"
        monthly[month] = monthly.get(month, 0) + float(order.price or 0)
    return {
        "orders": len(orders),
        "revenue": sum(float(row.amount) for row in paid_payments),
        "pending_payments": sum(float(row.amount) for row in pending_payments),
        "order_value": sum(float(row.price or 0) for row in orders),
        "vendor_expenses": sum(float(row.cost or 0) for row in orders),
        "profit": sum(float(row.price or 0) - float(row.cost or 0) for row in orders),
        "clients": len(clients),
        "converted_clients": sum(row.status == "Converted" for row in clients),
        "interested_clients": sum(row.status == "Interested" for row in clients),
        "team_members": len(team),
        "campaigns": len(campaigns),
        "outreach_records": len(records),
        "sent_outreach": sum(row.status == "Sent" for row in records),
        "reply_rate": round((sum(row.status == "Replied" for row in records) / len(records) * 100), 2) if records else 0,
        "monthly_revenue": [{"month": month, "amount": amount} for month, amount in sorted(monthly.items())],
    }


@app.post("/api/admin/vendor-accounts")
def create_vendor_account(body: dict = Body(...), user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    vendor_id = str(body.get("vendor_id", "")).strip()
    username = str(body.get("username", "")).strip()
    password = str(body.get("password", "")).strip()
    if not vendor_id or not username or len(password) < 10:
        raise HTTPException(status_code=422, detail="Vendor, username, and 10+ character password are required")
    vendor = session.get(Vendor, vendor_id)
    if vendor is None or vendor.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Vendor not found")
    existing = session.scalar(select(User).where(User.username == username))
    if existing:
        raise HTTPException(status_code=409, detail="Username already exists")
    portal_user = User(
        username=username,
        password_hash=hash_password(password),
        workspace_id=user.workspace_id,
        role="vendor",
        active=True,
    )
    session.add(portal_user)
    session.flush()
    session.add(VendorPortalAccount(id=str(uuid4()), vendor_id=vendor_id, user_id=portal_user.id))
    _activity(session, user, "vendor_account.created", "vendor", vendor_id)
    session.commit()
    return {"username": username}


@app.post("/api/admin/team-accounts")
def create_team_account(body: dict = Body(...), user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    team_member_id = str(body.get("team_member_id", "")).strip()
    username = str(body.get("username", "")).strip()
    password = str(body.get("password", "")).strip()
    permissions = body.get("permissions")
    if not team_member_id or not username or len(password) < 10:
        raise HTTPException(status_code=422, detail="Team member, username, and 10+ character password are required")
    member = session.get(TeamMember, team_member_id)
    if member is None or member.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Team member not found")
    existing = session.scalar(select(User).where(User.username == username))
    if existing:
        raise HTTPException(status_code=409, detail="Username already exists")
    if not isinstance(permissions, list):
        permissions = []
    allowed = {
        "dashboard",
        "vendors",
        "orders",
        "backlinks",
        "websites",
        "clients",
        "outreach",
        "inbox",
        "sheets",
        "team",
        "tasks",
        "comms",
        "finance",
        "reports",
        "notifications",
    }
    normalized_permissions = sorted({str(item) for item in permissions if str(item) in allowed})
    portal_user = User(
        username=username,
        password_hash=hash_password(password),
        workspace_id=user.workspace_id,
        role="team",
        active=True,
        team_member_id=team_member_id,
        permissions=normalized_permissions,
    )
    session.add(portal_user)
    _activity(session, user, "team_account.created", "team_member", team_member_id)
    session.commit()
    return {"username": username, "permissions": normalized_permissions}


@app.get("/api/account")
def account_details(user: User = Depends(get_current_user)):
    return {
        "role": user.role,
        "username": user.username,
        "team_member_id": user.team_member_id,
        "permissions": list(user.permissions or []),
    }


@app.get("/api/integrations/status")
def integrations_status(user: User = Depends(get_current_user)):
    require_role(user, ("admin",))
    google_configured = bool(
        os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "").strip()
        and os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "").strip()
    )
    pubsub_configured = bool(
        (os.environ.get("PUBSUB_TOPIC", "").strip() or os.environ.get("GMAIL_PUBSUB_TOPIC", "").strip())
        and (os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip() or os.environ.get("GMAIL_PUBSUB_PROJECT_ID", "").strip())
        and (os.environ.get("PUBSUB_SUBSCRIPTION", "").strip() or os.environ.get("GMAIL_PUBSUB_SUBSCRIPTION", "").strip())
    )
    public_domain = (
        os.environ.get("PUBLIC_DOMAIN", "").strip()
        or os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
        or os.environ.get("PUBLIC_BASE_URL", "").strip()
    )
    return {
        "google": {
            "configured": google_configured,
            "gmail": google_configured,
            "sheets": google_configured,
        },
        "gmail_pubsub": {"configured": pubsub_configured},
        "openai": {
            "configured": bool(
                os.environ.get("OPENAI_API_KEY", "").strip()
                or os.environ.get("GEMINI_API_KEY", "").strip()
            ),
            "provider": os.environ.get("AI_CLASSIFICATION_PROVIDER", "gemini"),
            "model": (
                os.environ.get("GEMINI_CLASSIFICATION_MODEL", "gemini-2.0-flash")
                if os.environ.get("GEMINI_API_KEY", "").strip()
                else os.environ.get("AI_CLASSIFICATION_MODEL", "gpt-4o-mini")
            ),
        },
        "browser_push": {
            "configured": bool(
                os.environ.get("VAPID_PUBLIC_KEY", "").strip()
                and os.environ.get("VAPID_PRIVATE_KEY", "").strip()
                and os.environ.get("VAPID_CLAIMS_EMAIL", "").strip()
            ),
        },
        "production_https": {
            "configured": bool(
                os.environ.get("FORCE_HTTPS", "").casefold() == "true"
                and public_domain
                and public_domain.casefold() not in ("localhost", "127.0.0.1")
            ),
            "domain": public_domain or "localhost",
        },
    }


@app.get("/api/vendor/orders")
def vendor_orders(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    if user.role != "vendor":
        raise HTTPException(status_code=403, detail="Vendor access required")
    account = session.scalar(select(VendorPortalAccount).where(VendorPortalAccount.user_id == user.id))
    if account is None:
        raise HTTPException(status_code=403, detail="Vendor account is not linked")
    rows = session.scalars(select(VendorOrder).where(
        VendorOrder.vendor_id == account.vendor_id,
        VendorOrder.deleted_at.is_(None),
    ).order_by(VendorOrder.deadline)).all()
    return [
        {
            "id": row.id,
            "client_name": row.client_name,
            "site": row.site,
            "article_requirements": row.article_requirements,
            "article_document": row.article_document,
            "deadline": row.deadline.isoformat() if row.deadline else None,
            "live": row.live,
            "status": row.status,
            "payment_status": row.payment_status,
        }
        for row in rows
    ]


@app.post("/api/vendor/orders/{order_id}/submit")
def vendor_submit_order(
    order_id: str,
    body: dict = Body(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    if user.role != "vendor":
        raise HTTPException(status_code=403, detail="Vendor access required")
    account = session.scalar(select(VendorPortalAccount).where(VendorPortalAccount.user_id == user.id))
    if account is None:
        raise HTTPException(status_code=403, detail="Vendor account is not linked")
    order = session.scalar(
        select(VendorOrder).where(
            VendorOrder.id == order_id,
            VendorOrder.vendor_id == account.vendor_id,
            VendorOrder.deleted_at.is_(None),
        )
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")

    article_document = str(body.get("article_document", "")).strip()
    live_url = str(body.get("live_url", "")).strip()
    now = dt.datetime.now(dt.timezone.utc)
    today = now.date()

    if article_document:
        order.article_document = article_document
    if live_url:
        order.live = live_url
        order.delivered = today
        new_status = "Live Link Received"
    else:
        new_status = "Article Submitted"
        order.submitted_date = today

    if order.status != new_status:
        session.add(
            VendorOrderStatusHistory(
                order_id=order.id,
                old_status=order.status,
                new_status=new_status,
                changed_by=user.id,
                changed_at=now,
                note="Submitted by vendor portal",
            )
        )
        order.status = new_status
    order.updated_at = now

    if live_url:
        existing = session.scalar(
            select(Backlink).where(
                Backlink.published_url == live_url,
                Backlink.deleted_at.is_(None),
            )
        )
        if existing is None:
            session.add(
                Backlink(
                    id=str(uuid4()),
                    client_id=order.client_id,
                    vendor_id=order.vendor_id,
                    order_id=order.id,
                    client_label=order.client_name,
                    vendor_label=order.vendor_label or (order.vendor.name if order.vendor else None),
                    target_website=order.site,
                    published_url=live_url,
                    target_url=order.target,
                    anchor_text=order.anchor,
                    publication_date=today,
                    indexing_status="Pending",
                    link_status="Live",
                )
            )
        for admin in session.scalars(select(User).where(User.role == "admin", User.active.is_(True))).all():
            _notify(
                session,
                admin.id,
                "live_link",
                "Live backlink submitted",
                f"{order.vendor_label or 'Vendor'} submitted a live link for {order.site}",
                "/orders",
            )

    _activity(
        session,
        user,
        "vendor_order.submitted",
        "vendor_order",
        order.id,
        {"live_url": live_url or None, "article_document": article_document or None},
    )
    session.commit()
    return {"submitted": True, "status": order.status}


SHEETS_SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.readonly",
]


@app.get("/api/sheets/status")
def sheets_status(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    require_permission(user, "sheets")
    configured = bool(
        os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "").strip()
        and os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "").strip()
    )
    row = session.scalar(
        select(GoogleSheetIntegration).where(
            GoogleSheetIntegration.owner_id == user.id,
            GoogleSheetIntegration.status == "Connected",
        )
    )
    return {
        "configured": configured,
        "connected": row is not None,
        "account_email": row.account_email if row else None,
        "spreadsheet_id": row.spreadsheet_id if row else None,
        "worksheet_name": row.worksheet_name if row else None,
        "last_synced_at": row.last_synced_at.isoformat() if row and row.last_synced_at else None,
    }


@app.get("/api/sheets/oauth/start")
def sheets_oauth_start(token: str, session: Session = Depends(get_db)):
    try:
        claims = jwt.decode(token, os.environ.get("SECRET_KEY", ""), algorithms=["HS256"])
        user = session.get(User, claims.get("uid"))
    except jwt.PyJWTError:
        user = None
    if not user or not user.active:
        raise HTTPException(status_code=401, detail="Not signed in")
    session.info["workspace_id"] = user.workspace_id
    client_id = os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "").strip()
    client_secret = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "").strip()
    redirect_uri = _google_callback_uri(
        "GOOGLE_SHEETS_OAUTH_REDIRECT_URI",
        "/api/sheets/oauth/callback",
        "http://127.0.0.1:8000/api/sheets/oauth/callback",
    )
    if not client_id or not client_secret:
        raise HTTPException(status_code=503, detail="Configure Google OAuth credentials in .env")
    config = {"web": {
        "client_id": client_id,
        "client_secret": client_secret,
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "redirect_uris": [redirect_uri],
    }}
    flow = _google_oauth_flow(config, SHEETS_SCOPES, redirect_uri)
    authorization_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    if not flow.code_verifier:
        raise HTTPException(status_code=500, detail="Could not create a secure Google OAuth request")
    session.add(OAuthState(
        state_hash=hashlib.sha256(("sheets:" + state).encode()).hexdigest(),
        user_id=user.id,
        code_verifier_encrypted=_encrypt_secret(flow.code_verifier),
        expires_at=dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=10),
    ))
    session.commit()
    return RedirectResponse(authorization_url)


@app.get("/api/sheets/oauth/callback")
def sheets_oauth_callback(code: str, state: str, session: Session = Depends(get_db)):
    state_hash = hashlib.sha256(("sheets:" + state).encode()).hexdigest()
    oauth_state = session.get(OAuthState, state_hash)
    if oauth_state is None or oauth_state.expires_at < dt.datetime.now(dt.timezone.utc):
        raise HTTPException(status_code=400, detail="OAuth state is missing or expired")
    session.info["workspace_id"] = oauth_state.workspace_id
    redirect_uri = _google_callback_uri(
        "GOOGLE_SHEETS_OAUTH_REDIRECT_URI",
        "/api/sheets/oauth/callback",
        "http://127.0.0.1:8000/api/sheets/oauth/callback",
    )
    config = {"web": {
        "client_id": os.environ["GOOGLE_OAUTH_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_OAUTH_CLIENT_SECRET"],
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
        "redirect_uris": [redirect_uri],
    }}
    flow = _google_oauth_flow(
        config,
        SHEETS_SCOPES,
        redirect_uri,
        _decrypt_secret(oauth_state.code_verifier_encrypted),
    )
    _fetch_google_oauth_token(flow, code, SHEETS_SCOPES)
    credentials = flow.credentials
    profile = build("oauth2", "v2", credentials=credentials).userinfo().get().execute()
    email_address = str(profile.get("email", "")).strip()
    if not email_address:
        raise HTTPException(status_code=400, detail="Google did not provide an account email")
    row = session.scalar(select(GoogleSheetIntegration).where(GoogleSheetIntegration.owner_id == oauth_state.user_id))
    if row is None:
        row = GoogleSheetIntegration(
            id=str(uuid4()),
            owner_id=oauth_state.user_id,
            account_email=email_address,
            encrypted_credentials="",
        )
        session.add(row)
    row.account_email = email_address
    row.encrypted_credentials = _encrypt_secret(json.dumps(credentials_to_dict(credentials)))
    row.status = "Connected"
    session.delete(oauth_state)
    session.commit()
    return RedirectResponse("/?sheets=connected")


def _sheet_credentials(row: GoogleSheetIntegration) -> Credentials:
    return Credentials.from_authorized_user_info(
        json.loads(_decrypt_secret(row.encrypted_credentials)),
        scopes=SHEETS_SCOPES,
    )


@app.get("/api/sheets/spreadsheets")
def sheets_spreadsheets(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    row = session.scalar(select(GoogleSheetIntegration).where(
        GoogleSheetIntegration.owner_id == user.id,
        GoogleSheetIntegration.status == "Connected",
    ))
    if row is None:
        raise HTTPException(status_code=404, detail="Google Sheets account not connected")
    drive = build("drive", "v3", credentials=_sheet_credentials(row))
    response = drive.files().list(
        q="mimeType='application/vnd.google-apps.spreadsheet'",
        fields="files(id,name)",
        pageSize=100,
    ).execute()
    return {"spreadsheets": response.get("files", [])}


@app.post("/api/sheets/select")
def sheets_select(body: dict = Body(...), user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    spreadsheet_id = str(body.get("spreadsheet_id", "")).strip()
    worksheet_name = str(body.get("worksheet_name", "")).strip()
    if not spreadsheet_id:
        raise HTTPException(status_code=422, detail="Spreadsheet ID is required")
    row = session.scalar(select(GoogleSheetIntegration).where(
        GoogleSheetIntegration.owner_id == user.id,
        GoogleSheetIntegration.status == "Connected",
    ))
    if row is None:
        raise HTTPException(status_code=404, detail="Google Sheets account not connected")
    sheets = build("sheets", "v4", credentials=_sheet_credentials(row))
    spreadsheet = sheets.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    names = [sheet["properties"]["title"] for sheet in spreadsheet.get("sheets", [])]
    if worksheet_name and worksheet_name not in names:
        raise HTTPException(status_code=422, detail="Worksheet not found in selected spreadsheet")
    row.spreadsheet_id = spreadsheet_id
    row.worksheet_name = worksheet_name or (names[0] if names else None)
    session.commit()
    return {"worksheet_name": row.worksheet_name, "worksheets": names}


def _collection_rows(session: Session, collection: str) -> tuple[list[str], list[list]]:
    if collection == "vendors":
        rows = session.scalars(select(Vendor).where(Vendor.deleted_at.is_(None))).all()
        headers = ["name", "company", "email", "whatsapp", "country", "website", "niche", "dr", "da", "traffic", "rds", "price", "status", "notes"]
        values = [[getattr(row, field, "") for field in headers] for row in rows]
    elif collection == "clients":
        rows = session.scalars(select(Client).where(Client.deleted_at.is_(None))).all()
        headers = ["name", "company", "email", "website", "country", "niche", "contact_person", "assigned_member", "lead_source", "status", "notes"]
        values = [[getattr(row, field, "") for field in headers] for row in rows]
    elif collection == "websites":
        rows = session.scalars(select(Website).where(Website.deleted_at.is_(None))).all()
        headers = ["domain", "url", "niche", "country", "language", "dr", "da", "traffic", "rds", "spam", "price", "outreach", "notes"]
        values = [[getattr(row, field, "") for field in headers] for row in rows]
    else:
        raise HTTPException(status_code=422, detail="Unsupported collection")
    return headers, values


@app.post("/api/sheets/export")
def sheets_export(body: dict = Body(...), user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    collection = str(body.get("collection", "")).strip()
    integration = session.scalar(select(GoogleSheetIntegration).where(
        GoogleSheetIntegration.owner_id == user.id,
        GoogleSheetIntegration.status == "Connected",
    ))
    if integration is None or not integration.spreadsheet_id:
        raise HTTPException(status_code=422, detail="Select a Google spreadsheet and worksheet first")
    headers, values = _collection_rows(session, collection)
    sheets = build("sheets", "v4", credentials=_sheet_credentials(integration))
    worksheet = integration.worksheet_name or "GBOB " + collection
    try:
        sheets.spreadsheets().values().update(
            spreadsheetId=integration.spreadsheet_id,
            range=f"'{worksheet}'!A1",
            valueInputOption="RAW",
            body={"values": [headers] + values},
        ).execute()
    except HttpError as error:
        raise HTTPException(status_code=502, detail=f"Google Sheets export failed: {error.reason}") from error
    integration.last_synced_at = dt.datetime.now(dt.timezone.utc)
    session.add(SyncLog(
        id=str(uuid4()),
        integration_id=integration.id,
        direction="Export",
        collection=collection,
        records_affected=len(values),
        status="Completed",
        details="Exported portal records to Google Sheets",
    ))
    session.commit()
    return {"exported": len(values)}


@app.post("/api/sheets/import")
def sheets_import(body: dict = Body(...), user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    collection = str(body.get("collection", "")).strip()
    integration = session.scalar(select(GoogleSheetIntegration).where(
        GoogleSheetIntegration.owner_id == user.id,
        GoogleSheetIntegration.status == "Connected",
    ))
    if integration is None or not integration.spreadsheet_id:
        raise HTTPException(status_code=422, detail="Select a Google spreadsheet and worksheet first")
    sheets = build("sheets", "v4", credentials=_sheet_credentials(integration))
    worksheet = integration.worksheet_name or "Sheet1"
    try:
        response = sheets.spreadsheets().values().get(
            spreadsheetId=integration.spreadsheet_id,
            range=f"'{worksheet}'",
        ).execute()
    except HttpError as error:
        raise HTTPException(status_code=502, detail=f"Google Sheets import failed: {error.reason}") from error
    rows = response.get("values", [])
    if len(rows) < 2:
        return {"imported": 0}
    headers = [str(value).strip() for value in rows[0]]
    imported = 0
    for values in rows[1:]:
        record = {header: (values[index].strip() if index < len(values) else "") for index, header in enumerate(headers)}
        if not record.get("name") and not record.get("domain"):
            continue
        if collection == "vendors":
            _sync_vendors(session, [VendorInput.model_validate(record)])
        elif collection == "clients":
            _sync_clients(session, [ClientInput.model_validate(record)])
        elif collection == "websites":
            _sync_websites(session, [WebsiteInput.model_validate(record)])
        else:
            raise HTTPException(status_code=422, detail="Unsupported collection")
        imported += 1
    integration.last_synced_at = dt.datetime.now(dt.timezone.utc)
    session.add(SyncLog(
        id=str(uuid4()),
        integration_id=integration.id,
        direction="Import",
        collection=collection,
        records_affected=imported,
        status="Completed",
        details="Imported rows from Google Sheets",
    ))
    session.commit()
    return {"imported": imported}


@app.get("/api/push/vapid-public-key")
def push_public_key():
    public_key = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
    private_key = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
    claims_email = os.environ.get("VAPID_CLAIMS_EMAIL", "").strip()
    if not public_key or not private_key or not claims_email:
        raise HTTPException(
            status_code=503,
            detail="Configure VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, and VAPID_CLAIMS_EMAIL",
        )
    return {"publicKey": public_key}


@app.post("/api/push/subscriptions")
def create_push_subscription(
    body: dict = Body(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    endpoint = str(body.get("endpoint", "")).strip()
    keys = body.get("keys", {}) if isinstance(body.get("keys", {}), dict) else {}
    p256dh = str(keys.get("p256dh", "")).strip()
    auth = str(keys.get("auth", "")).strip()
    if not endpoint or not p256dh or not auth:
        raise HTTPException(status_code=422, detail="Valid browser push subscription is required")
    existing = session.scalar(select(PushSubscription).where(
        PushSubscription.user_id == user.id,
        PushSubscription.endpoint == endpoint,
    ))
    if existing is None:
        existing = PushSubscription(
            id=str(uuid4()),
            user_id=user.id,
            endpoint=endpoint,
            p256dh=p256dh,
            auth=auth,
        )
        session.add(existing)
    else:
        existing.p256dh = p256dh
        existing.auth = auth
    session.commit()
    return {"subscribed": True}


@app.post("/api/push/subscriptions/status")
def push_subscription_status(
    body: dict = Body(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    endpoint = str(body.get("endpoint", "")).strip()
    if not endpoint:
        raise HTTPException(status_code=422, detail="A browser push endpoint is required")
    subscription_id = session.scalar(
        select(PushSubscription.id).where(
            PushSubscription.user_id == user.id,
            PushSubscription.endpoint == endpoint,
        )
    )
    return {"subscribed": subscription_id is not None}


@app.post("/api/push/test")
def send_push_test(user: User = Depends(get_current_user)):
    private_key = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
    claims_email = os.environ.get("VAPID_CLAIMS_EMAIL", "").strip()
    public_key = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
    if not private_key or not public_key or not claims_email:
        raise HTTPException(status_code=503, detail="Configure VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, and VAPID_CLAIMS_EMAIL")
    try:
        sent = _send_browser_push(user.id, {
            "title": "GBOB test notification",
            "body": "Browser push notifications are working.",
            "link": "/?view=notifications",
        })
    except RuntimeError as error:
        raise HTTPException(status_code=502, detail="Browser push delivery failed; check the server log") from error
    return {"sent": sent}


@app.get("/api/follow-ups")
def list_follow_ups(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    require_role(user, ("admin", "team"))
    rows = session.scalars(select(FollowUp).order_by(FollowUp.scheduled_at.desc()).limit(500)).all()
    return [
        {
            "id": row.id,
            "client_id": row.client_id,
            "campaign_id": row.campaign_id,
            "stage": row.stage,
            "scheduled_at": row.scheduled_at.isoformat(),
            "status": row.status,
            "completed_at": row.completed_at.isoformat() if row.completed_at else None,
        }
        for row in rows
    ]


@app.get("/api/communications/{party}")
def communication_timeline(party: str, user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    require_role(user, ("admin", "team"))
    items: list[dict] = []
    for row in session.scalars(
        select(ClientNote).where(
            (ClientNote.client_label == party) | (ClientNote.details.contains(party)),
            ClientNote.deleted_at.is_(None),
        ).order_by(ClientNote.note_date.desc())
    ).all():
        items.append({
            "kind": "Client note",
            "channel": row.channel,
            "date": row.note_date.isoformat() if row.note_date else None,
            "details": row.details,
        })
    for row in session.scalars(select(EmailMessage).order_by(EmailMessage.sent_at.desc()).limit(500)).all():
        sender = row.sender or ""
        if party.casefold() in sender.casefold():
            items.append({
                "kind": "Email",
                "channel": "Email",
                "date": row.sent_at.isoformat(),
                "details": row.subject or row.body_text[:500],
            })
    items.sort(key=lambda item: item["date"] or "", reverse=True)
    return items


@app.post("/api/follow-ups")
def create_follow_up(
    body: dict = Body(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    client_id = str(body.get("client_id", "")).strip()
    stage = str(body.get("stage", "")).strip()
    scheduled_at = str(body.get("scheduled_at", "")).strip()
    if not client_id or not stage or not scheduled_at:
        raise HTTPException(status_code=422, detail="Client, stage, and scheduled time are required")
    client = session.get(Client, client_id)
    if client is None or client.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Client not found")
    try:
        scheduled = dt.datetime.fromisoformat(scheduled_at.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid scheduled time")
    if scheduled.tzinfo is None:
        scheduled = scheduled.replace(tzinfo=dt.timezone.utc)
    row = FollowUp(
        id=str(uuid4()),
        client_id=client_id,
        campaign_id=body.get("campaign_id") or None,
        stage=stage,
        scheduled_at=scheduled,
        status="Scheduled",
    )
    session.add(row)
    session.commit()
    return {"id": row.id}


@app.get("/api/reports/export.csv")
def export_report_csv(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    require_role(user, ("admin", "team"))
    summary = reports_summary(user, session)
    lines = ["Metric,Value"]
    for key, value in summary.items():
        if key != "monthly_revenue":
            lines.append(f'"{key.replace("_", " ").title()}","{value}"')
    lines.append("")
    lines.append("Month,Revenue")
    for item in summary["monthly_revenue"]:
        lines.append(f'"{item["month"]}","{item["amount"]}"')
    return StreamingResponse(
        iter([("\n".join(lines)).encode("utf-8")]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=gbob-report.csv"},
    )


@app.get("/api/reports/export.xlsx")
def export_report_xlsx(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    try:
        from openpyxl import Workbook
    except ImportError:
        raise HTTPException(status_code=503, detail="Excel export dependency is not installed")
    summary = reports_summary(user, session)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Business Summary"
    sheet.append(["Metric", "Value"])
    for key in (
        "orders",
        "revenue",
        "pending_payments",
        "order_value",
        "vendor_expenses",
        "profit",
        "clients",
        "converted_clients",
        "interested_clients",
        "team_members",
        "campaigns",
        "sent_outreach",
        "reply_rate",
    ):
        sheet.append([key.replace("_", " ").title(), summary[key]])
    monthly = workbook.create_sheet("Monthly Revenue")
    monthly.append(["Month", "Revenue"])
    for item in summary["monthly_revenue"]:
        monthly.append([item["month"], item["amount"]])
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=gbob-report.xlsx"},
    )


@app.get("/inbox", include_in_schema=False)
def inbox_page():
    return RedirectResponse("/?view=inbox")


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "frontend", html=True), name="static")
