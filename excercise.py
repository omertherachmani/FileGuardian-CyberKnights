import tempfile
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database import Base, SessionLocal, engine
from file_operations import (
    delete_file, download_file, move_file, rename_file, upload_file,
)
from models import FilePermission, VaultFile
from performance import sha256_hex
from permission_operations import grant_permission
from queries import (
    count_files_per_user, get_accessible_files, get_active_users,
    get_files_in_folder, get_user_files, get_users_allowed_to_download,
)
from user_operations import create_user

HASHES = {
    "Gabriel": "fd96adf871ecf3ceae71a4ec03cf6365:e73a4a60392a408ad374f0684ad894201774a082725fba43ca23c9e8a5492ed4730508dbbca3c863e476891490c158ef04e11268b955fc8860a02642b4571a60",
    "EliMelech": "ed5e37cd6c6bfa569b77a5c8090e36da:e07ef1915c605cd37bad740588df81e577cd53197ea83a54c9f52264f38da6f66d2a1e714da6a804ea7a977f7351efe14947a1aed192e2f9099aae3a4c6c3508",
    "Nissim": "428c2e5c8f70393677ce88bbaed4523a:5cc7fb0337be173d891f6d041e7fdcb5aeda88743d602401e394b3b2a6978a896ca60c88fdb7ecb3ef1c96c02ad91333aaf81629d4a167a73c8739f167f508d7",
    "Benzi": "c730e0722b60073d527d22540f5b02ef:4d470394493016554b24202d2b07d7110c77dd9ec08f47c9fc2d99178ab99e35d05dd62aafcea9c674d5e0405a78327803a997be9b4609d00792c38a81bca9d2",
}

SAMPLE_FILES = [
    ("Gabriel", "notes.txt", b"Gabriel study notes", "/לימודים/"),
    ("Gabriel", "report.txt", b"Quarterly report draft", "/לימודים/פייתון/"),
    ("EliMelech", "image.png", b"\x89PNG fake image bytes", "/תמונות/"),
    ("Nissim", "readme.txt", b"Read me first", "/"),
    ("Nissim", "data.csv", b"id,name\n1,test\n", "/נתונים/"),
    ("Benzi", "photo.jpg", b"\xff\xd8 fake jpeg bytes", "/תמונות/"),
]

GRANTS = [
    (0, "EliMelech", dict(can_download=True)),
    (0, "Nissim", dict()),
    (1, "Benzi", dict(can_download=True, can_edit=True, can_delete=True)),
    (2, "Gabriel", dict(can_download=True)),
    (3, "EliMelech", dict(can_edit=True)),
    (4, "Benzi", dict(can_delete=True)),
]


def reset_database() -> None:
    """
    מוחק את כל הטבלאות ויוצר אותן מחדש, כדי שכל הרצה של התרגיל תתחיל מבסיס
    נתונים ריק ולא תיכשל על שם משתמש כפול. הפונקציה מיועדת לתרגיל בלבד,
    ואין להריץ אותה על בסיס נתונים שיש בו נתונים אמיתיים.
    """
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def create_users(session: Session) -> dict:
    """
    משימה 3: יוצר ארבעה משתמשים עם password_hash שהוכן מראש ומדפיס את ה-id
    האוטומטי של כל אחד. לא נשמרת אף סיסמה גלויה, והמילון שמוחזר ממפה שם
    משתמש לאובייקט ה-User כדי שהשלבים הבאים ישתמשו בו.
    """
    users = {}

    for username, password_hash in HASHES.items():
        user = create_user(session, username, password_hash)
        users[username] = user
        print(f"user {user.id}: {username}")

    return users


def upload_files(session: Session, users: dict, workdir: Path) -> list:
    """
    משימה 3: כותב ששה קבצים קטנים לדיסק הזמני ומעלה כל אחד לבעלים שלו דרך
    upload_file, כ-BLOB בתוך ה-DB. מדפיס את ה-id של כל קובץ, בודק ש-size_bytes
    שווה ל-len(content) ומחזיר את רשימת הקבצים לפי סדר ההעלאה.
    """
    files = []

    for owner, name, content, folder in SAMPLE_FILES:
        source = workdir / name
        source.write_bytes(content)

        file_id = upload_file(session, users[owner].id, str(source), folder)
        file = session.get(VaultFile, file_id)

        assert file.size_bytes == len(file.content), \
            f"Error: size_bytes differs from len(content) for {name}"

        print(f"file {file.id}: {name} -> {file.folder_path} "
              f"(owner {owner}, {file.size_bytes} bytes)")
        files.append(file)

    return files


