import secrets
import threading


class SessionManager:
    def __init__(self):

        self._sessions: dict[str, int] = {} #{session_id : user.id}
        self._lock = threading.Lock()

    def create_session(self, user_id: int, session_id: str | None = None) -> str:

        s_id = session_id if session_id is not None else secrets.token_urlsafe(32)
        with self._lock:
            self._sessions[s_id] = user_id
        return session_id

    def get_user_id(self, session_id: str | None) -> int | None:

        if not session_id:
            return None
        with self._lock:
            return self._sessions.get(session_id)

    def remove_session(self, session_id: str | None) -> None:

        if not session_id:
            return
        with self._lock:
            self._sessions.pop(session_id, None)