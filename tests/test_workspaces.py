import unittest

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from starlette.requests import Request

from backend import main  # Registers workspace isolation listeners on SQLAlchemy sessions.
from backend.gbob.database import Base
from backend.gbob.models import AppState, User, Vendor, Workspace
from backend.gbob.schemas import SignupRequest


class WorkspaceIsolationTests(unittest.TestCase):
    def test_workspace_queries_and_new_records_are_scoped(self):
        engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(engine)
        try:
            with Session(engine) as session:
                first = Workspace(name="First")
                second = Workspace(name="Second")
                session.add_all([first, second])
                session.flush()
                session.add_all([
                    Vendor(id="vendor-first", name="First vendor", workspace_id=first.id),
                    Vendor(id="vendor-second", name="Second vendor", workspace_id=second.id),
                ])
                session.commit()
                first_id, second_id = first.id, second.id

            with Session(engine) as session:
                session.info["workspace_id"] = first_id
                self.assertEqual(
                    [vendor.name for vendor in session.scalars(select(Vendor)).all()],
                    ["First vendor"],
                )
                self.assertIsNone(session.get(Vendor, "vendor-second"))
                new_vendor = Vendor(id="vendor-created", name="New vendor")
                session.add(new_vendor)
                session.commit()
                self.assertEqual(new_vendor.workspace_id, first_id)

            with Session(engine) as session:
                session.info["workspace_id"] = second_id
                self.assertEqual(
                    [vendor.name for vendor in session.scalars(select(Vendor)).all()],
                    ["Second vendor"],
                )
        finally:
            Base.metadata.drop_all(engine)
            engine.dispose()

    def test_registration_creates_a_private_workspace_and_admin(self):
        engine = create_engine("sqlite+pysqlite:///:memory:")
        Base.metadata.create_all(engine)
        request = Request({
            "type": "http",
            "method": "POST",
            "path": "/api/register",
            "headers": [],
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
            "scheme": "http",
            "query_string": b"",
        })
        try:
            with Session(engine) as session:
                result = main.register(
                    SignupRequest(username="WorkspaceUser", password="safe-test-password"),
                    request,
                    session,
                )
                user = session.scalar(select(User).where(User.username == "workspaceuser"))
                workspace = session.get(Workspace, user.workspace_id)
                state = session.get(AppState, workspace.id)
                self.assertEqual(result["username"], "workspaceuser")
                self.assertEqual(user.role, "admin")
                self.assertEqual(workspace.name, "workspaceuser's workspace")
                self.assertEqual(state.data, {})
                self.assertTrue(result["token"])
        finally:
            Base.metadata.drop_all(engine)
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
