"""API keys a person can see and tell apart (full-site browser test, 2026-09-25).

- The keys page showed every key as "ok_live_…". The last four characters of a
  new key are now kept and listed, so two keys can be told apart.
- An email signup made a live "Default API Key" that was never shown anywhere:
  a credential nobody knew they had. It no longer makes one. The API signup
  still returns its key, because that key is the caller's credential and the
  response shows it.
"""

from app.models import APIKey, User
from app.services.auth.api_key_service import APIKeyService
from app.services.platform_settings_service import PlatformSettingsService

_EMAIL_SIGNUP = {
    "email": "nokey@example.com",
    "name": "No Key",
    "organization_name": "No Key Org",
    "password": "StrongP@ss1234",
    "confirm_password": "StrongP@ss1234",
    "tos_accepted": True,
}

_API_SIGNUP = {
    "email": "apikey-signup@example.com",
    "name": "Api Signup",
    "organization_name": "Api Signup Org",
}


def _open_registration(db_session) -> None:
    PlatformSettingsService.set(db_session, "REGISTRATION_ENABLED", "true")
    db_session.commit()


class TestTheKeysPageCanTellKeysApart:
    def test_a_new_key_lists_its_last_four_characters(self, authenticated_client):
        created = authenticated_client.post("/api/v2/keys/", json={"name": "ci runner"})
        assert created.status_code == 200, created.text
        full_key = created.json()["api_key"]

        listed = authenticated_client.get("/api/v2/keys/").json()["items"]
        row = next(k for k in listed if k["id"] == created.json()["id"])

        assert row["key_last4"] == full_key[-4:]
        # The list carries the prefix and four characters, never the key.
        assert all(full_key[len(row["key_prefix"]) :] not in str(v) for v in row.values())

    def test_a_key_from_before_lists_no_last_four(
        self, authenticated_client, db_session, test_user, test_organization
    ):
        key, _ = APIKeyService.create_api_key(
            db_session, user_id=test_user.id, organization_id=test_organization.id, name="old"
        )
        key.key_last4 = None
        db_session.commit()

        listed = authenticated_client.get("/api/v2/keys/").json()["items"]
        row = next(k for k in listed if k["id"] == key.id)

        assert row["key_last4"] is None

    def test_the_list_is_refused_without_credentials(self, client):
        client.cookies.clear()

        assert client.get("/api/v2/keys/").status_code == 401


class TestSignupMakesNoHiddenKey:
    def test_an_email_signup_creates_no_api_key(self, client, db_session):
        _open_registration(db_session)

        res = client.post("/api/v2/auth/signup/email", json=_EMAIL_SIGNUP)
        client.cookies.clear()

        assert res.status_code == 201, res.text
        assert "api_key" not in res.json()
        user = db_session.query(User).filter(User.email == _EMAIL_SIGNUP["email"]).one()
        assert db_session.query(APIKey).filter(APIKey.user_id == user.id).count() == 0

    def test_an_api_signup_still_returns_the_key_it_makes(self, client, db_session):
        _open_registration(db_session)

        res = client.post("/api/v2/auth/signup", json=_API_SIGNUP)
        client.cookies.clear()

        assert res.status_code == 200, res.text
        returned = res.json()["api_key"]
        user = db_session.query(User).filter(User.email == _API_SIGNUP["email"]).one()
        keys = db_session.query(APIKey).filter(APIKey.user_id == user.id).all()
        assert len(keys) == 1
        assert keys[0].key_last4 == returned[-4:]
