import secrets
import threading


class SessionManager:
    """
    מנהלת את מצב ההתחברות בצד השרת (משימה 3): מיפוי בזיכרון בין session_id
    למזהה המשתמש. כל גישה למילון מוגנת ב-lock, כי כמה Threads של לקוחות
    משתמשים באותו אובייקט. המצב אינו נשמר אחרי הפעלה מחדש של השרת.
    """
    def __init__(self):
        # מיפוי session_id -> user.id
        self._sessions: dict[str, int] = {}
        self._lock = threading.Lock()

    def create_session(self, user_id: int, session_id: str | None = None) -> str:
        """
        רושמת את המשתמש כמחובר. אם לא נשלח session_id נוצר מזהה אקראי. מחזירה את
        המזהה שנרשם.
        """
        s_id = session_id if session_id is not None else secrets.token_urlsafe(32)
        with self._lock:
            self._sessions[s_id] = user_id
        return s_id

    def get_user_id(self, session_id: str | None) -> int | None:
        """
        מחזירה את מזהה המשתמש של ה-session, או None אם אין session כזה. None אומר
        שהמשתמש אינו מחובר, והקורא צריך לדחות פעולה מוגנת.
        """
        if not session_id:
            return None
        with self._lock:
            return self._sessions.get(session_id)

    def remove_session(self, session_id: str | None) -> None:
        """
        מוחקת את ה-session (Logout או ניתוק). מזהה ריק או לא קיים לא גורם לשגיאה.
        """
        if not session_id:
            return
        with self._lock:
            self._sessions.pop(session_id, None)