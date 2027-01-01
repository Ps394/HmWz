"""Reusable SQLAlchemy types shared by HmWz persistence modules."""

from sqlalchemy import BigInteger, Integer, String
from sqlalchemy.dialects.postgresql import CITEXT

DiscordId = BigInteger().with_variant(Integer, "sqlite")
CaseInsensitiveText = String(255, collation="NOCASE").with_variant(
    CITEXT(), "postgresql"
)
