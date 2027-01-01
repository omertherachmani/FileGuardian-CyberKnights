from sqlalchemy import select
from models import VaultFile, FilePermission


def add_file_to_db(session, file_obj: VaultFile):
    """
    מוסיף את הקובץ לבסיס הנתונים, עושה commit ומחזיר את מזהה הקובץ. הבדיקות
    על השם והגודל נעשות בשירות לפני הקריאה.
    """
    session.add(file_obj)
    session.commit()

    return file_obj.id


def get_files_by_owner(session, actor_user_id: int):
    """
    שולפת את המטא-דאטה של הקבצים שבבעלות המשתמש: id, שם, תיקייה, גודל ותאריך
    העלאה. עמודת content אינה נטענת. ההמרה למילונים נעשית בשירות.
    """
    stmt = select(
        VaultFile.id, VaultFile.original_name,
        VaultFile.folder_path, VaultFile.size_bytes,
        VaultFile.uploaded_at
    ).where(VaultFile.owner_id == actor_user_id)

    return session.execute(stmt).all()


def get_file_by_id(session, file_id: int):
    """
    מחזיר את אובייקט הקובץ, או None אם הקובץ לא קיים. הפונקציה רק שולפת נתון
    ואינה בודקת הרשאה.
    """
    return session.execute(
        select(VaultFile).where(VaultFile.id == file_id)
    ).scalar_one_or_none()


def get_specific_permission(session, user_id: int, file_id: int,
                            permission_column):
    """
    מחזיר את ערכו של דגל הרשאה אחד (permission_column) של משתמש על קובץ, או
    None אם אין לו שורת הרשאה.
    """
    stmt = select(permission_column).where(
        FilePermission.user_id == user_id,
        FilePermission.file_id == file_id
    )

    return session.execute(stmt).scalar_one_or_none()


def delete_file_from_db(session, file_obj):
    """
    מוחק קובץ שכבר נשלף ועושה commit. אין כאן בדיקת הרשאה, והיא נעשית בשירות.
    """
    session.delete(file_obj)
    session.commit()


def commit_changes(session):
    """
    עושה commit לשינויים שנעשו ב-session. משמשת את rename_file.
    """
    session.commit()