import bcrypt
from sqlalchemy.exc import IntegrityError
from user_repository import UserRepository
from session_manager import SessionManager


class AuthServiceError(Exception):
    """
    שגיאה של שכבת האימות. error_code הוא קוד השגיאה לפרוטוקול, ו-message היא
    הודעה כללית ללקוח.
    """
    def __init__(self, error_code: str, message: str):
        super().__init__(message)
        self.error_code = error_code
        self.message = message


class AuthService:
    """
    הרשמה, התחברות והתנתקות (משימה 3). כל פעולה פותחת Session משלה בעזרת
    session_factory, ומצב ההתחברות נשמר ב-SessionManager.
    """
    def __init__(self, session_factory, session_manager: SessionManager):
        self.session_factory = session_factory
        self.session_manager = session_manager

    def register(self, username: str, password: str) -> int:
        """
        רושמת משתמש חדש ומחזירה את המזהה שלו. הסיסמה נשמרת כגיבוב bcrypt בלבד.
        AuthServiceError אם שם המשתמש או הסיסמה ריקים, או אם ה-commit נכשל ב-
        IntegrityError (שם משתמש תפוס), ואז נעשה rollback.
        """
        if username.strip() == "" or not password:
            raise AuthServiceError("INVALID_REQUEST", "blank username or password")


        # גיבוב הסיסמה, לא שומרים סיסמה גלויה
        password_bytes = password.encode()
        password_hash = bcrypt.hashpw(password_bytes, bcrypt.gensalt())

        with self.session_factory() as session:

            repo = UserRepository(session)

            try:
                user = repo.create_user(username, password_hash)
                session.commit()

                return user.id

            except IntegrityError:
                session.rollback()
                raise AuthServiceError("USERNAME_EXISTS", "Username already exists")

    def login(self, username: str, password: str, session_id: str | None = None) -> str:
        """
        מאמתת את המשתמש ויוצרת session. AuthServiceError אם חסר שדה, או אם המשתמש
        לא קיים, לא פעיל או שהסיסמה שגויה. בשלושת המקרים האחרונים ההודעה זהה,
        כדי לא לגלות אם המשתמש קיים. מחזירה את מה ש-create_session מחזירה.
        """
        if not username or not password:
            raise AuthServiceError("INVALID_REQUEST", "Username and password are required")

        with self.session_factory() as session:

            repo = UserRepository(session)
            user = repo.get_by_username(username)

            # משתמש לא קיים ומשתמש לא פעיל מקבלים אותה הודעה
            if user is None or not user.is_active:
                raise AuthServiceError("INVALID_CREDENTIALS", "Invalid username or password")
            try:
                input_password_bytes = password.encode()

                is_valid = bcrypt.checkpw(input_password_bytes, user.password_hash)

            except ValueError:
                is_valid = False

            if not is_valid:
                raise AuthServiceError("INVALID_CREDENTIALS", "Invalid username or password")
            session_id = self.session_manager.create_session(user.id, session_id=session_id)

            return session_id

    def logout(self, session_id: str | None) -> None:
        """
        מנתקת את המשתמש על ידי מחיקת ה-session.
        """
        self.session_manager.remove_session(session_id)