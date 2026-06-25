"""Authentication service: login, PIN verify, refresh, logout, device register."""
import secrets
import uuid as _uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from core import errors, config_service
from core.security import (
    verify_password, verify_pin, sign_jwt, random_token_urlsafe,
    hash_token, decrypt_secret,
)
from models.user_models import (
    User, Device, RefreshToken, TokenBlacklist,
)
from models.tenant import Outlet
from models.config_models import Credential
from schemas import TokenResponse, UserSummary


class AuthService:
    """Layered service orchestrating auth flows. Does not access DB except via repos."""

    def __init__(self, db: Session):
        self.db = db

    # --- helpers ---
    def _resolve_private_key(self, jwt_key) -> bytes:
        """Look up encrypted private key for jwt_key by its private_key_ref."""
        cred = (
            self.db.query(Credential)
            .filter(
                Credential.integration_code == "JWT",
                Credential.secret_name == jwt_key.private_key_ref,
                Credential.is_active.is_(True),
            )
            .first()
        )
        if cred is None or cred.secret_ciphertext is None:
            raise errors.APIError(500, "JWT_KEY_MISSING", "Active JWT private key not found")
        aad = f"JWT:{jwt_key.private_key_ref}".encode("utf-8")
        return decrypt_secret(bytes(cred.secret_ciphertext), aad)

    def _issue_tokens(self, user: User, device_id: Optional[str]) -> TokenResponse:
        jwt_key = config_service.get_active_jwt_key(self.db)
        if jwt_key is None:
            raise errors.APIError(500, "JWT_KEY_MISSING", "No active signing key")
        private_pem = self._resolve_private_key(jwt_key)

        access_ttl = int(config_service.get_config(self.db, "auth.access_ttl_seconds", 900))
        refresh_ttl_days = int(config_service.get_config(self.db, "auth.refresh_ttl_days", 14))

        access_token = sign_jwt(
            private_pem,
            jwt_key.key_id,
            subject=user.id,
            ttl_seconds=access_ttl,
            extra_claims={"username": user.username, "tenant_id": user.tenant_id},
        )

        # Opaque refresh token (not a JWT)
        refresh_value = random_token_urlsafe(48)
        refresh_row = RefreshToken(
            user_id=user.id,
            device_id=device_id,
            token_hash=hash_token(refresh_value),
            family_id=str(_uuid.uuid4()),
            expires_at=datetime.now(timezone.utc) + timedelta(days=refresh_ttl_days),
        )
        self.db.add(refresh_row)
        self.db.commit()

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_value,
            expires_in=access_ttl,
        )

    def _user_summary(self, user: User) -> UserSummary:
        outlet_name: Optional[str] = None
        if user.default_outlet_id:
            outlet = self.db.query(Outlet).filter(Outlet.id == user.default_outlet_id).first()
            outlet_name = outlet.name if outlet else None
        return UserSummary(
            id=user.id,
            username=user.username,
            full_name=user.full_name,
            outlet_id=user.default_outlet_id,
            outlet_name=outlet_name,
            has_pin=user.pin_hash is not None,
        )

    # --- public API ---
    def login(self, tenant_id: str, username: str, password: str,
              device_uid: Optional[str], device_label: Optional[str]):
        user = (
            self.db.query(User)
            .filter(User.tenant_id == tenant_id, User.username == username)
            .first()
        )
        if not user or not user.is_active:
            raise errors.unauthorized("Username atau password salah")
        if not verify_password(password, user.password_hash):
            raise errors.unauthorized("Username atau password salah")

        device_db_id: Optional[str] = None
        if device_uid:
            device_db_id = self._register_device(tenant_id, user.id, device_uid, device_label)

        tokens = self._issue_tokens(user, device_db_id)
        return self._user_summary(user), tokens

    def verify_pin_and_issue(self, tenant_id: str, user_id: str, pin: str,
                             device_uid: Optional[str], device_label: Optional[str]):
        user = (
            self.db.query(User)
            .filter(User.tenant_id == tenant_id, User.id == user_id)
            .first()
        )
        if not user or not user.is_active or not user.pin_hash:
            raise errors.unauthorized("PIN tidak valid")
        if not verify_pin(pin, user.pin_hash):
            raise errors.unauthorized("PIN tidak valid")

        device_db_id: Optional[str] = None
        if device_uid:
            device_db_id = self._register_device(tenant_id, user.id, device_uid, device_label)

        tokens = self._issue_tokens(user, device_db_id)
        return self._user_summary(user), tokens

    def refresh(self, refresh_token_value: str) -> TokenResponse:
        token_hash_val = hash_token(refresh_token_value)
        rt = self.db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash_val).first()
        if rt is None:
            raise errors.unauthorized("Refresh token tidak valid", "REFRESH_INVALID")
        now = datetime.now(timezone.utc)
        if rt.expires_at < now or rt.revoked:
            raise errors.unauthorized("Refresh token expired", "REFRESH_EXPIRED")
        if rt.rotated:
            # Reuse detection — revoke entire family
            self.db.query(RefreshToken).filter(RefreshToken.family_id == rt.family_id) \
                .update({"revoked": True})
            self.db.commit()
            raise errors.unauthorized("Refresh token reuse detected", "REFRESH_REUSED")

        user = self.db.query(User).filter(User.id == rt.user_id).first()
        if not user or not user.is_active:
            raise errors.unauthorized("User tidak aktif", "USER_INACTIVE")

        # Issue new tokens within same family
        jwt_key = config_service.get_active_jwt_key(self.db)
        private_pem = self._resolve_private_key(jwt_key)
        access_ttl = int(config_service.get_config(self.db, "auth.access_ttl_seconds", 900))
        refresh_ttl_days = int(config_service.get_config(self.db, "auth.refresh_ttl_days", 14))

        access_token = sign_jwt(
            private_pem,
            jwt_key.key_id,
            subject=user.id,
            ttl_seconds=access_ttl,
            extra_claims={"username": user.username, "tenant_id": user.tenant_id},
        )
        new_value = random_token_urlsafe(48)
        new_rt = RefreshToken(
            user_id=user.id,
            device_id=rt.device_id,
            token_hash=hash_token(new_value),
            family_id=rt.family_id,
            expires_at=now + timedelta(days=refresh_ttl_days),
        )
        self.db.add(new_rt)
        rt.rotated = True
        self.db.commit()
        return TokenResponse(access_token=access_token, refresh_token=new_value, expires_in=access_ttl)

    def logout(self, user_id: str, jti: Optional[str], jti_exp: Optional[datetime],
               refresh_token: Optional[str] = None) -> None:
        if jti and jti_exp:
            self.db.add(TokenBlacklist(jti=jti, expires_at=jti_exp))
        if refresh_token:
            rt = self.db.query(RefreshToken).filter(
                RefreshToken.token_hash == hash_token(refresh_token)
            ).first()
            if rt:
                self.db.query(RefreshToken).filter(RefreshToken.family_id == rt.family_id) \
                    .update({"revoked": True})
        self.db.commit()

    def _register_device(self, tenant_id: str, user_id: str,
                          device_uid: str, label: Optional[str]) -> str:
        device = (
            self.db.query(Device)
            .filter(Device.tenant_id == tenant_id, Device.device_uid == device_uid)
            .first()
        )
        now = datetime.now(timezone.utc)
        if device is None:
            device = Device(
                tenant_id=tenant_id,
                device_uid=device_uid,
                label=label,
                user_id=user_id,
                last_seen_at=now,
            )
            self.db.add(device)
        else:
            device.user_id = user_id
            device.label = label or device.label
            device.last_seen_at = now
        self.db.commit()
        self.db.refresh(device)
        return device.id
