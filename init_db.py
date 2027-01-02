from database import Base, engine
from models import FilePermission, User, VaultFile


def init_db() -> None:
    Base.metadata.create_all(engine)
    print("vault.db ready")


if __name__ == "__main__":
    init_db()
