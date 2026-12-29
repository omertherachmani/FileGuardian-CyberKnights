from sqlalchemy import select
from models import VaultFile, FilePermission, User

def add_file_to_db(session, file_obj: VaultFile):
    session.add(file_obj)
    session.commit()
    return file_obj.id

def get_files_by_owner(session, actor_user_id: int):
    stmt = select(
        VaultFile.id, VaultFile.original_name,
        VaultFile.folder_path, VaultFile.size_bytes,
        VaultFile.uploaded_at
    ).where(VaultFile.owner_id == actor_user_id)
    return session.execute(stmt).all()

def get_file_by_id(session, file_id: int):
    return session.execute(
        select(VaultFile).where(VaultFile.id == file_id)
    ).scalar_one_or_none()

def get_specific_permission(session, user_id: int, file_id: int, permission_column):
    stmt = select(permission_column).where(
        FilePermission.user_id == user_id,
        FilePermission.file_id == file_id
    )
    return session.execute(stmt).scalar_one_or_none()

def get_permissions_with_users(session, file_id: int):
    stmt = (
        select(User.username, FilePermission)
        .join(User, FilePermission.user_id == User.id)
        .where(FilePermission.file_id == file_id)
    )
    return session.execute(stmt).all()

def delete_file_from_db(session, file_obj):
    session.delete(file_obj)
    session.commit()

def commit_changes(session):
    session.commit()