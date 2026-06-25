"""User, Device, RBAC, RefreshToken, TokenBlacklist."""
from sqlalchemy import Column, String, Boolean, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID

from .base import Base, TimestampMixin, TenantMixin, uuid_str, utcnow


class User(Base, TimestampMixin, TenantMixin):
    __tablename__ = "app_user"
    __table_args__ = (UniqueConstraint("tenant_id", "username", name="uq_user_tenant_username"),)

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    username = Column(String(64), nullable=False)
    email = Column(String(128), nullable=True)
    full_name = Column(String(128), nullable=False)
    password_hash = Column(String(256), nullable=False)
    pin_hash = Column(String(256), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    default_outlet_id = Column(UUID(as_uuid=False), nullable=True)


class Device(Base, TimestampMixin, TenantMixin):
    __tablename__ = "device"
    __table_args__ = (UniqueConstraint("tenant_id", "device_uid", name="uq_device_uid"),)

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    device_uid = Column(String(128), nullable=False)
    label = Column(String(128), nullable=True)
    outlet_id = Column(UUID(as_uuid=False), nullable=True)
    user_id = Column(UUID(as_uuid=False), nullable=True)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)


class Role(Base, TimestampMixin, TenantMixin):
    __tablename__ = "role"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    code = Column(String(32), nullable=False)
    name = Column(String(64), nullable=False)


class Permission(Base, TimestampMixin):
    __tablename__ = "permission"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    code = Column(String(64), nullable=False, unique=True)
    description = Column(String(256), nullable=True)


class UserRole(Base):
    __tablename__ = "user_role"
    user_id = Column(UUID(as_uuid=False), ForeignKey("app_user.id"), primary_key=True)
    role_id = Column(UUID(as_uuid=False), ForeignKey("role.id"), primary_key=True)


class RolePermission(Base):
    __tablename__ = "role_permission"
    role_id = Column(UUID(as_uuid=False), ForeignKey("role.id"), primary_key=True)
    permission_id = Column(UUID(as_uuid=False), ForeignKey("permission.id"), primary_key=True)


class RefreshToken(Base):
    """Hashed refresh token with rotation/reuse detection."""
    __tablename__ = "refresh_token"
    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    user_id = Column(UUID(as_uuid=False), nullable=False, index=True)
    device_id = Column(UUID(as_uuid=False), nullable=True)
    token_hash = Column(String(128), nullable=False, unique=True, index=True)
    family_id = Column(UUID(as_uuid=False), nullable=False, index=True)
    rotated = Column(Boolean, nullable=False, default=False)
    revoked = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class TokenBlacklist(Base):
    """Blacklisted access tokens by jti, for logout."""
    __tablename__ = "token_blacklist"
    jti = Column(String(64), primary_key=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
