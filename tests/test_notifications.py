import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException

from backend.gbob.models import AppState, Notification
from backend.main import _deliver_committed_notification_push, _notify, push_subscription_status


class NotificationTests(unittest.TestCase):
    def test_notify_queues_push_for_delivery_after_commit(self):
        session = Mock()
        session.info = {"workspace_id": 1}
        session.get.return_value = AppState(
            id=1,
            data={"settings": {"notification_preferences": {"in_app": False, "browser_push": True}}},
        )

        _notify(session, 7, "task", "Task due", "Review the task", "/tasks")

        session.add.assert_not_called()
        self.assertEqual(
            session.info["gbob_pending_notification_push"],
            [{
                "user_id": 7,
                "title": "Task due",
                "body": "Review the task",
                "link": "/tasks",
            }],
        )
        payload = session.info["gbob_pending_notification_push"][0]
        with patch("backend.main._send_browser_push") as send:
            _deliver_committed_notification_push(session)
        send.assert_called_once_with(7, payload)
        self.assertNotIn("gbob_pending_notification_push", session.info)

    def test_notify_persists_in_app_notification_without_queuing_push(self):
        session = Mock()
        session.info = {"workspace_id": 1}
        session.get.return_value = AppState(
            id=1,
            data={"settings": {"notification_preferences": {"in_app": True, "browser_push": False}}},
        )

        _notify(session, 9, "payment", "Payment due", "Review payment")

        notification = session.add.call_args.args[0]
        self.assertIsInstance(notification, Notification)
        self.assertEqual(notification.user_id, 9)
        self.assertEqual(notification.title, "Payment due")
        self.assertNotIn("gbob_pending_notification_push", session.info)

    def test_push_subscription_status_checks_current_account(self):
        session = Mock()
        user = Mock(id=7)
        endpoint = "https://push.example/device"

        session.scalar.return_value = "subscription-id"
        self.assertEqual(
            push_subscription_status({"endpoint": endpoint}, user, session),
            {"subscribed": True},
        )

        session.scalar.return_value = None
        self.assertEqual(
            push_subscription_status({"endpoint": endpoint}, user, session),
            {"subscribed": False},
        )

    def test_push_subscription_status_requires_endpoint(self):
        with self.assertRaises(HTTPException) as error:
            push_subscription_status({}, Mock(id=7), Mock())

        self.assertEqual(error.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()
