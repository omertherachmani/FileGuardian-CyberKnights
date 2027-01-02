from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session
from models import User, VaultFile, FilePermission


# 1. שליפת כל המשתמשים הפעילים
def get_active_users(session: Session):
    active_users = select(User.username).where(User.is_active == True)
    return session.execute(active_users).all()

def get_user_files(session: Session, owner_id: int):
    user_files = select(VaultFile.id, VaultFile.original_name, VaultFile.folder_path, VaultFile.size_bytes).where(VaultFile.owner_id == owner_id)
    return session.execute(user_files).all()

def get_files_in_folder(session: Session, folder_path: str):
    files_in_folder = select(VaultFile.id, VaultFile.original_name, VaultFile.owner_id, VaultFile.size_bytes).where(VaultFile.folder_path == folder_path)
    return session.execute(files_in_folder).all()

def get_users_allowed_to_download(session: Session, file_id: int):
    allowed_users = (
        select(User.id, User.username)
        .join(FilePermission, User.id == FilePermission.user_id)
        .where(
            FilePermission.file_id == file_id,
            FilePermission.Can_download == True
        )
    )
    return session.execute(allowed_users).all()

# 5. שליפת כל הקבצים שמשתמש יכול לצפות בהם (בעלים או הרשאת צפייה, ללא כפילויות)
def get_accessible_files(session: Session, user_id: int):
    accessible_files = (select(VaultFile.id, VaultFile.original_name, VaultFile.folder_path, VaultFile.size_bytes)
            .outerjoin(FilePermission, VaultFile.id == FilePermission.file_id)
            .where(
        or_(
            VaultFile.owner_id == user_id,
            (FilePermission.user_id == user_id) & (FilePermission.Can_view == True)))
            .distinct()
            )
    return session.execute(accessible_files).all()

# 6. ספירת כמות הקבצים שבבעלות כל משתמש (כולל משתמשים עם 0 קבצים)
def count_files_per_user(session: Session):
    file_count = (
        select(User.id, User.username, func.count(VaultFile.id).label("file_count"))
        .outerjoin(VaultFile, User.id == VaultFile.owner_id)
        .group_by(User.id, User.username)
    )
    return session.execute(file_count).all()