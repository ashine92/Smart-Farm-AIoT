"""A refreshed token may never outlive the original three-hour login session."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from jose import JWTError, jwt
import pytest

from app.core import security
from app.core.exceptions import UnauthorizedException
from app.models.enums import UserRole
from app.services.auth_service import AuthService


def complete(coroutine):
    with pytest.raises(StopIteration) as done:
        coroutine.send(None)
    return done.value.value


def user():
    now = datetime.now(timezone.utc)
    return SimpleNamespace(id=uuid4(), username="sessionuser", email="session@example.com",
                           full_name="Session User", role=UserRole.FARMER, is_active=True,
                           farm_id=None, created_at=now, updated_at=now, hashed_password="hash")


def clock_at(timestamp):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromtimestamp(timestamp, tz=tz or timezone.utc)
    return Clock


def test_login_issues_access_and_refresh_with_one_three_hour_deadline():
    person = user()
    service = AuthService.__new__(AuthService)
    service.user_repo = SimpleNamespace(get_by_username=AsyncMock(return_value=person))
    before = int(datetime.now(timezone.utc).timestamp())
    with patch("app.services.auth_service.verify_password", return_value=True):
        result = complete(service.login(person.username, "password"))
    access = security.decode_token(result.access_token)
    refresh = security.decode_token(result.refresh_token)
    assert before + 10800 <= result.session_expires_at <= before + 10801
    assert access["session_exp"] == refresh["session_exp"] == result.session_expires_at
    assert access["exp"] <= result.session_expires_at
    assert refresh["exp"] == result.session_expires_at
    assert result.user.username == person.username


def test_refresh_after_two_hours_keeps_original_deadline():
    service = AuthService.__new__(AuthService)
    person = user()
    service.user_repo = SimpleNamespace(get_by_id=AsyncMock(return_value=person))
    initial = service._issue_tokens(person)
    later = initial.session_expires_at - 3600
    with (patch("app.core.security.datetime", clock_at(later)),
          patch("app.services.auth_service.time.time", return_value=later)):
        refreshed = complete(service.refresh_tokens(initial.refresh_token))
    assert refreshed.session_expires_at == initial.session_expires_at
    assert jwt.get_unverified_claims(refreshed.access_token)["exp"] == initial.session_expires_at
    assert jwt.get_unverified_claims(refreshed.refresh_token)["exp"] == initial.session_expires_at
    assert refreshed.expires_in == 3600


def test_session_deadline_rejects_access_and_refresh_even_if_exp_is_later():
    now = int(datetime.now(timezone.utc).timestamp())
    for token_type in ["access", "refresh"]:
        token = jwt.encode({"sub": "user", "type": token_type, "exp": now + 3600, "session_exp": now - 1},
                           security.settings.effective_jwt_secret, algorithm=security.settings.jwt_algorithm)
        with pytest.raises(JWTError):
            security.decode_token(token)


def test_refresh_is_denied_at_exact_session_deadline():
    service = AuthService.__new__(AuthService)
    service.user_repo = SimpleNamespace(get_by_id=AsyncMock(return_value=user()))
    initial = service._issue_tokens(user())
    with patch("app.core.security.datetime", clock_at(initial.session_expires_at)):
        with pytest.raises(UnauthorizedException):
            complete(service.refresh_tokens(initial.refresh_token))
    service.user_repo.get_by_id.assert_not_awaited()


def test_legacy_unbounded_tokens_require_sign_in_again():
    token = jwt.encode({"sub": "user", "type": "refresh", "exp": datetime.now(timezone.utc) + timedelta(days=7)},
                       security.settings.effective_jwt_secret, algorithm=security.settings.jwt_algorithm)
    assert security.verify_refresh_token(token) is None


def test_access_token_cannot_be_used_to_refresh():
    service = AuthService.__new__(AuthService)
    with pytest.raises(UnauthorizedException):
        complete(service.refresh_tokens(security.create_access_token({"sub": "user"})))
