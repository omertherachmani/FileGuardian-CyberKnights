from sqlalchemy.exc import IntegrityError
from database import SessionLocal
from models import User, FilePermission, VaultFile
import uuid
#from file_operations import download_file
#לפתוח הערה כשfile_operations עולה

#tests for DB infrastructure
def test_duplicate_username():

    session = SessionLocal()
    try:
        # creating the first user
        user1 = User(
            username="alice",
            password_hash="$2b$12$example_valid_hash_1234567890"
        )
        session.add(user1)
        session.commit()

        #an attempt to create another user with the same username
        user2 = User(
            username="alice",
            password_hash="$2b$12$another_valid_hash_0987654321"
        )
        session.add(user2)
        session.commit()
        print("Error: Duplicate username has been added despite the constraint!")

    except IntegrityError as e:
        session.rollback()
        print("Test Succeeded: blocked duplicate user addition and rollback has been executed.")
        print(f"Error Details: {e.orig}")

    finally:
        session.close()

def test_duplicate_permission():

    session = SessionLocal()

    suffix = uuid.uuid4().hex[:6]  #Makes a hexadecimal identifier string(6 characters)

    try:
        # 1.new owner + another user
        owner = User(username=f"owner_{suffix}", password_hash="hash_1")

        target = User(username=f"target_{suffix}", password_hash="hash_2")

        session.add_all([owner, target])

        session.flush() #similar to session.commit

        vault_file = VaultFile(
            owner_id=owner.id,
            original_name="test.txt",
            folder_path="/",
            content=b"hello",
            size_bytes=5,
        )
        session.add(vault_file)
        session.commit()

        # 2.Make a new file permission(should work)
        permission1 = FilePermission(file_id=vault_file.id, user_id=target.id)
        session.add(permission1)
        session.commit()

        # 3.try to make another permission with the same file id and same user id
        try:
            permission2 = FilePermission(file_id=vault_file.id, user_id=target.id)

            session.add(permission2)

            session.commit()

            assert False, "Duplicated permission shouldn't be added"

        except IntegrityError as e:

            session.rollback()

            print("Test Succeeded: blocked duplicate permission addition and rollback has been executed.")

            print(f"Error Details: {e.orig}")

    finally:
        session.close()


def test_invalid_foreign_key():
    #checks that PRAGMA foreign_keys=ON as well

    session = SessionLocal()
    try:
        bad_file = VaultFile(
            owner_id = 999999,
            original_name = "orphan.txt",
            folder_path = "/",
            content = b"test",
            size_bytes = 4,
        )
        session.add(bad_file)
        session.commit()
        assert False, "Error! a file with a nonexistent owner_id has been saved"

    except IntegrityError as e:
        session.rollback()
        print("Test succeeded! nonexistent FK has been blocked and rollback was executed.")
        print(f"Error details: {e.orig}")

    finally:
        session.close()


def test_file_size_zero():

    session = SessionLocal()
    suffix = uuid.uuid4().hex[:6]  # Makes a hexadecimal identifier string(6 characters)
    try:

        owner = User(username=f"owner_{suffix}", password_hash="hash_1")

        session.add(owner)
        session.flush()

        no_size_file = VaultFile(
            owner_id = owner.id,
            original_name = "orphan.txt",
            folder_path = "/",
            content= b"test",
            size_bytes = 0,
        )
        session.add(no_size_file)
        session.commit()
        assert False, "Error! a file with size zero has been saved"

    except IntegrityError as e:
        session.rollback()
        print("Test succeeded! addition of file with size zero has been blocked and rollback was executed.")
        print(f"Error details: {e.orig}")

    finally:
        session.close()

def test_file_bigger_than_max():
    session = SessionLocal()
    suffix = uuid.uuid4().hex[:6]  # Makes a hexadecimal identifier string(6 characters)
    try:

        owner = User(username=f"owner_{suffix}", password_hash="hash_1")

        session.add(owner)
        session.flush()

        bigger_than_max_file = VaultFile(
            owner_id = owner.id,
            original_name = "orphan.txt",
            folder_path = "/",
            content = b"test",
            size_bytes = 5 * 1024 * 1024 + 1,
        )
        session.add(bigger_than_max_file)
        session.commit()
        assert False, "Error! a file with size greater than the maximum has been saved"

    except IntegrityError as e:
        session.rollback()
        print("Test succeeded! addition of file with size greater than the maximum has been blocked and rollback was executed.")
        print(f"Error details: {e.orig}")

    finally:
        session.close()

""""""""""
def test_unauthorized_download():
    session = SessionLocal()
    suffix = uuid.uuid4().hex[:6]
    try:
        owner = User(username = f"owner_{suffix}", password_hash = "hash_1")
        stranger = User(username = f"stranger_{suffix}", password_hash = "hash_2")
        session.add_all([owner, stranger])
        session.flush()

        vault_file = VaultFile(
            owner_id=owner.id,
            original_name="secret.txt",
            folder_path="/",
            content=b"secret data",
            size_bytes=11,
        )
        session.add(vault_file)
        session.commit()

        # an attempt to download without permissions
        try:
            download_file(vault_file.id, stranger.id)
            assert False, "Error! a user with permission to download has managed to download the file"
        except PermissionError as e:
            print(f"Test succeeded! download was blocked ({e}).")
    finally:
        session.close()
"""""""""""""""

def test_non_owner_cannot_grant_permission():
    session = SessionLocal()

    suffix = uuid.uuid4().hex[:6]  # Makes a hexadecimal identifier string(6 characters)

    try:
        # 1.new owner + another user
        owner = User(username=f"owner_{suffix}", password_hash="hash_1")

        target = User(username=f"target_{suffix}", password_hash="hash_2")

        non_owner = User(username=f"non_owner_{suffix}", password_hash="hash_2")

        session.add_all([owner, target, non_owner])

        session.flush()  # similar to session.commit

        vault_file = VaultFile(
            owner_id=owner.id,
            original_name="test.txt",
            folder_path="/",
            content=b"hello",
            size_bytes=5,
        )
        session.add(vault_file)
        session.commit()


        #to prevent DetachedInstanceError
        file_id = vault_file.id
        non_owner_id = non_owner.id
        target_id = target.id

    finally:
        session.close()

    try:
        grant_permission(non_owner_id, file_id, target_id, can_view=True)
        assert False, "Error! non-owner has granted permission"
    except PermissionError as e:
        print(f"test succeeded: permission granting was blocked ({e}).")


def grant_permission(actor_user_id: int, file_id: int, target_user_id: int, can_view: bool = True,
    can_download: bool = False,
    can_edit: bool = False,
    can_delete: bool = False,
) -> FilePermission:
    session = SessionLocal()
    try:
        # check if file exists
        vault_file = session.get(VaultFile, file_id)
        if vault_file is None:
            raise ValueError("file was not found")

        #check permission granter is the owner
        if vault_file.owner_id != actor_user_id:
            raise PermissionError("only file owner can grant permission")

        #check target user exists
        target_user = session.get(User, target_user_id)
        if target_user is None:
            raise ValueError("target user was not found")


        permission = FilePermission(
            file_id=file_id,
            user_id=target_user_id,
            can_view=can_view,
            can_download=can_download,
            can_edit=can_edit,
            can_delete=can_delete,
        )
        session.add(permission)
        session.commit()
        session.refresh(permission)
        return permission

    except IntegrityError:
        session.rollback()
        raise

    finally:
        session.close()



if __name__ == "__main__":
    test_duplicate_username()
    test_duplicate_permission()
    test_invalid_foreign_key()
    test_file_size_zero()
    test_file_bigger_than_max()