from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import User


def create_user(session: Session, username: str, password_hash: str) -> User:
    """
    יוצר משתמש חדש ושומר אותו בטרנזקציה הפתוחה באמצעות flush, כך שה-id
    מוקצה וה-UNIQUE של שם המשתמש נבדק מיד. אם השם כבר קיים מתבצע rollback
    ונזרקת ValueError. הקורא אחראי ל-commit ולסגירת ה-session.
    """
    user = User(username=username, password_hash=password_hash)
    session.add(user)

    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise ValueError("Username already exists")

    return user
