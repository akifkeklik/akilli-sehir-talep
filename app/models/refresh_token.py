from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class RefreshToken(Base):
    """Uzun ömürlü oturum anahtarı.

    Token'ın kendisi değil, SHA-256 özeti saklanır: veritabanı sızsa bile token'lar kullanılamaz.
    Her yenilemede eski kayıt iptal edilir ve aynı `family_id` ile yenisi yazılır (rotation).
    İptal edilmiş bir token tekrar gelirse bu, token'ın çalındığı anlamına gelir: aile toptan iptal edilir.
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # Aynı girişten türeyen token zinciri; logout ve hırsızlık tespitinde birlikte iptal edilir.
    family_id: Mapped[str] = mapped_column(String(32), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    def __repr__(self) -> str:
        return f"<RefreshToken user={self.user_id} family={self.family_id} revoked={self.revoked_at is not None}>"
