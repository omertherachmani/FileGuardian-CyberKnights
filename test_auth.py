"""
בדיקות תלמיד 1 – ניהול משתמשים ואימות זהות (דף עבודה 3.2).
בדיקות 01-05 ו-13. הבדיקות רצות על בסיס נתונים בזיכרון.

הרצה: python -m pytest test_auth.py -s
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from auth_service import AuthService, AuthServiceError
from database import Base
from models import User
from session_manager import SessionManager


def make_service():
    """
    יוצרת בסיס נתונים נקי בזיכרון ומחזירה (service, manager).
    """
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    manager = SessionManager()
    service = AuthService(sessionmaker(bind=engine), manager)

    return service, manager


def test_01_register():
    """רישום חדש: המשתמש נשמר עם גיבוב ולא עם הסיסמה."""
    service, manager = make_service()

    user_id = service.register("alice", "1234")

    with service.session_factory() as session:
        user = session.get(User, user_id)
        assert user.username == "alice"
        assert user.password_hash != b"1234"
    print("✓ Test 01 passed")


def test_02_duplicate_register():
    """רישום כפול נדחה בלי קריסה."""
    service, manager = make_service()
    service.register("alice", "1234")

    with pytest.raises(AuthServiceError):
        service.register("alice", "5678")
    print("✓ Test 02 passed")


def test_03_correct_password():
    """סיסמה נכונה: ההתחברות מצליחה."""
    service, manager = make_service()
    user_id = service.register("alice", "1234")

    service.login("alice", "1234", "conn-1")

    assert manager.get_user_id("conn-1") == user_id
    print("✓ Test 03 passed")


def test_04_wrong_password_or_inactive_user():
    """סיסמה שגויה או משתמש לא פעיל: ההתחברות נדחית."""
    service, manager = make_service()
    user_id = service.register("alice", "1234")

    with pytest.raises(AuthServiceError):
        service.login("alice", "wrong", "conn-1")

    with service.session_factory() as session:
        session.get(User, user_id).is_active = False
        session.commit()

    with pytest.raises(AuthServiceError):
        service.login("alice", "1234", "conn-1")
    print("✓ Test 04 passed")


def test_05_not_logged_in():
    """
    בלי התחברות אין זהות, ולכן השרת צריך לדחות העלאה. הדחייה עצמה נבדקת
    דרך השרת.
    """
    service, manager = make_service()

    assert manager.get_user_id("conn-1") is None
    print("✓ Test 05 passed")


def test_13_logout():
    """אחרי Logout אין זהות, והמשתמש השני נשאר מחובר."""
    service, manager = make_service()
    service.register("alice", "1234")
    bob_id = service.register("bob", "5678")
    service.login("alice", "1234", "conn-1")
    service.login("bob", "5678", "conn-2")

    service.logout("conn-1")

    assert manager.get_user_id("conn-1") is None
    assert manager.get_user_id("conn-2") == bob_id
    print("✓ Test 13 passed")


