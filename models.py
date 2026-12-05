from sqlalchemy import Column, Integer, String, LargeBinary, ForeignKey, DateTime, Boolean, UniqueConstraint, \
    CheckConstraint
from sqlalchemy.orm import relationship

from database import Base

class VaultFile(Base):
    MAX_SIZE = 5 * 1024 * 1024

    __tablename__ = "files"

    id = Column(Integer, primary_key = True, autoincrement = True)

    owner_id = Column(Integer, ForeignKey("users.id"), nullable = False)

    original_name = Column(String(255), nullable = False)

    folder_path = Column(String(500), nullable = False, default = "/")

    content = Column(LargeBinary, nullable = False)

    size_bytes = Column(Integer, nullable = False)

    uploaded_at  = Column(DateTime)

    updated_at = Column(DateTime)

    __table_args__ = (
        CheckConstraint("size_bytes > 0", name="ck_file_size_positive"),
        CheckConstraint(f"size_bytes <= {MAX_SIZE}", name="ck_file_size_max"),
    )

    owner = relationship("User", back_populates="files")

    permissions = relationship("FilePermission", back_populates="file", cascade="all, delete-orphan")


class User(Base):

    __tablename__ = "users"

    id = Column(Integer, primary_key = True, autoincrement = True)

    username = Column(String(255), unique=True, nullable=False)

    password_hash = Column(String(255), nullable=False)

    is_active = Column(Boolean)

    created_at = Column(DateTime)

    files = relationship("VaultFile", back_populates="owner")

    permissions = relationship("FilePermission", back_populates="user", cascade="all, delete-orphan")

class FilePermission(Base):

    __tablename__ = "file_permissions"

    id = Column(Integer, primary_key = True, autoincrement = True)

    file_id = Column(Integer, ForeignKey("files.id", ondelete="CASCADE"), nullable = False) #if a file is deleted, every permission of the file will be deleted

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable = False) #if a user is deleted, his permission will be gone also

    Can_view = Column(Boolean)

    Can_download = Column(Boolean)

    Can_edit = Column(Boolean)

    Can_delete = Column(Boolean)

    granted_at = Column(DateTime)

    __table_args__ = (
        UniqueConstraint("file_id", "user_id", name="uq_file_user_permission"),
    )

    file = relationship("VaultFile", back_populates="permissions")

    user = relationship("User", back_populates="permissions")