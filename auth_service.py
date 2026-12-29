import bcrypt
from sqlalchemy.exc import IntegrityError
from user_repository import UserRepository
from session_manager import SessionManager



class AuthServiceError(Exception):
    #Class for Authentication Error
    #Format: (Error Code): general message
    def __init__(self, error_code: str, message: str):
        super().__init__(message)
        self.error_code = error_code
        self.message = message

class AuthService:
    def __init__(self, session_factory, session_manager: SessionManager):
        self.session_factory = session_factory
        self.session_manager = session_manager

    def register(self, username: str, password: str) -> int:
        if username.strip() == "" or not password:
            raise AuthServiceError("INVALID REQUEST:", "blank username or password")


        password_bytes = password.encode()
        password_hash = bcrypt.hashpw(password_bytes, bcrypt.gensalt()) #Hash the password


        with self.session_factory() as session:

            repo = UserRepository(session)

            try:

                user = repo.create_user(username, password_hash)
                session.commit()

                return user.id


            except IntegrityError:
                session.rollback() #Rollback if unique constraint was violated
                raise AuthServiceError("INVALID REQUEST:", "Username already exists")

    def login(self, username: str, password: str, session_id: str | None = None) -> str:

        if not username or not password:
            raise AuthServiceError("INVALID_REQUEST:", "Username and password are required")

        with self.session_factory() as session:

            repo = UserRepository(session)
            user = repo.get_by_username(username) #Return the user object by his/her username


            if user is None or not user.is_active:

                raise AuthServiceError("INVALID_CREDENTIALS:", "Invalid username or password")
            try:

                input_password_bytes = password.encode()

                is_valid = bcrypt.checkpw(input_password_bytes, user.password_hash) #check if the user entered the right password


            except ValueError:
                is_valid = False

            if not is_valid:
                raise AuthServiceError("INVALID_CREDENTIALS:", "Invalid username or password")
            session_id = self.session_manager.create_session(user.id, session_id=session_id)


            return session_id #if TCP connections are short-lived,
            # should return session id for the server to recognize the client.

            #If TCP connection is persistent, no need to return session_id

    def logout(self, session_id: str | None) -> None:
        self.session_manager.remove_session(session_id)