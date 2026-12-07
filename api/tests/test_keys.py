import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock

from app.api.routes.keys import get_db
from app.db.models import DeviceKey, User

from tests.conftest import make_token

VALID_SPKI_PEM = (
    "-----BEGIN PUBLIC KEY-----\n"
    "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA0Y8LzKxK5P8e7o+1bC6g\n"
    "QY3m7j+k/V9y3d3x1w5a8n4v7c0m1k2l3j4h5g6f7e8d9c0b1a2z3y4x5w6v7u8t\n"
    "9s8r7q6p5o4n3m2l1k0j/i8h7g6f5e4d3c2b1a0z9y8x7w6v5u4t3s2r1q0p/o9n\n"
    "8m7l6k5j4i3h2g1f0e/d9c8b7a6z5y4x3w2v1u0t/s9r8q7p6o5n4m3l2k1j0i9h\n"
    "8g7f6e5d4c3b2a1z0y/x9w8v7u6t5s4r3q2p1o0n9m8l7k6j5i4h3g2f1e0d/c9b\n"
    "8a7z6y5x4w3v2u1t0s==\n"
    "-----END PUBLIC KEY-----"
)


class FakeDbSession:
    """In-memory fake DB session for isolated key unit tests."""

    def __init__(self):
        self.users = {}
        self.device_keys = []

    def add(self, obj):
        if isinstance(obj, User):
            if not getattr(obj, "id", None):
                obj.id = uuid.uuid4()
            if not getattr(obj, "created_at", None):
                obj.created_at = datetime.now(timezone.utc)
            self.users[obj.platform_user_id] = obj
        elif isinstance(obj, DeviceKey):
            if not getattr(obj, "id", None):
                obj.id = uuid.uuid4()
            if not getattr(obj, "created_at", None):
                obj.created_at = datetime.now(timezone.utc)
            self.device_keys.append(obj)

    async def flush(self):
        pass

    async def commit(self):
        pass

    async def refresh(self, obj):
        if not getattr(obj, "id", None):
            obj.id = uuid.uuid4()
        if not getattr(obj, "created_at", None):
            obj.created_at = datetime.now(timezone.utc)

    async def execute(self, statement):
        mock_result = MagicMock()
        params = getattr(statement.compile(), "params", {})
        user_param = params.get("platform_user_id_1") or params.get("param_1")

        # Mocking User lookup
        if "FROM users" in str(statement):
            found = self.users.get(user_param) if user_param else next(iter(self.users.values()), None)
            mock_result.scalar_one_or_none.return_value = found
            return mock_result

        # Mocking DeviceKey lookup
        if "FROM device_keys" in str(statement):
            matching_users = [
                u.id for u in self.users.values()
                if user_param is None or u.platform_user_id == user_param or str(u.id) == str(user_param)
            ]
            active_keys = [
                k for k in self.device_keys
                if k.revoked_at is None and k.user_id in matching_users
            ]
            scalars_mock = MagicMock()
            scalars_mock.all.return_value = active_keys
            mock_result.scalars.return_value = scalars_mock
            return mock_result

        # Mocking update (revocation)
        if "UPDATE device_keys" in str(statement):
            for k in self.device_keys:
                k.revoked_at = datetime.now(timezone.utc)
            return mock_result

        return mock_result


class TestKeyEndpoints:
    async def test_register_without_token_fails_401(self, client):
        response = await client.post(
            "/keys/register",
            json={"public_key": VALID_SPKI_PEM, "platform": "web"},
        )
        assert response.status_code == 401

    async def test_get_keys_without_token_fails_401(self, client):
        response = await client.get("/keys/someuser")
        assert response.status_code == 401

    async def test_get_keys_with_invalid_token_fails_401(self, client):
        response = await client.get(
            "/keys/someuser",
            headers={"Authorization": "Bearer not.a.jwt"},
        )
        assert response.status_code == 401

    async def test_unknown_recipient_404_does_not_echo_input(self, client, private_key_pem):
        from app.main import app

        fake_db = FakeDbSession()
        app.dependency_overrides[get_db] = lambda: fake_db
        try:
            token = make_token(private_key_pem)
            response = await client.get(
                "/keys/<script>x</script>",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert response.status_code == 404
            assert "<script>" not in response.text
        finally:
            app.dependency_overrides.pop(get_db, None)

    async def test_register_invalid_pem_fails_422(self, client, private_key_pem):
        from app.main import app

        fake_db = FakeDbSession()
        app.dependency_overrides[get_db] = lambda: fake_db

        try:
            token = make_token(private_key_pem)
            response = await client.post(
                "/keys/register",
                json={"public_key": "not-a-valid-pem", "platform": "web"},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert response.status_code == 422
        finally:
            app.dependency_overrides.pop(get_db, None)

    async def test_register_and_retrieve_keys_flow(self, client, private_key_pem):
        from app.main import app

        fake_db = FakeDbSession()
        app.dependency_overrides[get_db] = lambda: fake_db

        try:
            token = make_token(private_key_pem, preferred_username="alice")
            headers = {"Authorization": f"Bearer {token}"}

            # 1. Register Alice's public key
            res = await client.post(
                "/keys/register",
                json={
                    "public_key": VALID_SPKI_PEM,
                    "platform": "web",
                    "label": "Alice Laptop",
                },
                headers=headers,
            )
            assert res.status_code == 201
            data = res.json()
            assert data["platform"] == "web"
            assert data["public_key"] == VALID_SPKI_PEM.strip()
            assert data["label"] == "Alice Laptop"

            # 2. Retrieve Alice's public key
            get_res = await client.get("/keys/alice", headers=headers)
            assert get_res.status_code == 200
            get_data = get_res.json()
            assert get_data["user_id"] == "alice"
            assert len(get_data["keys"]) == 1
            assert get_data["keys"][0]["label"] == "Alice Laptop"

            # 3. Retrieve non-existent user keys returns generic 404
            missing_res = await client.get("/keys/bob", headers=headers)
            assert missing_res.status_code == 404
            assert missing_res.json()["detail"] == "No active device keys found for this recipient."
        finally:
            app.dependency_overrides.pop(get_db, None)


class TestUserCreationRace:
    async def test_concurrent_first_registration_reuses_existing_user(self):
        """Concurrent first registrations hit uq_users_platform_user; reuse the winner's row."""
        from app.services.keys import KeyService
        from sqlalchemy.exc import IntegrityError

        existing = User(platform="web", platform_user_id="alice")

        class RacingDb:
            def __init__(self):
                self.selects = 0
                self.rolled_back = False

            def add(self, obj):
                pass

            async def flush(self):
                raise IntegrityError("INSERT", {}, Exception("duplicate key"))

            async def rollback(self):
                self.rolled_back = True

            async def execute(self, statement):
                self.selects += 1
                result = MagicMock()
                result.scalar_one_or_none.return_value = None
                result.scalar_one.return_value = existing
                return result

        db = RacingDb()
        user = await KeyService(db).get_or_create_user("alice", platform="web")
        assert user is existing
        assert db.rolled_back
        assert db.selects == 2
