import argparse
import datetime as dt
from uuid import uuid4

from googleapiclient.discovery import build
from sqlalchemy import select

from backend.gbob.database import SessionLocal
from backend.gbob.models import EmailAccount, GmailWatch
from backend.main import _gmail_credentials, _gmail_pubsub_topic_name


def _start_account_watch(account: EmailAccount, session) -> dict:
    topic_name = _gmail_pubsub_topic_name()
    if not topic_name:
        raise RuntimeError("Set PUBSUB_TOPIC and GOOGLE_CLOUD_PROJECT in .env")

    gmail = build("gmail", "v1", credentials=_gmail_credentials(account))
    response = gmail.users().watch(
        userId="me",
        body={
            "topicName": topic_name,
            "labelIds": ["INBOX"],
            "labelFilterBehavior": "INCLUDE",
        },
    ).execute()

    watch = session.scalar(select(GmailWatch).where(GmailWatch.account_id == account.id))
    if watch is None:
        watch = GmailWatch(id=str(uuid4()), account_id=account.id)
        session.add(watch)
    expiration_ms = int(response.get("expiration", 0))
    watch.topic_name = topic_name
    watch.history_id = str(response["historyId"])
    watch.expiration = (
        dt.datetime.fromtimestamp(expiration_ms / 1000, dt.timezone.utc)
        if expiration_ms
        else None
    )
    session.commit()

    print("Gmail Watch Started Successfully")
    print("Email:", account.account_email)
    print("History ID:", watch.history_id)
    print("Expiration:", response.get("expiration"))
    return response


def start_gmail_watch(account_id: str | None = None) -> list[dict]:
    with SessionLocal() as session:
        query = select(EmailAccount).where(EmailAccount.deleted_at.is_(None))
        if account_id:
            query = query.where(EmailAccount.id == account_id)
        accounts = session.scalars(query.order_by(EmailAccount.account_email)).all()
        if not accounts:
            raise RuntimeError("No connected Gmail accounts found")
        return [_start_account_watch(account, session) for account in accounts]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Start or renew Gmail watches for connected accounts")
    parser.add_argument("account_id", nargs="?", help="Optional connected Gmail account ID")
    args = parser.parse_args()
    start_gmail_watch(args.account_id)
