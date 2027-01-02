from sqlalchemy import select
from sqlalchemy.orm import Session
from models import User

class UserRepository:
    """
        גישה לטבלת users. מקבלת Session מהקורא, ולא עושה commit או rollback.
    """


    def __init__(self, session: Session):
        self.session = session

    def create_user(self, username: str, password_hash: bytes):
        """
        יוצרת משתמש ועושה flush, כך שה-id מוקצה ואילוץ UNIQUE נבדק מיד. אם שם
        המשתמש תפוס נזרקת IntegrityError והיא עולה לקורא.
        """
        user = User(username=username, password_hash=password_hash)
        self.session.add(user)
        self.session.flush()
        return user

    def get_by_username(self, username: str) -> User | None:
        """
        מחזירה את המשתמש לפי שם, או None אם אין משתמש כזה.
        """
        desired_user = select(User).where(User.username == username)
        return self.session.execute(desired_user).scalar_one_or_none()

