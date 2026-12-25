from models import VaultFile, FilePermission
from pathlib import Path
from folder_utils import normalize_folder_path
from datetime import datetime
from sqlalchemy import select

MAX_SIZE = 5 * 1024 * 1024

def upload_file(session, owner_id, source_path, folder_path="/"):
    normalized_folder_path = normalize_folder_path(folder_path)
    source = Path(source_path)
    if not source.is_file():
        raise FileNotFoundError("File not found")
    raw = source.read_bytes()

    if len(raw) == 0:
        raise ValueError("Empty file")
    if len(raw) > MAX_SIZE:
        raise ValueError("The file is too large")
    file = VaultFile(owner_id = owner_id, original_name = source.name, folder_path = normalized_folder_path, content =raw,
                     size_bytes =len(raw), uploaded_at = datetime.now())

    session.add(file)
    session.flush()
    return file.id


def download_file(session,file_id, actor_user_id):
    file = session.get(VaultFile, file_id)
    if not file:
        raise FileNotFoundError("File not found")

    if file.owner_id != actor_user_id:
        permissions = session.execute(select(FilePermission).where(FilePermission.file_id == file_id, FilePermission.user_id == actor_user_id)).scalar_one_or_none()
        if not permissions or permissions.can_download == False:
            raise PermissionError(f"User: {actor_user_id} does not have permission to download this file")

    return file.content



def rename_file(session,file_id,new_file_name,actor_user_id):
    file = session.get(VaultFile, file_id)
    if not file:
        raise FileNotFoundError("File not found")

    if file.owner_id != actor_user_id:
        permissions = session.execute(select(FilePermission).where(FilePermission.file_id == file_id,
                                                                   FilePermission.user_id == actor_user_id)).scalar_one_or_none()
        if not permissions or permissions.can_edit == False:
            raise PermissionError(f"User: {actor_user_id} does not have permission to edit this file")


    file.original_name = new_file_name
    file.updated_at = datetime.now()
    session.add(file)
    session.flush()

def move_file(session,file_id,new_folder_path,actor_user_id):
    file = session.get(VaultFile, file_id)

    if not file:
        raise FileNotFoundError("File not found")

    new_normalized_folder_path = normalize_folder_path(new_folder_path)
    if file.owner_id != actor_user_id:
        permissions = session.execute(select(FilePermission).where(FilePermission.file_id == file_id,
                                                                   FilePermission.user_id == actor_user_id)).scalar_one_or_none()
        if not permissions or permissions.can_edit == False:
            raise PermissionError(f"User: {actor_user_id} does not have permission to edit this file")

    file.folder_path = new_normalized_folder_path
    file.updated_at = datetime.now()
    session.add(file)
    session.flush()

def delete_file(session,file_id,actor_user_id):
    file = session.get(VaultFile, file_id)
    if not file:
        raise FileNotFoundError("File not found")

    if file.owner_id != actor_user_id:
        permissions = session.execute(select(FilePermission).where(FilePermission.file_id == file_id,
                                                                   FilePermission.user_id == actor_user_id)).scalar_one_or_none()
        if not permissions or permissions.can_delete == False:
            raise PermissionError(f"User: {actor_user_id} does not have permission to delete this file")

    session.delete(file)
    session.flush()