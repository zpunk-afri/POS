"""Configuration tables (§7): app_config, integration_config, credential, jwt_key."""
from sqlalchemy import Column, String, Boolean, LargeBinary, DateTime, UniqueConstraint, Text
from sqlalchemy.dialects.postgresql import UUID, JSONB

from .base import Base, TimestampMixin, uuid_str, utcnow


class AppConfig(Base, TimestampMixin):
    """Runtime non-secret config: TTLs, feature flags, tax rate, rounding."""
    __tablename__ = "app_config"
    __table_args__ = (UniqueConstraint("tenant_id", "config_key", "scope", name="uq_app_config"),)

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    tenant_id = Column(UUID(as_uuid=False), nullable=True, index=True)  # NULL = global
    config_key = Column(String(128), nullable=False, index=True)
    config_value = Column(Text, nullable=False)
    value_type = Column(String(16), nullable=False, default="string")  # string|int|bool|json
    scope = Column(String(16), nullable=False, default="global")        # global|tenant|outlet
    is_active = Column(Boolean, nullable=False, default=True)
    updated_by = Column(UUID(as_uuid=False), nullable=True)


class IntegrationConfig(Base, TimestampMixin):
    """Non-secret connection parameters for integrations (SNAP, WhatsApp, SMTP, EDC, PUSH)."""
    __tablename__ = "integration_config"
    __table_args__ = (UniqueConstraint("tenant_id", "code", "environment", name="uq_integration_config"),)

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    tenant_id = Column(UUID(as_uuid=False), nullable=True, index=True)
    code = Column(String(32), nullable=False, index=True)               # SNAP_QRIS|WHATSAPP|SMTP|EDC|PUSH
    display_name = Column(String(128), nullable=True)
    environment = Column(String(16), nullable=False, default="sandbox")  # sandbox|production
    base_url = Column(String(256), nullable=True)
    client_id = Column(String(128), nullable=True)
    channel_id = Column(String(128), nullable=True)
    partner_id = Column(String(128), nullable=True)
    endpoints = Column(JSONB, nullable=True)
    extra = Column(JSONB, nullable=True)
    enabled = Column(Boolean, nullable=False, default=False)
    updated_by = Column(UUID(as_uuid=False), nullable=True)


class Credential(Base):
    """Encrypted secrets (envelope encryption via AES-256-GCM). NEVER plaintext."""
    __tablename__ = "credential"
    __table_args__ = (
        UniqueConstraint("tenant_id", "integration_code", "secret_name", "is_active",
                         name="uq_credential_active"),
    )

    id = Column(UUID(as_uuid=False), primary_key=True, default=uuid_str)
    tenant_id = Column(UUID(as_uuid=False), nullable=True, index=True)
    integration_code = Column(String(32), nullable=False, index=True)
    secret_name = Column(String(64), nullable=False)         # client_secret|api_key|smtp_password|private_key_pem
    secret_ciphertext = Column(LargeBinary, nullable=True)   # nonce(12)||AES-GCM(ct+tag)
    kms_key_id = Column(String(128), nullable=True)
    secret_ref = Column(String(256), nullable=True)          # alt: external secret manager path
    alg = Column(String(32), nullable=False, default="AES-256-GCM")
    is_active = Column(Boolean, nullable=False, default=True)
    rotated_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class JwtKey(Base):
    """JWT key metadata. Private key encrypted via Credential or external KMS ref."""
    __tablename__ = "jwt_key"

    key_id = Column(String(64), primary_key=True)
    tenant_id = Column(UUID(as_uuid=False), nullable=True, index=True)
    alg = Column(String(16), nullable=False, default="RS256")
    public_key_pem = Column(Text, nullable=False)
    private_key_ref = Column(String(128), nullable=False)    # references Credential.secret_name
    status = Column(String(16), nullable=False, default="active")  # active|retiring|revoked
    not_before = Column(DateTime(timezone=True), nullable=True)
    not_after = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