def grant_permissions(session: Session, users: dict, files: list) -> None:
    """
    משימה 3: מעניק שש הרשאות אישיות, כשהמעניק הוא תמיד הבעלים של הקובץ ואף
    זוג (קובץ, משתמש) אינו חוזר. ההרשאות מגוונות: צפייה בלבד, הורדה, עריכה,
    מחיקה והרשאה מלאה, ומודפס ה-id של כל הרשאה.
    """
    for file_index, target_name, flags in GRANTS:
        file = files[file_index]

        permission = grant_permission(
            session,
            actor_user_id=file.owner_id,
            file_id=file.id,
            target_user_id=users[target_name].id,
            **flags,
        )

        print(f"permission {permission.id}: file {file.id} -> {target_name}")


def download_and_verify(session: Session, users: dict, files: list,
                        workdir: Path) -> None:
    """
    משימה 5 ב' ומשימה 8 ג': מוריד קובץ בעזרת הרשאה, כותב את הבתים לדיסק
    במצב wb ובודק עם SHA-256 שהם זהים למקור. בנוסף מוכיח שמשתמש בלי הרשאת
    הורדה נחסם, ושההורדה לא מתאפשרת על סמך מזהה הקובץ בלבד.
    """
    file = files[0]
    content = download_file(session, file.id, users["EliMelech"].id)

    restored = workdir / "restored.bin"
    restored.write_bytes(content)

    original_hash = sha256_hex(SAMPLE_FILES[0][2])
    restored_hash = sha256_hex(restored.read_bytes())

    assert original_hash == restored_hash, "Error: restored file differs"
    print(f"download by EliMelech OK, SHA-256 match: {restored_hash[:16]}...")

    try:
        download_file(session, file.id, users["Benzi"].id)
    except PermissionError as error:
        print(f"download by Benzi blocked: {error}")


def update_and_delete(session: Session, users: dict, files: list) -> None:
    """
    משימה 5 ג'-ה': משנה שם קובץ, מעביר קובץ לתיקייה לוגית אחרת על ידי עדכון
    folder_path בלבד, ומוחק קובץ שיש לו הרשאות. מדפיס את מספר ההרשאות לפני
    ואחרי המחיקה כדי להוכיח שההרשאות של הקובץ נמחקו איתו.
    """
    rename_file(session, files[0].id, "notes_v2.txt", users["Gabriel"].id)
    print(f"renamed file {files[0].id} -> {files[0].original_name}")

    move_file(session, files[1].id, "\\ארכיון\\ 2026 ", users["Gabriel"].id)
    print(f"moved file {files[1].id} -> {files[1].folder_path}")

    before = session.scalar(select(func.count(FilePermission.id)))
    delete_file(session, files[2].id, users["EliMelech"].id)
    after = session.scalar(select(func.count(FilePermission.id)))

    print(f"deleted file {files[2].id}; permissions {before} -> {after}")


def run_queries(session: Session, users: dict) -> None:
    """
    משימה 4: מריץ את ששת שאילתות ה-READ ומדפיס את התוצאות. כל השאילתות
    מחזירות מטא-דאטה בלבד ולא טוענות את ה-BLOB מהדיסק.
    """
    gabriel = users["Gabriel"].id
    benzi = users["Benzi"].id

    print("1. active users:", get_active_users(session))
    print("2. Gabriel's files:", get_user_files(session, gabriel))
    print("3. files in /לימודים/:", get_files_in_folder(session, "/לימודים/"))
    print("4. can download file 1:",
          get_users_allowed_to_download(session, 1))
    print("5. Benzi can view:", get_accessible_files(session, benzi))
    print("6. files per owner:", count_files_per_user(session))


def main() -> None:
    """
    מריץ את התרגיל כולו על בסיס נתונים חדש: משתמשים, קבצים, הרשאות, הורדה,
    עדכון ומחיקה ושאילתות, וביצוע commit בסוף. כל הקבצים נוצרים בתיקייה
    זמנית ונמחקים בסיום, ולא נשמר שום קובץ בתיקיות השרת.
    """
    reset_database()

    with tempfile.TemporaryDirectory() as temp_dir:
        workdir = Path(temp_dir)

        with SessionLocal() as session:
            print("--- users ---")
            users = create_users(session)

            print("--- files ---")
            files = upload_files(session, users, workdir)

            print("--- permissions ---")
            grant_permissions(session, users, files)

            print("--- download ---")
            download_and_verify(session, users, files, workdir)

            print("--- update and delete ---")
            update_and_delete(session, users, files)

            print("--- queries ---")
            run_queries(session, users)

            session.commit()


if __name__ == "__main__":
    main()
