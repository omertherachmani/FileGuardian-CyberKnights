from models import VaultFile,FilePermission
from file_repository import *


MAX_SIZE = 5 * 1024 * 1024


def upload_file(session, actor_user_id: int, filename: str, content: bytes,
                folder_path: str = "/") -> int:
    """
    מעלה קובץ חדש (משימה 4) ומחזירה את מזהה הקובץ. ValueError אם הקובץ ריק,
    גדול מ-MAX_SIZE (5 MiB) או ששמו ריק. actor_user_id מגיע מהשרת בלבד. המזהה
    מוחזר רק אחרי commit, שנעשה ב-Repository.
    """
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
        size_bytes=len(content)
    )

    return add_file_to_db(session, file_obj)


def get_my_files(session, actor_user_id: int) -> list[dict]:
    """
    מחזירה את הקבצים שבבעלות המשתמש (משימה 5), בלי התוכן. כל פריט הוא מילון
    עם file_id, original_name, folder_path, size_bytes ו-uploaded_at (טקסט בפורמט
    ISO). אם אין קבצים מוחזרת רשימה ריקה.
    """
    files = get_files_by_owner(session, actor_user_id)

    files_list = []

    for file in files:
        files_list.append({
            "file_id": file.id,
            "original_name": file.original_name,
            "folder_path": file.folder_path,
            "size_bytes": file.size_bytes,
            "uploaded_at": file.uploaded_at.isoformat()
        })

    return files_list


def download_file(actor_user_id: int, file_id: int, session) -> bytes:
    """
    מחזירה את תוכן הקובץ (משימה 6). רשאים הבעלים ומי שיש לו can_download.
    FileNotFoundError אם הקובץ לא קיים, PermissionError אם אין הרשאה.
    """
    file = get_file_by_id(session, file_id)

    if not file:
        raise FileNotFoundError("File not found")

    if actor_user_id != file.owner_id:
        permission = get_specific_permission(session, actor_user_id, file_id,
                                             FilePermission.can_download)

        if not permission:
            raise PermissionError("No download permission")

    return file.content


def delete_file(actor_user_id: int, file_id: int, session) -> None:
    """
    מוחקת קובץ (משימה 8). רשאים הבעלים ומי שיש לו can_delete.
    FileNotFoundError אם הקובץ לא קיים, PermissionError אם אין הרשאה.
    """
    file = get_file_by_id(session, file_id)

    if not file:
        raise FileNotFoundError("File not found")

    if actor_user_id != file.owner_id:
        delete_permission = get_specific_permission(session, actor_user_id,
                                                    file_id,
                                                    FilePermission.can_delete)

        if not delete_permission:
            raise PermissionError("Error: No delete permission")

    delete_file_from_db(session, file)


def rename_file(actor_user_id: int, new_file_name: str, file_id: int,
                session) -> None:
    """
    משנה את שם הקובץ (משימה 8). רשאים הבעלים ומי שיש לו can_edit. המזהה והתוכן
    לא משתנים. FileNotFoundError אם הקובץ לא קיים, PermissionError אם אין
    הרשאה.
    """
    file = get_file_by_id(session, file_id)

    if not file:
        raise FileNotFoundError("File not found")

    if actor_user_id != file.owner_id:
        edit_permission = get_specific_permission(session, actor_user_id,
                                                  file_id,
                                                  FilePermission.can_edit)

        if not edit_permission:
            raise PermissionError("Error: No edit permission")

    if not new_file_name.strip():
        raise ValueError("Invalid filename")

    file.original_name = new_file_name
    commit_changes(session)