import hashlib
import os
import tempfile
import time
from pathlib import Path

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from database import Base
from file_operations import download_file, upload_file
from models import VaultFile
from queries import get_user_files
from user_operations import create_user

MIB = 1024 * 1024


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def make_engine(db_path):
    engine = create_engine(f"sqlite:///{db_path}")

    @event.listens_for(engine, "connect")
    def enable_fk(dbapi_connection, connection_record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    return engine


def measure_one_mib(folder):
    db_path = os.path.join(folder, "one_mib.db")
    engine = make_engine(db_path)

    raw = os.urandom(MIB)
    source = Path(folder) / "one_mib.bin"
    source.write_bytes(raw)

    with Session(engine) as session:
        owner = create_user(session, "perf_user", "perf_hash")
        session.commit()
        owner_id = owner.id

    size_before = os.path.getsize(db_path)

    with Session(engine) as session:
        start = time.perf_counter()
        file_id = upload_file(session, owner_id, str(source))
        session.commit()
        save_time = time.perf_counter() - start

    size_after = os.path.getsize(db_path)

    with Session(engine) as session:
        start = time.perf_counter()
        restored = download_file(session, file_id, owner_id)
        load_time = time.perf_counter() - start

    print("--- 1 MiB file ---")
    print(f"save time: {save_time * 1000:.2f} ms")
    print(f"load time: {load_time * 1000:.2f} ms")
    print(f"db size before: {size_before} bytes")
    print(f"db size after:  {size_after} bytes")
    print(f"db growth:      {size_after - size_before} bytes")
    print(f"content size:   {len(raw)} bytes")

    print("sha256 original:", sha256_hex(raw))
    print("sha256 restored:", sha256_hex(restored))
    assert sha256_hex(raw) == sha256_hex(restored)
    print("sha256 match: True")

    engine.dispose()


def measure_metadata_vs_blob(folder):
    db_path = os.path.join(folder, "list.db")
    engine = make_engine(db_path)

    source = Path(folder) / "list_file.bin"
    source.write_bytes(os.urandom(MIB))

    with Session(engine) as session:
        owner = create_user(session, "list_user", "list_hash")
        session.flush()
        owner_id = owner.id

        for i in range(30):
            upload_file(session, owner_id, str(source))

        session.commit()

    with Session(engine) as session:
        start = time.perf_counter()
        rows = get_user_files(session, owner_id)
        metadata_time = time.perf_counter() - start

    with Session(engine) as session:
        start = time.perf_counter()
        files = session.execute(
            select(VaultFile).where(VaultFile.owner_id == owner_id)
        ).scalars().all()
        for f in files:
            len(f.content)
        full_time = time.perf_counter() - start

    print("--- list 30 files of 1 MiB ---")
    print(f"metadata only: {metadata_time * 1000:.2f} ms ({len(rows)} rows)")
    print(f"with BLOB:     {full_time * 1000:.2f} ms")

    engine.dispose()


def main():
    with tempfile.TemporaryDirectory() as folder:
        measure_one_mib(folder)
        measure_metadata_vs_blob(folder)


if __name__ == "__main__":
    main()
