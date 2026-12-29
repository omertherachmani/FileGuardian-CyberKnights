from datetime import datetime
from models import VaultFile,FilePermission
from file_repository import *

MAX_SIZE = 5 * 1024 * 1024

def upload_file(session, actor_user_id: int, filename: str, content: bytes, folder_path: str = "/") -> int:
    if not content or len(content) == 0:
        raise ValueError("Empty file")

    if len(content) > MAX_SIZE:
        raise ValueError("The file is too large")

    if not filename or filename.strip() == "":
        raise ValueError("Invalid filename")

    file_obj = VaultFile(
        owner_id=actor_user_id,
        original_name=filename,
        folder_path=folder_path,
        content=content,
        size_bytes=len(content),
        uploaded_at=datetime.now()
    )

    return add_file_to_db(session, file_obj)


def get_my_files(session, actor_user_id: int) -> list[dict]:
    files = get_files_by_owner(session, actor_user_id)
    files_list = []
    for file in files:
        files_list.append({
            "file_id": file.id,
            "original_name": file.original_name,
            "folder_path": file.folder_path,
            "size_bytes": file.size_bytes,
            "uploaded_at": file.uploaded_at
        })
    return files_list


def download_file(actor_user_id: int, file_id: int, session) -> bytes:
    file = get_file_by_id(session, file_id)
    if not file:
        raise FileNotFoundError("File not found")

    if actor_user_id != file.owner_id:
        permission = get_specific_permission(session, actor_user_id, file_id, FilePermission.can_download)
        if not permission:
            raise PermissionError("No download permission")

    return file.content


def get_file_permissions(actor_user_id: int, file_id: int, session) -> list[dict]:
    file = get_file_by_id(session, file_id)
    if not file:
        raise FileNotFoundError("File not found")

    if file.owner_id != actor_user_id:
        raise PermissionError("Can't Get Access: you are not the owner of the file")

    users = get_permissions_with_users(session, file_id)
    permissions = []
    for row in users:
        username, perm = row
        permissions.append({
            "Username": username,
            "can_download": perm.can_download,
            "can_edit": perm.can_edit,
            "can_delete": perm.can_delete,
            "can_view": perm.can_view
        })
    return permissions


def delete_file(actor_user_id: int, file_id: int, session) -> None:
    file = get_file_by_id(session, file_id)
    if not file:
        raise FileNotFoundError("File not found")

    if actor_user_id != file.owner_id:
        delete_permission = get_specific_permission(session, actor_user_id, file_id, FilePermission.can_delete)
        if not delete_permission:
            raise PermissionError("Error: No delete permission")

    delete_file_from_db(session, file)


def rename_file(actor_user_id: int, new_file_name: str, file_id: int, session) -> None:

    if not new_file_name.strip():
        raise ValueError("Invalid new file name")

    file = get_file_by_id(session, file_id)
    if not file:
        raise FileNotFoundError("File not found")

    if actor_user_id != file.owner_id:
        edit_permission = get_specific_permission(session, actor_user_id, file_id, FilePermission.can_edit)
        if not edit_permission:
            raise PermissionError("Error: No edit permission")

    file.original_name = new_file_name
    commit_changes(session)