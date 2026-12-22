"""User entity and credential helpers."""

import hashlib
import hmac
import re
from datetime import datetime

from database import db
from werkzeug.security import check_password_hash, generate_password_hash

_LEGACY_MD5 = re.compile(r"^[0-9a-fA-F]{32}$")


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(50), default="user")
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        """Return the public user representation; never expose credentials."""
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "role": self.role,
            "active": self.active,
            "created_at": str(self.created_at),
        }

    def set_password(self, pwd):
        if not isinstance(pwd, str):
            raise TypeError("Password must be a string")
        self.password = generate_password_hash(pwd)

    def check_password(self, pwd):
        if not isinstance(pwd, str) or not isinstance(self.password, str):
            return False
        if _LEGACY_MD5.fullmatch(self.password):
            legacy_digest = hashlib.md5(pwd.encode("utf-8")).hexdigest()
            return hmac.compare_digest(self.password.lower(), legacy_digest)
        try:
            return check_password_hash(self.password, pwd)
        except (ValueError, TypeError):
            return False

    def password_needs_rehash(self):
        """Identify legacy hashes for gradual migration after successful login."""
        return isinstance(self.password, str) and bool(_LEGACY_MD5.fullmatch(self.password))

    def is_admin(self):
        return self.role == "admin"
