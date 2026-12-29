from models import VaultFile, FilePermission, User
from datetime import datetime
from sqlalchemy import select

MAX_SIZE = 5 * 1024 * 1024

def upload_file(session, actor_user_id: int, filename: str, content: bytes, folder_path: str = "/") -> int:

    if not content or len(content) == 0:
        raise ValueError("Empty file")

    if len(content) > MAX_SIZE:
        raise ValueError("The file is too large")

    if not filename or filename.strip() == "":
        raise ValueError("Invalid filename")

    file = VaultFile(
        owner_id=actor_user_id,
        original_name=filename,
        folder_path=folder_path,
        content=content,
        size_bytes=len(content),
        uploaded_at=datetime.now()
    )

    session.add(file)
    session.commit()

    return file.id



def get_my_files(session,actor_user_id: int) -> list[dict]:

    stmt = select(VaultFile.id, VaultFile.original_name,
                  VaultFile.folder_path, VaultFile.size_bytes,
                  VaultFile.uploaded_at).where(
        VaultFile.owner_id == actor_user_id)

    files = session.execute(stmt).all()

    files_list = []
    for file in files:
        file_dict = {
            "file_id": file.id,
            "original_name": file.original_name,
            "folder_path": file.folder_path,
            "size_bytes": file.size_bytes,
            "uploaded_at": file.uploaded_at
        }
        files_list.append(file_dict)

    return files_list


def download_file(actor_user_id: int, file_id: int,session) -> bytes:
    owner_id = session.execute(select(VaultFile.owner_id).where(VaultFile.id == file_id)).scalar_one_or_none()

    stmt = select(FilePermission.can_download).where(FilePermission.user_id == actor_user_id , FilePermission.file_id == file_id)

    permission = session.execute(stmt).scalar_one_or_none()

    if actor_user_id != owner_id:
        if not permission   :
            raise PermissionError("No download permission")

    file = session.execute(select(VaultFile).where(VaultFile.id == file_id)).scalar_one_or_none()

    if not file:
        raise FileNotFoundError("File not found")

    return file.content

def get_file_permissions(actor_user_id: int, file_id: int,session) -> list[dict]:
    owner_id = session.execute(select(VaultFile.owner_id).where(VaultFile.id == file_id)).scalar_one_or_none()
    if owner_id != actor_user_id:
        raise PermissionError("Can't Get Access: you are not the owner of the file")

    users = session.execute(select(User.username, FilePermission)
                            .join(User,FilePermission.user_id == User.id)
                            .where(FilePermission.file_id == file_id)).all()
    permissions = []
    for user in users:
        permissions.append({"Username": user.username,
                            "can_download": user.can_download,
                            "can_edit": user.can_edit,
                            "can_delete": user.can_delete,
                            "can_view": user.can_view}
                           )
    return permissions


def delete_file(actor_user_id: int, file_id: int,session) -> None:

    owner_id = session.execute(select(VaultFile.owner_id).where(VaultFile.id == file_id)).scalar_one_or_none()

    delete_permission = session.execute(select(FilePermission.can_delete)
                        .where(FilePermission.user_id == actor_user_id , FilePermission.file_id == file_id)).scalar_one_or_none()

    if owner_id != actor_user_id:
        if not delete_permission:
            raise PermissionError("Error: No delete permission")

    file =  session.execute(select(VaultFile).where(VaultFile.id == file_id)).scalar_one_or_none()

    if not file:
        raise FileNotFoundError("File not found")

    session.delete(file)
    session.commit()

def rename_file(actor_user_id: int,new_file_name: str, file_id: int,session) -> None:
    owner_id = session.execute(select(VaultFile.owner_id).where(VaultFile.id == file_id)).scalar_one_or_none()

    edit_permission = session.execute(select(FilePermission.can_edit).where(FilePermission.user_id == actor_user_id, FilePermission.file_id == file_id)).scalar_one_or_none()

    if owner_id != actor_user_id:
        if not edit_permission:
            raise PermissionError("Error: No edit permission")

    file = session.execute(select(VaultFile).where(VaultFile.id == file_id)).scalar_one_or_none()

    if not file:
        raise FileNotFoundError("File not found")

    file.original_name = new_file_name

    session.commite()



