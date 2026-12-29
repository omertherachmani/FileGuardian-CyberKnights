from sqlalchemy import select
from sqlalchemy.orm import Session

from models import FilePermission, User, VaultFile


def get_permission(session: Session, file_id: int,
                   user_id: int) -> FilePermission | None:
    stmt = select(FilePermission).where(
        FilePermission.file_id == file_id,
        FilePermission.user_id == user_id,
    )

    return session.execute(stmt).scalar_one_or_none()


def get_file_owner_id(session: Session, file_id: int) -> int | None:
    stmt = select(VaultFile.owner_id).where(VaultFile.id == file_id)

    return session.execute(stmt).scalar_one_or_none()


def list_file_permissions(session: Session, file_id: int) -> list:
    stmt = (
        select(
            User.username,
            FilePermission.can_view,
            FilePermission.can_download,
            FilePermission.can_edit,
            FilePermission.can_delete,
        )
        .join(FilePermission, User.id == FilePermission.user_id)
        .where(FilePermission.file_id == file_id)
        .order_by(User.username)
    )

    return session.execute(stmt).all()


def get_user_by_username(session: Session, username: str) -> User | None:
    stmt = select(User).where(User.username == username)

    return session.execute(stmt).scalar_one_or_none()


def add_permission(session: Session, file_id: int, user_id: int,
                   can_view: bool, can_download: bool,
                   can_edit: bool, can_delete: bool) -> FilePermission:
    permission = FilePermission(
        file_id=file_id,
        user_id=user_id,
        can_view=can_view,
        can_download=can_download,
        can_edit=can_edit,
        can_delete=can_delete,
    )
    session.add(permission)
    session.flush()

    return permission


def delete_permission(session: Session, permission: FilePermission) -> None:
    session.delete(permission)
    session.flush()


def list_shared_with_user(session: Session, user_id: int) -> list:
    stmt = (
        select(
            VaultFile.id,
            VaultFile.original_name,
            VaultFile.folder_path,
            VaultFile.size_bytes,
            VaultFile.uploaded_at,
            User.username,
            FilePermission.can_view,
            FilePermission.can_download,
            FilePermission.can_edit,
            FilePermission.can_delete,
        )
        .select_from(FilePermission)
        .join(VaultFile, VaultFile.id == FilePermission.file_id)
        .join(User, User.id == VaultFile.owner_id)
        .where(
            FilePermission.user_id == user_id,
            FilePermission.can_view.is_(True),
            VaultFile.owner_id != user_id,
        )
        .order_by(VaultFile.original_name)
    )

    return session.execute(stmt).all()
