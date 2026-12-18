import hashlib
import os
import tempfile
import time
from pathlib import Path

from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from database import Base
from file_operations import delete_file, download_file, upload_file
from models import VaultFile
from queries import get_user_files
from user_operations import create_user

KIB = 1024
MIB = 1024 * 1024


def create_perf_engine(db_path: str) -> Engine:
    """
    יוצר מנוע SQLite נפרד לקובץ DB זמני עם כל הטבלאות, כדי שהמדידות לא
    ישנו את vault.db האמיתי. המנוע מפעיל PRAGMA foreign_keys=ON בכל חיבור,
    בדיוק כמו המנוע של הפרויקט.
    """
    engine = create_engine(f"sqlite:///{db_path}", echo=False)

    @event.listens_for(engine, "connect")
    def enable_fk(dbapi_connection, connection_record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)

    return engine


def get_db_size(db_path: str) -> int:
    """
    מחזיר את הגודל בבתים של קובץ בסיס הנתונים בדיסק.
    זה הגודל הפיזי שכולל עמודים, מבני אינדקס ושטח פנוי, ולא רק את התוכן
    שנשמר, ולכן הוא משמש להשוואה מול גודל הקובץ המקורי.
    """
    return os.path.getsize(db_path)


def sha256_hex(data: bytes) -> str:
    """
    מחשב ומחזיר את גיבוב SHA-256 של בתים בייצוג הקסדצימלי.
    שני רצפי בתים זהים תמיד נותנים אותו גיבוב, ולכן משווים בין הגיבוב של
    המקור לגיבוב של הקובץ שהורד כדי להוכיח שלא נפגע אף בית.
    """
    return hashlib.sha256(data).hexdigest()


def measure_one_mib(workdir: str) -> None:
    """
    משימה 8 א'-ד': שומר קובץ אקראי בגודל 1 MiB, מודד זמן שמירה ושליפה עם
    time.perf_counter, משווה את גודל vault.db לפני ואחרי ובודק בעזרת SHA-256
    שהקובץ שהורד זהה למקור. בסוף נמדד גם מה קורה לגודל הקובץ אחרי מחיקה.
    """
    db_path = os.path.join(workdir, "perf_one_mib.db")
    engine = create_perf_engine(db_path)

    raw = os.urandom(MIB)
    source = Path(workdir) / "one_mib.bin"
    source.write_bytes(raw)

    with Session(engine) as session:
        owner = create_user(session, "perf_user", "perf_hash")
        session.commit()
        owner_id = owner.id

    size_before = get_db_size(db_path)

    with Session(engine) as session:
        start = time.perf_counter()
        file_id = upload_file(session, owner_id, str(source))
        session.commit()
        save_seconds = time.perf_counter() - start

    size_after = get_db_size(db_path)

    with Session(engine) as session:
        start = time.perf_counter()
        restored = download_file(session, file_id, owner_id)
        load_seconds = time.perf_counter() - start

    original_hash = sha256_hex(raw)
    restored_hash = sha256_hex(restored)

    assert original_hash == restored_hash, "Error: restored bytes differ"

    growth = size_after - size_before
    overhead = growth - len(raw)

    print("=== Task 8 (a-d): 1 MiB file ===")
    print(f"Save time (upload + commit): {save_seconds * 1000:.2f} ms")
    print(f"Load time (download):        {load_seconds * 1000:.2f} ms")
    print(f"DB size before:              {size_before:,} bytes")
    print(f"DB size after:               {size_after:,} bytes")
    print(f"DB growth:                   {growth:,} bytes")
    print(f"Content size:                {len(raw):,} bytes")
    print(f"Overhead (growth - content): {overhead:,} bytes "
          f"({overhead / len(raw) * 100:.2f}%)")
    print(f"SHA-256 original: {original_hash}")
    print(f"SHA-256 restored: {restored_hash}")
    print("SHA-256 match: True")

    with Session(engine) as session:
        delete_file(session, file_id, owner_id)
        session.commit()

    size_after_delete = get_db_size(db_path)

    with engine.connect() as connection:
        connection.exec_driver_sql("VACUUM")

    size_after_vacuum = get_db_size(db_path)

    print(f"DB size after delete:        {size_after_delete:,} bytes")
    print(f"DB size after VACUUM:        {size_after_vacuum:,} bytes")
    print()
    print("Is the DB growth equal to the content size? Not necessarily:")
    print(" - SQLite grows in whole pages (4096 bytes by default), so the")
    print("   growth is always a multiple of the page size, while the content")
    print("   size usually is not. Equality here is a coincidence of rounding.")
    print(" - A BLOB larger than a page is split into overflow pages, each")
    print("   carrying a few bytes of linking overhead, and the first part of")
    print("   the BLOB stays inside the table's own page.")
    print(" - The row itself (name, path, timestamps) and the indexes add")
    print("   B-tree space on top of the BLOB. See the next table for sizes")
    print("   where the growth clearly differs from the content size.")
    print(" - Deleting the file does not shrink the file on disk: freed pages")
    print("   stay in the free list for reuse until VACUUM rebuilds the file.")
    print()

    engine.dispose()


