from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer,
    LargeBinary, String, UniqueConstraint,
)
from sqlalchemy.orm import relationship

from database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    # קבצים שהמשתמש הוא הבעלים שלהם
    files = relationship("VaultFile", back_populates="owner")
    # הרשאות שהוענקו למשתמש. מחיקת משתמש מוחקת גם אותן
    permissions = relationship("FilePermission", back_populates="user",
                               cascade="all, delete-orphan")


class VaultFile(Base):
    MAX_SIZE = 5 * 1024 * 1024

    __tablename__ = "files"

    id = Column(Integer, primary_key=True, autoincrement=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    original_name = Column(String(255), nullable=False)
    folder_path = Column(String(500), nullable=False, default="/")
    content = Column(LargeBinary, nullable=False)
    size_bytes = Column(Integer, nullable=False)
    uploaded_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow,
                        onupdate=utcnow)

    __table_args__ = (
        CheckConstraint("size_bytes > 0", name="ck_file_size_positive"),
        CheckConstraint(f"size_bytes <= {MAX_SIZE}", name="ck_file_size_max"),
    )

    owner = relationship("User", back_populates="files")
    # מחיקת קובץ מוחקת גם את ההרשאות שלו
    permissions = relationship("FilePermission", back_populates="file",
                               cascade="all, delete-orphan")


class FilePermission(Base):
    __tablename__ = "file_permissions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    # מחיקת קובץ מוחקת את כל ההרשאות שלו
    file_id = Column(Integer, ForeignKey("files.id", ondelete="CASCADE"),
                     nullable=False)
    # מחיקת משתמש מוחקת את ההרשאות שלו
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"),
                     nullable=False)
    can_view = Column(Boolean, nullable=False, default=True)
    can_download = Column(Boolean, nullable=False, default=False)
    can_edit = Column(Boolean, nullable=False, default=False)
    can_delete = Column(Boolean, nullable=False, default=False)
    granted_at = Column(DateTime, nullable=False, default=utcnow)

    __table_args__ = (
        UniqueConstraint("file_id", "user_id", name="uq_file_user_permission"),
    )

    file = relationship("VaultFile", back_populates="permissions")
    user = relationship("User", back_populates="permissions")