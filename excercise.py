import tempfile
from pathlib import Path

from sqlalchemy import func, select

from database import Base, SessionLocal, engine
from file_operations import (
    delete_file, download_file, move_file, rename_file, upload_file,
)
from models import FilePermission, VaultFile
from performance import sha256_hex
from permission_operations import grant_permission
from queries import (
    count_files_per_user, get_accessible_files, get_active_users,
    get_files_in_folder, get_user_files, get_users_allowed_to_download,
)
from user_operations import create_user

HASHES = {
    "Gabriel": "fd96adf871ecf3ceae71a4ec03cf6365:e73a4a60392a408ad374f0684ad894201774a082725fba43ca23c9e8a5492ed4730508dbbca3c863e476891490c158ef04e11268b955fc8860a02642b4571a60",
    "EliMelech": "ed5e37cd6c6bfa569b77a5c8090e36da:e07ef1915c605cd37bad740588df81e577cd53197ea83a54c9f52264f38da6f66d2a1e714da6a804ea7a977f7351efe14947a1aed192e2f9099aae3a4c6c3508",
    "Nissim": "428c2e5c8f70393677ce88bbaed4523a:5cc7fb0337be173d891f6d041e7fdcb5aeda88743d602401e394b3b2a6978a896ca60c88fdb7ecb3ef1c96c02ad91333aaf81629d4a167a73c8739f167f508d7",
    "Benzi": "c730e0722b60073d527d22540f5b02ef:4d470394493016554b24202d2b07d7110c77dd9ec08f47c9fc2d99178ab99e35d05dd62aafcea9c674d5e0405a78327803a997be9b4609d00792c38a81bca9d2",
}

SAMPLE_FILES = [
    ("Gabriel", "notes.txt", b"Gabriel study notes", "/לימודים/"),
    ("Gabriel", "report.txt", b"Quarterly report draft", "/לימודים/פייתון/"),
    ("EliMelech", "image.png", b"\x89PNG fake image bytes", "/תמונות/"),
    ("Nissim", "readme.txt", b"Read me first", "/"),
    ("Nissim", "data.csv", b"id,name\n1,test\n", "/נתונים/"),
    ("Benzi", "photo.jpg", b"\xff\xd8 fake jpeg bytes", "/תמונות/"),
]

GRANTS = [
    (0, "EliMelech", dict(can_download=True)),
    (0, "Nissim", dict()),
    (1, "Benzi", dict(can_download=True, can_edit=True, can_delete=True)),
    (2, "Gabriel", dict(can_download=True)),
    (3, "EliMelech", dict(can_edit=True)),
    (4, "Benzi", dict(can_delete=True)),
]


def main():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    with tempfile.TemporaryDirectory() as temp_dir:
        folder = Path(temp_dir)

        with SessionLocal() as session:
            print("--- users ---")
            users = {}
            for username, password_hash in HASHES.items():
                user = create_user(session, username, password_hash)
                users[username] = user
                print(f"user {user.id}: {username}")

            print("--- files ---")
            files = []
            for owner, name, content, folder_path in SAMPLE_FILES:
                source = folder / name
                source.write_bytes(content)
                file_id = upload_file(session, users[owner].id, str(source),
                                      folder_path)
                file = session.get(VaultFile, file_id)
                assert file.size_bytes == len(file.content)
                print(f"file {file.id}: {name}, {file.folder_path}, "
                      f"{file.size_bytes} bytes")
                files.append(file)

            print("--- permissions ---")
            for file_index, target_name, flags in GRANTS:
                file = files[file_index]
                permission = grant_permission(
                    session, file.owner_id, file.id,
                    users[target_name].id, **flags)
                print(f"permission {permission.id}: file {file.id} "
                      f"-> {target_name}")

            print("--- download ---")
            content = download_file(session, files[0].id,
                                    users["EliMelech"].id)
            assert sha256_hex(content) == sha256_hex(SAMPLE_FILES[0][2])
            print("download OK, sha256 match")

            try:
                download_file(session, files[0].id, users["Benzi"].id)
            except PermissionError as error:
                print("blocked:", error)

            print("--- rename, move, delete ---")
            rename_file(session, files[0].id, "notes_v2.txt",
                        users["Gabriel"].id)
            print("renamed to", files[0].original_name)

            move_file(session, files[1].id, "\\ארכיון\\ 2026 ",
                      users["Gabriel"].id)
            print("moved to", files[1].folder_path)

            before = session.scalar(select(func.count(FilePermission.id)))
            delete_file(session, files[2].id, users["EliMelech"].id)
            after = session.scalar(select(func.count(FilePermission.id)))
            print(f"deleted file, permissions {before} -> {after}")

            print("--- queries ---")
            print("1.", get_active_users(session))
            print("2.", get_user_files(session, users["Gabriel"].id))
            print("3.", get_files_in_folder(session, "/לימודים/"))
            print("4.", get_users_allowed_to_download(session, 1))
            print("5.", get_accessible_files(session, users["Benzi"].id))
            print("6.", count_files_per_user(session))

            session.commit()


if __name__ == "__main__":
    main()
