import json
import unittest
from unittest.mock import patch

from googleapiclient.errors import HttpError
from httplib2 import Response

from backend.gbob.models import EmailAccount, GmailWatch, User
from backend.pubsub_worker import process_notification


class FakeRequest:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error

    def execute(self):
        if self.error:
            raise self.error
        return self.response


class FakeGmail:
    def __init__(self, history_response=None, history_error=None, profile=None):
        self.history_response = history_response
        self.history_error = history_error
        self.profile = profile or {"historyId": "140"}
        self.history_request = None
        self.profile_request = None

    def users(self):
        return self

    def history(self):
        return self

    def list(self, **kwargs):
        self.history_request = kwargs
        return FakeRequest(self.history_response, self.history_error)

    def getProfile(self, **_kwargs):
        self.profile_request = _kwargs
        return FakeRequest(self.profile)


class FakeSession:
    def __init__(self, account, watch, owner):
        self.account = account
        self.watch = watch
        self.owner = owner
        self.info = {}
        self.scalar_calls = 0
        self.committed = False
        self.exception = None

    def __enter__(self):
        return self

    def __exit__(self, _exc_type, _exc_value, _traceback):
        self.exception = (_exc_type, _exc_value, _traceback)
        return False

    def scalar(self, _statement):
        if _statement is None:
            raise AssertionError("Expected a database query")
        self.scalar_calls += 1
        return self.account if self.scalar_calls == 1 else self.watch

    def get(self, _model, _key):
        if _model is not User or _key != self.owner.id:
            raise AssertionError("Unexpected owner lookup")
        return self.owner

    def commit(self):
        self.committed = True


class PubSubWorkerTests(unittest.TestCase):
    def setUp(self):
        self.account = EmailAccount(
            id="account-1",
            owner_id=1,
            account_email="inbox@example.com",
            encrypted_credentials="{}",
        )
        self.watch = GmailWatch(
            id="watch-1",
            account_id=self.account.id,
            topic_name="projects/project/topics/topic",
            history_id="100",
        )
        self.owner = User(id=1, workspace_id=1)
        self.session = FakeSession(self.account, self.watch, self.owner)

    def _process(self, gmail, sync):
        payload = json.dumps(
            {"emailAddress": self.account.account_email, "historyId": "123"}
        ).encode("utf-8")
        with (
            patch("backend.pubsub_worker.SessionLocal", return_value=self.session),
            patch("backend.pubsub_worker._gmail_credentials", return_value="credentials"),
            patch("backend.pubsub_worker.build", return_value=gmail),
            patch("backend.pubsub_worker._sync_gmail_account", sync),
        ):
            process_notification(payload)

    def test_syncs_threads_from_history_and_advances_cursor(self):
        gmail = FakeGmail(
            history_response={
                "history": [
                    {"messagesAdded": [{"message": {"threadId": "thread-1"}}]}
                ]
            }
        )
        sync = unittest.mock.Mock()

        self._process(gmail, sync)

        self.assertEqual(gmail.history_request["startHistoryId"], "100")
        sync.assert_called_once_with(
            self.account,
            self.owner,
            self.session,
            thread_ids=["thread-1"],
            commit=False,
        )
        self.assertEqual(self.watch.history_id, "123")
        self.assertTrue(self.session.committed)

    def test_does_not_advance_cursor_when_sync_fails(self):
        gmail = FakeGmail(history_response={"history": []})
        sync = unittest.mock.Mock(side_effect=RuntimeError("Gmail sync failed"))

        with self.assertRaisesRegex(RuntimeError, "Gmail sync failed"):
            self._process(gmail, sync)

        self.assertEqual(self.watch.history_id, "100")
        self.assertFalse(self.session.committed)

    def test_ignores_stale_notification_without_regressing_cursor(self):
        self.watch.history_id = "123"
        gmail = FakeGmail()
        sync = unittest.mock.Mock()

        self._process(gmail, sync)

        sync.assert_not_called()
        self.assertEqual(self.watch.history_id, "123")
        self.assertFalse(self.session.committed)

    def test_expired_history_triggers_full_resync(self):
        response = Response({"status": "404"})
        error = HttpError(response, b'{"error":{"message":"History expired"}}')
        gmail = FakeGmail(history_error=error, profile={"historyId": "140"})
        sync = unittest.mock.Mock()

        self._process(gmail, sync)

        sync.assert_called_once_with(
            self.account,
            self.owner,
            self.session,
            full_resync=True,
            commit=False,
        )
        self.assertEqual(self.watch.history_id, "140")
        self.assertTrue(self.session.committed)


if __name__ == "__main__":
    unittest.main()
