from models import VaultFile, FilePermission, User
from database import engine, Base

Base.metadata.create_all(engine)