"""Opaque bearer-token issuance, lookup, and revocation."""

import hashlib
import secrets
from datetime import datetime, timedelta

from flask import current_app

from database import db
from models.auth_token import AuthToken
from models.user import User


def token_digest(raw_token):
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_token(user_id):
    """Persist token metadata and return the raw bearer token exactly once."""
    raw_token = secrets.token_urlsafe(32)
    try:
        ttl_seconds = int(current_app.config.get("AUTH_TOKEN_TTL_SECONDS", 3600))
    except (TypeError, ValueError, OverflowError):
        ttl_seconds = 3600
    ttl_seconds = max(1, ttl_seconds)
    now = datetime.utcnow()
    record = AuthToken(
        user_id=user_id,
        token_digest=token_digest(raw_token),
        created_at=now,
        expires_at=now + timedelta(seconds=ttl_seconds),
    )
    db.session.add(record)
    db.session.commit()
    return raw_token


def find_valid_token(raw_token):
    """Return the current account and token row for a valid, unrevoked token."""
    if not isinstance(raw_token, str) or not raw_token:
        return None, None
    record = AuthToken.query.filter_by(token_digest=token_digest(raw_token)).first()
    now = datetime.utcnow()
    if record is None or record.revoked_at is not None or record.expires_at <= now:
        return None, None
    user = db.session.get(User, record.user_id)
    if user is None:
        return None, None
    return user, record


def revoke_token(token_id):
    record = db.session.get(AuthToken, token_id)
    if record is None:
        return False
    if record.revoked_at is None:
        record.revoked_at = datetime.utcnow()
    db.session.commit()
    return True


def revoke_user_tokens(user_id):
    """Revoke every live token in the caller's current transaction."""
    return AuthToken.query.filter_by(user_id=user_id, revoked_at=None).update(
        {AuthToken.revoked_at: datetime.utcnow()}, synchronize_session=False
    )
