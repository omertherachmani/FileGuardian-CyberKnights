from sqlalchemy.orm import Session

import permission_repository
from models import VaultFile

VALID_PERMISSIONS = ("can_view", "can_download", "can_edit", "can_delete")


def require_permission(session: Session, file: VaultFile,
                       actor_user_id: int, permission_name: str) -> None:
    if permission_name not in VALID_PERMISSIONS:
        raise ValueError(f"Invalid permission name: {permission_name}")

    if file.owner_id == actor_user_id:
        return

    permission = permission_repository.get_permission(
        session, file_id=file.id, user_id=actor_user_id
    )

    if (permission is None
            or (permission_name == "can_view" and permission.can_view == False)
            or (permission_name == "can_download" and permission.can_download == False)
            or (permission_name == "can_edit" and permission.can_edit == False)
            or (permission_name == "can_delete" and permission.can_delete == False)):
        raise PermissionError("Permission denied")


def has_permission(session: Session, file: VaultFile,
                   actor_user_id: int, permission_name: str) -> bool:
    try:
        require_permission(session, file, actor_user_id, permission_name)
        return True

    except PermissionError:
        return False


def _require_owner(session: Session, actor_user_id: int,
                   file_id: int) -> int:
    owner_id = permission_repository.get_file_owner_id(session, file_id)

    if owner_id is None:
        raise FileNotFoundError("File not found")

    if owner_id != actor_user_id:
        raise PermissionError("Permission denied")

    return owner_id


def get_file_permissions(session: Session, actor_user_id: int,
                         file_id: int) -> list[dict]:
    _require_owner(session, actor_user_id, file_id)

    rows = permission_repository.list_file_permissions(session, file_id)

    return [
        {
            "username": row.username,
            "can_view": row.can_view,
            "can_download": row.can_download,
            "can_edit": row.can_edit,
            "can_delete": row.can_delete,
        }
        for row in rows
    ]


def share_file(session: Session, actor_user_id: int, file_id: int,
               target_username: str, permissions: dict) -> None:
    owner_id = _require_owner(session, actor_user_id, file_id)

    if not isinstance(permissions, dict):
        raise ValueError("permissions must be a dictionary")

    for name in permissions:
        if name not in VALID_PERMISSIONS:
            raise ValueError(f"Invalid permission name: {name}")

        value = permissions[name]

        if not isinstance(value, bool):
            raise ValueError(f"Permission {name} must be true or false")

    can_view = permissions.get("can_view", False)
    can_download = permissions.get("can_download", False)
    can_edit = permissions.get("can_edit", False)
    can_delete = permissions.get("can_delete", False)

    if can_view is False:
        raise ValueError("can_view is required (download, edit and delete "
                         "also require view)")

    target = permission_repository.get_user_by_username(session,
                                                         target_username)

    if target is None:
        raise ValueError("Target user not found or inactive")

    if target.is_active is False:
        raise ValueError("Target user not found or inactive")

    if target.id == owner_id:
        raise ValueError("Cannot share a file with its owner")

    existing = permission_repository.get_permission(
        session, file_id=file_id, user_id=target.id
    )

    if existing is not None:
        raise ValueError("Permission already exists, revoke it first")

    permission_repository.add_permission(
        session,
        file_id=file_id,
        user_id=target.id,
        can_view=can_view,
        can_download=can_download,
        can_edit=can_edit,
        can_delete=can_delete,
    )


def revoke_permission(session: Session, actor_user_id: int, file_id: int,
                      target_username: str) -> None:
    _require_owner(session, actor_user_id, file_id)

    target = permission_repository.get_user_by_username(session,
                                                        target_username)

    if target is None:
        raise ValueError("Target user not found")

    permission = permission_repository.get_permission(
        session, file_id=file_id, user_id=target.id
    )

    if permission is None:
        raise ValueError("Permission not found")

    permission_repository.delete_permission(session, permission)


def get_shared_with_me(session: Session, actor_user_id: int) -> list[dict]:
    rows = permission_repository.list_shared_with_user(session,
                                                       actor_user_id)

    shared_files = []

    for row in rows:
        shared_file = {
            "file_id": row.id,
            "original_name": row.original_name,
            "folder_path": row.folder_path,
            "size_bytes": row.size_bytes,
            "uploaded_at": row.uploaded_at.isoformat(),
            "owner_username": row.username,
            "can_view": row.can_view,
            "can_download": row.can_download,
            "can_edit": row.can_edit,
            "can_delete": row.can_delete,
        }
        shared_files.append(shared_file)

    return shared_files
