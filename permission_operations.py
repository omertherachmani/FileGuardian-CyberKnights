from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import FilePermission, User, VaultFile


def can_user_download(session: Session, file_id: int, user_id: int) -> bool:
    """
    בודק אם משתמש רשאי להוריד קובץ: הבעלים תמיד רשאי, ואחרים רק אם יש להם
    הרשאה עם can_download. קובץ שלא קיים או משתמש בלי שורת הרשאה מחזירים
    False, וכך הפונקציה אינה זורקת שגיאה ואינה משנה את ה-session.
    """
    file = session.get(VaultFile, file_id)

    if file is None:
        return False

    if file.owner_id == user_id:
        return True

    stmt = (
        select(FilePermission)
        .where(FilePermission.file_id == file_id)
        .where(FilePermission.user_id == user_id)
    )
    permission = session.execute(stmt).scalar_one_or_none()

    if permission is None:
        return False

    return permission.can_download


def grant_permission(session: Session, actor_user_id: int, file_id: int,
                     target_user_id: int, can_view: bool = True,
                     can_download: bool = False, can_edit: bool = False,
                     can_delete: bool = False) -> FilePermission:
    """
    מעניק למשתמש הרשאה על קובץ, ורק הבעלים רשאי להעניק. נבדקים לפי הסדר:
    שהקובץ קיים, שהמבצע הוא הבעלים ושהיעד קיים, פעיל ואינו הבעלים עצמו.
    הרשאה כפולה נחסמת על ידי UNIQUE ומובילה ל-rollback ול-ValueError.
    """
    file = session.get(VaultFile, file_id)

    if file is None:
        raise ValueError("File not found")

    if file.owner_id != actor_user_id:
        raise PermissionError("Only the owner can grant permissions")

    target = session.get(User, target_user_id)

    if target is None or not target.is_active:
        raise ValueError("User not found or inactive")

    if target_user_id == file.owner_id:
        raise ValueError("Owner already has full access")

    permission = FilePermission(
        file_id=file_id,
        user_id=target_user_id,
        can_view=can_view,
        can_download=can_download,
        can_edit=can_edit,
        can_delete=can_delete,
    )
    session.add(permission)

    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise ValueError("Permission already exists")

    return permission