def measure_size_sweep(workdir: str) -> None:
    """
    מודד זמן שמירה ושליפה וגם את גידול קובץ ה-DB עבור קבצים בגדלים שונים,
    מ-10 KiB עד 5 MiB. כך רואים איך גודל ה-BLOB משפיע על זמן התגובה, ומתי
    גידול הקובץ בדיסק שונה מגודל התוכן בגלל עמודים ומבני אינדקס.
    """
    db_path = os.path.join(workdir, "perf_sweep.db")
    engine = create_perf_engine(db_path)

    with Session(engine) as session:
        owner = create_user(session, "sweep_user", "sweep_hash")
        session.commit()
        owner_id = owner.id

    sizes = [10 * KIB, 100 * KIB, MIB, 5 * MIB]

    print("=== Advanced: save/load time and DB growth by BLOB size ===")
    print(f"{'size':>12} {'save (ms)':>12} {'load (ms)':>12} "
          f"{'DB growth':>12} {'overhead':>10}")

    for size in sizes:
        source = Path(workdir) / f"sweep_{size}.bin"
        source.write_bytes(os.urandom(size))

        size_before = get_db_size(db_path)

        with Session(engine) as session:
            start = time.perf_counter()
            file_id = upload_file(session, owner_id, str(source))
            session.commit()
            save_seconds = time.perf_counter() - start

        size_after = get_db_size(db_path)

        with Session(engine) as session:
            start = time.perf_counter()
            download_file(session, file_id, owner_id)
            load_seconds = time.perf_counter() - start

        growth = size_after - size_before
        overhead = growth - size

        print(f"{size:>12,} {save_seconds * 1000:>12.2f} "
              f"{load_seconds * 1000:>12.2f} {growth:>12,} {overhead:>10,}")

    print()

    engine.dispose()


def measure_metadata_vs_content(workdir: str) -> None:
    """
    משווה בין שליפת רשימת קבצים כמטא-דאטה בלבד (השאילתה של האפליקציה) לבין
    שליפת אובייקטי VaultFile מלאים שכוללים את ה-BLOB. ההפרש הוא התשובה
    לשאלה למה לא טוענים את התוכן כשמציגים רשימה של מאות קבצים.
    """
    db_path = os.path.join(workdir, "perf_list.db")
    engine = create_perf_engine(db_path)

    source = Path(workdir) / "list_file.bin"
    source.write_bytes(os.urandom(MIB))

    files_count = 30

    with Session(engine) as session:
        owner = create_user(session, "list_user", "list_hash")
        session.flush()
        owner_id = owner.id

        for _ in range(files_count):
            upload_file(session, owner_id, str(source))

        session.commit()

    with Session(engine) as session:
        start = time.perf_counter()
        rows = get_user_files(session, owner_id)
        metadata_seconds = time.perf_counter() - start

    with Session(engine) as session:
        start = time.perf_counter()
        stmt = select(VaultFile).where(VaultFile.owner_id == owner_id)
        full_files = session.execute(stmt).scalars().all()
        full_seconds = time.perf_counter() - start

    loaded_bytes = 0

    for item in full_files:
        loaded_bytes += len(item.content)

    print(f"=== Listing {files_count} files of 1 MiB each ===")
    print(f"Metadata only ({len(rows)} rows):   "
          f"{metadata_seconds * 1000:.2f} ms")
    print(f"Full objects with BLOB:        {full_seconds * 1000:.2f} ms "
          f"({loaded_bytes / MIB:.0f} MiB loaded into memory)")

    if metadata_seconds > 0:
        print(f"Full load is about {full_seconds / metadata_seconds:.0f}x "
              f"slower than metadata only")

    print()

    engine.dispose()


def main() -> None:
    """
    מריץ את כל מדידות הביצועים בתיקייה זמנית שנמחקת בסיום, כך ש-vault.db
    לא מושפע. הזמנים תלויים במחשב ובדיסק, ולכן הפלט מתאים להשוואה יחסית
    בין הגדלים והשיטות ולא כמספרים מוחלטים.
    """
    with tempfile.TemporaryDirectory() as workdir:
        measure_one_mib(workdir)
        measure_size_sweep(workdir)
        measure_metadata_vs_content(workdir)


if __name__ == "__main__":
    main()
