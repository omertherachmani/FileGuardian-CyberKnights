from sqlalchemy import select
from sqlalchemy.orm import Session
from models import User

class UserRepository:
    def __init__(self, session: Session):
        self.session = session

    def create_user(self, username: str, password_hash: bytes):
        user = User(username=username, password_hash=password_hash)
        self.session.add(user)
        self.session.flush()
        return user

    def get_by_username(self, username: str) -> User | None:
        desired_user = select(User).where(User.username == username)
        return self.session.execute(desired_user).scalar_one_or_none()

    def check_is_active(self, username: str) -> bool | None:
        is_user_active = select(User.is_active).where(User.username == username)
        return self.session.execute(is_user_active).scalar_one_or_none()