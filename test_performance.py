import os
import time
import hashlib
from sqlalchemy import select
from database import SessionLocal, engine, Base
from models import User, VaultFile


def run_benchmark():
    # Create the tables if they do not exist yet
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()

    # Get an existing user (or create a test user) to be the file owner
    user = session.execute(select(User)).scalars().first()
    if user is None:
        user = User(username="benchmark_user", password_hash="dummy_hash")
        session.add(user)
        session.commit()

    owner_id = user.id

    # Create a 1 MiB test file and compute the SHA256 of the original
    file_size = 1024 * 1024
    raw_data = os.urandom(file_size)
    original_hash = hashlib.sha256(raw_data).hexdigest()

    # Size of the DB file before the upload
    size_before = os.path.getsize("vault.db")

    # Save the file and measure the time
    new_file = VaultFile(owner_id=owner_id, original_name="benchmark_1mib.bin", folder_path="/benchmarks/", content=raw_data, size_bytes=len(raw_data))
    start = time.perf_counter()
    session.add(new_file)
    session.commit()
    end = time.perf_counter()
    save_time = (end - start) * 1000

    file_id = new_file.id

    # Size of the DB file after the upload
    size_after = os.path.getsize("vault.db")

    # Fetch the file and measure the time
    # (clear the session first so the data is really read from the DB)
    session.expunge_all()
    start = time.perf_counter()
    row = session.execute(select(VaultFile).where(VaultFile.id == file_id)).scalar_one()
    restored_bytes = row.content
    end = time.perf_counter()
    fetch_time = (end - start) * 1000

    # Write the downloaded bytes to a file and read them back
    f = open("restored.bin", "wb")
    f.write(restored_bytes)
    f.close()
    f = open("restored.bin", "rb")
    restored_from_file = f.read()
    f.close()

    # Compare SHA256 of the original and the downloaded file
    restored_hash = hashlib.sha256(restored_from_file).hexdigest()
    assert original_hash == restored_hash, "Hash mismatch: the file was corrupted!"

    # Print the results
    print(f"file size: {len(raw_data)}bytes")
    print(f"save time: {round(save_time, 2)} ms")
    print(f"fetch time: { round(fetch_time, 2)} ms")
    print(f"DB size before: {size_before} bytes")
    print(f"DB size after: {size_after} bytes")
    print(f"difference:  {size_after - size_before}bytes")
    print(f"sha256 original: {original_hash}")
    print(f"sha256 restored: {restored_hash}")
    print("files identical: YES\n")

    print("is the DB size equal to the content size? Not necessarily, because:")
    print("1.sqlite stores data in fixed-size pages, so the file grows in whole pages")
    print("2.a large BLOB is stored in overflow pages, and each page has a header")
    print("3.a metadata row (name, path, size, keys) and indexes are stored too")
    print("4.after a delete the file does not shrink without VACUUM")

    session.close()

if __name__ == "__main__":
    run_benchmark()