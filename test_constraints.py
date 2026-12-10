import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import Base, engine as real_engine
from models import User, VaultFile
from user_operations import create_user

MAX_SIZE = VaultFile.MAX_SIZE


def make_session():
    """
    יוצר בסיס נתונים נקי בזיכרון (לא נוגע ב-vault.db) עם משתמש אחד, alice.
    מחזיר: session, המשתמש.
    """
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_fk(dbapi_connection, connection_record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    session = Session(engine)

    alice = create_user(session, "alice", "hash_alice")
    session.commit()
    return session, alice


def test_1_invalid_foreign_key():
    """
    בדיקת מפתח זר שאינו קיים.
    מוודא שקובץ עם owner_id שלא קיים נחסם ב-IntegrityError, ושה-session ממשיך לעבוד.
    """
    session, alice = make_session()

    bad_file = VaultFile(owner_id=999999, original_name="orphan.txt",
                         folder_path="/", content=b"test", size_bytes=4)
    session.add(bad_file)

    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    good_file = VaultFile(owner_id=alice.id, original_name="ok.txt",
                          folder_path="/", content=b"test", size_bytes=4)
    session.add(good_file)
    session.commit()
    assert good_file.id is not None, \
        "Error: session unusable after rollback on invalid foreign key"

    print("✓ Test 1: nonexistent foreign key rejected passed")


def test_2_foreign_keys_pragma_enabled():
    """
    בדיקת PRAGMA foreign_keys.
    מוודא שהחיבור האמיתי מ-database.py מפעיל אכיפת מפתחות זרים (הערך 1).
    """
    with real_engine.connect() as conn:
        value = conn.exec_driver_sql("PRAGMA foreign_keys").scalar()

    assert value == 1, \
        f"Error: PRAGMA foreign_keys is off in database.py (got {value})"

    print("✓ Test 2: PRAGMA foreign_keys is ON passed")


def test_3_file_size_zero():
    """
    בדיקת קובץ בגודל 0.
    מוודא ש-CheckConstraint חוסם size_bytes = 0, ושה-session ממשיך לעבוד.
    """
    session, alice = make_session()

    empty_file = VaultFile(owner_id=alice.id, original_name="empty.txt",
                           folder_path="/", content=b"test", size_bytes=0)
    session.add(empty_file)

    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    assert session.get(User, alice.id) is not None, \
        "Error: session unusable after rollback on zero size"

    print("✓ Test 3: file size zero rejected passed")


def test_4_file_bigger_than_max():
    """
    בדיקת קובץ מעל 5 MiB.
    מוודא ש-CheckConstraint חוסם size_bytes שגדול מ-MAX_SIZE, ושה-session ממשיך לעבוד.
    """
    session, alice = make_session()

    big_file = VaultFile(owner_id=alice.id, original_name="big.bin",
                         folder_path="/", content=b"test",
                         size_bytes=MAX_SIZE + 1)
    session.add(big_file)

    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    assert session.get(User, alice.id) is not None, \
        "Error: session unusable after rollback on oversized file"

    print("✓ Test 4: file bigger than max rejected passed")


def test_5_file_size_boundaries():
    """
    בדיקת גבולות הגודל.
    מוודא ש-size_bytes = 1 ו-size_bytes = MAX_SIZE (בדיוק 5 MiB) מתקבלים.
    """
    session, alice = make_session()

    smallest = VaultFile(owner_id=alice.id, original_name="small.bin",
                         folder_path="/", content=b"x", size_bytes=1)
    largest = VaultFile(owner_id=alice.id, original_name="large.bin",
                        folder_path="/", content=b"x", size_bytes=MAX_SIZE)
    session.add_all([smallest, largest])
    session.commit()

    assert smallest.id is not None and largest.id is not None, \
        "Error: boundary sizes (1 and MAX_SIZE) should be accepted"

    print("✓ Test 5: file size boundaries accepted passed")


if __name__ == "__main__":
    tests = [
        test_1_invalid_foreign_key,
        test_2_foreign_keys_pragma_enabled,
        test_3_file_size_zero,
        test_4_file_bigger_than_max,
        test_5_file_size_boundaries,
    ]

    for test in tests:
        test()

    print()
    print(f"All {len(tests)} tests passed")
