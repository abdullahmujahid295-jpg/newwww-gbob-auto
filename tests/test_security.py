import datetime as dt
import unittest
from types import SimpleNamespace

import jwt

from backend.gbob.security import SECRET_KEY, create_access_token


class AccessTokenTests(unittest.TestCase):
    def test_access_token_expires_in_30_days(self):
        created_at = dt.datetime.now(dt.timezone.utc)
        token = create_access_token(SimpleNamespace(id=1, username="test-user", role="admin"))

        claims = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        expires_at = dt.datetime.fromtimestamp(claims["exp"], dt.timezone.utc)
        expected_expiry = created_at + dt.timedelta(days=30)

        self.assertLessEqual(abs((expires_at - expected_expiry).total_seconds()), 2)


if __name__ == "__main__":
    unittest.main()
