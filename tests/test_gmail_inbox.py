import base64
import datetime as dt
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend import main
from backend.gbob.database import Base
from backend.gbob.models import EmailAccount, EmailMessage, EmailThread, User, Workspace


class GmailInboxTests(unittest.TestCase):
    def test_message_body_prefers_plain_text_and_strips_html_styles(self):
        encode = lambda value: base64.urlsafe_b64encode(value.encode()).decode().rstrip("=")
        payload = {
            "mimeType": "multipart/alternative",
            "parts": [
                {
                    "mimeType": "text/html",
                    "body": {"data": encode("<html><head><style>.x{color:red}</style></head><body><p>Hello there</p></body></html>")},
                },
                {"mimeType": "text/plain", "body": {"data": encode("Readable plain text.")}},
            ],
        }

        self.assertEqual(main._message_body(payload), "Readable plain text.")

        html_only = {
            "mimeType": "text/html",
            "body": {"data": encode("<html><head><style>.x{color:red}</style></head><body><p>Hello there</p></body></html>")},
        }
        rendered_text = main._message_body(html_only)
        self.assertEqual(rendered_text, "Hello there")
        self.assertNotIn(".x{color:red}", rendered_text)

    def test_thread_response_cleans_legacy_html_body(self):
        body = "<html><head><style>.x{color:red}</style></head><body><p>Hello there</p></body></html>"

        self.assertEqual(main._clean_email_body(body), "Hello there")

    def test_thread_and_message_responses_include_recipient_and_mailbox_details(self):
        engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(engine)
        try:
            with Session(engine) as session:
                workspace = Workspace(name="Inbox test")
                session.add(workspace)
                session.flush()
                user = User(
                    username="inbox-test",
                    password_hash="unused",
                    workspace_id=workspace.id,
                )
                session.add(user)
                session.flush()
                account = EmailAccount(
                    id="account-1",
                    owner_id=user.id,
                    workspace_id=workspace.id,
                    account_email="owner@example.com",
                    encrypted_credentials="encrypted",
                    scopes=[],
                )
                thread = EmailThread(
                    id="thread-1",
                    workspace_id=workspace.id,
                    account_id=account.id,
                    gmail_thread_id="gmail-thread-1",
                    subject="Project update",
                    participants=["Sender Name <sender@example.com>", "Owner Name <owner@example.com>"],
                    message_count=1,
                    last_message_at=dt.datetime.now(dt.timezone.utc),
                )
                message = EmailMessage(
                    id="message-1",
                    workspace_id=workspace.id,
                    account_id=account.id,
                    thread_id=thread.id,
                    gmail_message_id="gmail-message-1",
                    gmail_thread_id=thread.gmail_thread_id,
                    sender="Sender Name <sender@example.com>",
                    recipients=["Owner Name <owner@example.com>"],
                    cc_recipients=["Copy Name <copy@example.com>"],
                    subject=thread.subject,
                    body_text="The project is ready.",
                    sent_at=thread.last_message_at,
                    labels=["INBOX", "Incoming"],
                )
                session.add_all([account, thread, message])
                session.commit()
                session.info["workspace_id"] = workspace.id

                threads = main.gmail_threads(50, user, session)
                messages = main.gmail_thread_messages(thread.id, user, session)

                self.assertEqual(threads[0]["direction"], "Received")
                self.assertEqual(threads[0]["sender"], message.sender)
                self.assertEqual(threads[0]["recipients"], message.recipients)
                self.assertEqual(threads[0]["account_email"], account.account_email)
                self.assertEqual(messages[0]["account_email"], account.account_email)
                self.assertEqual(messages[0]["recipients"], message.recipients)
                self.assertEqual(messages[0]["cc_recipients"], message.cc_recipients)
                message.body_text = "<html><head><style>.x{color:red}</style></head><body><p>Hello there</p></body></html>"
                session.flush()
                messages = main.gmail_thread_messages(thread.id, user, session)
                self.assertEqual(messages[0]["body_text"], "Hello there")
                message.labels = ["SENT", "Sent"]
                session.flush()
                self.assertEqual(main.gmail_threads(50, user, session)[0]["direction"], "Sent")
        finally:
            Base.metadata.drop_all(engine)
            engine.dispose()

    def test_gmail_notification_includes_sender_recipient_account_and_subject(self):
        message = main._gmail_notification_message(
            "Sender Name <sender@example.com>",
            "Owner Name <owner@example.com>",
            "owner@example.com",
            "Project update",
        )

        self.assertEqual(
            message,
            "From: Sender Name <sender@example.com>\n"
            "To: Owner Name <owner@example.com>\n"
            "Gmail account: owner@example.com\n"
            "Subject: Project update",
        )


if __name__ == "__main__":
    unittest.main()
