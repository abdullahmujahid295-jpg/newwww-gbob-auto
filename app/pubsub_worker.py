import json
import logging
import os

from google.cloud import pubsub_v1
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from sqlalchemy import func, select

from backend.gbob.database import SessionLocal
from backend.gbob.models import EmailAccount, GmailWatch, User
from backend.main import _gmail_credentials, _sync_gmail_account

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _environment_value(primary: str, legacy: str) -> str:
    return os.environ.get(primary, "").strip() or os.environ.get(legacy, "").strip()


def process_notification(message_data: bytes) -> None:
    notification = json.loads(message_data.decode("utf-8"))
    email_address = str(notification.get("emailAddress", "")).strip()
    notification_history_id = str(notification.get("historyId", "")).strip()
    if not email_address or not notification_history_id.isdecimal():
        raise ValueError("Gmail notification must contain emailAddress and a numeric historyId")

    with SessionLocal() as session:
        account = session.scalar(
            select(EmailAccount).where(
                func.lower(EmailAccount.account_email) == email_address.lower(),
                EmailAccount.deleted_at.is_(None),
            )
        )
        if account is None:
            logger.warning("Ignoring Gmail notification for an account that is not connected")
            return

        watch = session.scalar(
            select(GmailWatch)
            .where(GmailWatch.account_id == account.id)
            .with_for_update()
        )
        if watch is None or not watch.history_id:
            raise RuntimeError(f"No Gmail watch history cursor exists for {account.account_email}")

        previous_history_id = int(watch.history_id)
        if int(notification_history_id) <= previous_history_id:
            logger.info("Ignoring already-processed Gmail history notification")
            return

        owner = session.get(User, account.owner_id)
        if owner is None:
            raise RuntimeError(f"Owner for connected Gmail account {account.account_email} was not found")
        session.info["workspace_id"] = owner.workspace_id

        gmail = build("gmail", "v1", credentials=_gmail_credentials(account))
        thread_ids = set()
        page_token = None
        full_resync = False
        try:
            while True:
                response = gmail.users().history().list(
                    userId="me",
                    startHistoryId=watch.history_id,
                    historyTypes=["messageAdded"],
                    pageToken=page_token,
                ).execute()
                for history in response.get("history", []):
                    for added in history.get("messagesAdded", []):
                        thread_id = added.get("message", {}).get("threadId")
                        if thread_id:
                            thread_ids.add(thread_id)
                page_token = response.get("nextPageToken")
                if not page_token:
                    break
        except HttpError as error:
            if getattr(error.resp, "status", None) != 404:
                raise
            logger.warning("Gmail history cursor expired; performing a full mailbox resync")
            full_resync = True

        if full_resync:
            _sync_gmail_account(account, owner, session, full_resync=True, commit=False)
            profile = gmail.users().getProfile(userId="me").execute()
            watch.history_id = str(profile["historyId"])
        else:
            _sync_gmail_account(account, owner, session, thread_ids=sorted(thread_ids), commit=False)
            watch.history_id = notification_history_id

        session.commit()
        logger.info(
            "Processed Gmail notification for %s (history ID %s; %d updated threads)",
            email_address,
            watch.history_id,
            len(thread_ids),
        )


def run() -> None:
    project_id = _environment_value("GOOGLE_CLOUD_PROJECT", "GMAIL_PUBSUB_PROJECT_ID")
    subscription_id = _environment_value("PUBSUB_SUBSCRIPTION", "GMAIL_PUBSUB_SUBSCRIPTION")
    if not project_id:
        raise RuntimeError("Set GOOGLE_CLOUD_PROJECT in .env")
    if not subscription_id:
        raise RuntimeError("Set PUBSUB_SUBSCRIPTION in .env")

    subscriber = pubsub_v1.SubscriberClient()
    subscription_path = subscriber.subscription_path(project_id, subscription_id)

    def callback(message) -> None:
        try:
            process_notification(message.data)
        except Exception:
            logger.exception("Could not process Gmail Pub/Sub notification; requesting redelivery")
            message.nack()
        else:
            message.ack()

    streaming_future = subscriber.subscribe(
        subscription_path,
        callback=callback,
        flow_control=pubsub_v1.types.FlowControl(max_messages=1),
    )
    logger.info("Listening for Gmail notifications on %s", subscription_id)
    try:
        streaming_future.result()
    except KeyboardInterrupt:
        streaming_future.cancel()
        subscriber.close()
        logger.info("Gmail notification worker stopped")


if __name__ == "__main__":
    run()
