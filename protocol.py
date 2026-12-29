import json
import socket
from typing import Optional


class ProtocolError(Exception):
    """חריגה להודעה שלא עומדת בפורמט של הפרוטוקול."""

    def __init__(self, message: str, error_code: str = "INVALID_REQUEST") -> None:
        """
        Args:
            message: הסבר על התקלה.
            error_code: קוד השגיאה שאפשר להחזיר ללקוח.
        """
        super().__init__(message)
        self.error_code: str = error_code


class ProtocolMessage:
    """
    הודעה אחת בפרוטוקול: בקשה או תשובה, ואפשר לצרף אליה תוכן של קובץ.

    בקשה:  {"action": "LOGIN", "data": {...}}
    הצלחה: {"status": "success", "data": {...}}
    שגיאה: {"status": "error", "error_code": "...", "message": "...", "data": {}}
    """

    ENCODING: str = "utf-8"

    def __init__(self, action: Optional[str] = None,
                 data: Optional[dict] = None,
                 content: Optional[bytes] = None,
                 status: Optional[str] = None,
                 error_code: Optional[str] = None,
                 message: Optional[str] = None) -> None:
        """
        עדיף ליצור הודעות עם request, success ו-error ולא ישירות.

        Args:
            action: שם הפעולה (רק בבקשה).
            data: הפרמטרים או התוצאה.
            content: הבתים של הקובץ, או None אם אין קובץ.
            status: "success" או "error" (רק בתשובה).
            error_code: קוד שגיאה (רק בתשובת שגיאה).
            message: הסבר לשגיאה (רק בתשובת שגיאה).

        Raises:
            ValueError: אם השדות לא מתאימים לבקשה או לתשובה.
        """
        if (action is None) == (status is None):
            raise ValueError("message needs exactly one of action or status")

        if action is not None:
            if not isinstance(action, str) or not action:
                raise ValueError("action must be a non empty string")

        if status is not None and status not in ("success", "error"):
            raise ValueError("status must be success or error")

        if status == "error":
            if not isinstance(error_code, str) or not isinstance(message, str):
                raise ValueError("error needs error_code and message")

        if data is None:
            data = {}

        if not isinstance(data, dict):
            raise ValueError("data must be a dictionary")

        # מעתיקים כדי לא לשנות את המילון של מי שקרא לנו
        data = dict(data)

        # file_size נקבע רק לפי התוכן עצמו, כדי שהצד השני לא יחכה לבתים שלא יגיעו
        if content is not None:
            data["file_size"] = len(content)
        elif "file_size" in data:
            raise ValueError("file_size is allowed only together with content")

        self.__action: Optional[str] = action
        self.__status: Optional[str] = status
        self.__error_code: Optional[str] = error_code
        self.__message: Optional[str] = message
        self.__data: dict = data
        self.__content: Optional[bytes] = content

    @classmethod
    def request(cls, action: str, data: Optional[dict] = None,
                content: Optional[bytes] = None) -> "ProtocolMessage":
        """
        בקשה מהלקוח לשרת.

        Args:
            action: שם הפעולה, למשל "LOGIN".
            data: הפרמטרים של הפעולה.
            content: תוכן הקובץ (ב-UPLOAD_FILE).

        Returns:
            הודעת בקשה.
        """
        return cls(action=action, data=data, content=content)

    @classmethod
    def success(cls, data: Optional[dict] = None,
                content: Optional[bytes] = None) -> "ProtocolMessage":
        """
        תשובת הצלחה מהשרת.

        Args:
            data: התוצאה.
            content: תוכן הקובץ (ב-DOWNLOAD_FILE).

        Returns:
            הודעת תשובה.
        """
        return cls(status="success", data=data, content=content)

    @classmethod
    def error(cls, error_code: str, message: str) -> "ProtocolMessage":
        """
        תשובת שגיאה מהשרת.

        Args:
            error_code: אחד מהקודים ב-Protocol.ERROR_CODES.
            message: הסבר קצר למשתמש.

        Returns:
            הודעת תשובה.
        """
        return cls(status="error", error_code=error_code, message=message)

    @property
    def action(self) -> Optional[str]:
        return self.__action

    @property
    def status(self) -> Optional[str]:
        return self.__status

    @property
    def error_code(self) -> Optional[str]:
        return self.__error_code

    @property
    def message(self) -> Optional[str]:
        return self.__message

    @property
    def data(self) -> dict:
        return self.__data

    @property
    def content(self) -> Optional[bytes]:
        return self.__content

    def to_bytes(self) -> bytes:
        """
        בונה את כותרת ה-JSON (בלי תוכן הקובץ, הוא נשלח אחריה).

        Returns:
            הכותרת בבתים.

        Raises:
            TypeError: אם יש ב-data ערך שאי אפשר להפוך ל-JSON (bytes, datetime).
        """
        if self.__action is not None:
            header = {"action": self.__action, "data": self.__data}
        else:
            header = {"status": self.__status, "data": self.__data}

            if self.__status == "error":
                header["error_code"] = self.__error_code
                header["message"] = self.__message

        return json.dumps(header, ensure_ascii=False).encode(self.ENCODING)

    @classmethod
    def parse_header(cls, raw: bytes) -> dict:
        """
        מפענח את כותרת ה-JSON ובודק את המבנה הבסיסי שלה.

        Args:
            raw: בתי הכותרת.

        Returns:
            הכותרת כמילון, תמיד עם המפתח data.

        Raises:
            ProtocolError: אם הקידוד, ה-JSON או המבנה לא תקינים.
        """
        try:
            header = json.loads(raw.decode(cls.ENCODING))
        except (ValueError, RecursionError) as e:
            raise ProtocolError("Invalid JSON header") from e

        if not isinstance(header, dict):
            raise ProtocolError("Header must be a JSON object")

        header.setdefault("data", {})

        if not isinstance(header["data"], dict):
            raise ProtocolError("data must be a JSON object")

        return header

    @classmethod
    def from_header(cls, header: dict,
                    content: Optional[bytes] = None) -> "ProtocolMessage":
        """
        בונה הודעה מכותרת מפוענחת ומתוכן הקובץ.

        Args:
            header: התוצאה של parse_header.
            content: תוכן הקובץ, או None.

        Returns:
            ההודעה.

        Raises:
            ProtocolError: אם השדות בכותרת לא תקינים.
        """
        try:
            return cls(action=header.get("action"),
                       data=header["data"],
                       content=content,
                       status=header.get("status"),
                       error_code=header.get("error_code"),
                       message=header.get("message"))
        except ValueError as e:
            raise ProtocolError(str(e)) from e

    def __repr__(self) -> str:
        # מדפיסים רק את שמות השדות, כדי שסיסמאות לא ייכנסו ללוג
        kind = self.__action or self.__status
        return f"ProtocolMessage({kind!r}, fields={list(self.__data)})"


class Protocol:
    """
    העברת הודעות שלמות על גבי TCP. משותף לשרת וללקוח.

    מבנה הודעה:
        4 בתים (big-endian) = אורך הכותרת
        כותרת JSON ב-UTF-8
        אם יש ב-data שדה file_size: בדיוק file_size בתים של הקובץ
    """

    HEADER_SIZE: int = 4
    BYTE_ORDER: str = "big"
    MAX_LENGTH: int = 1024 * 1024             # מגבלה לכותרת
    MAX_FILE_SIZE: int = 5 * 1024 * 1024      # מגבלה לקובץ

    # כל פעולה והשדות שחייבים להיות ב-data שלה
    REQUEST_FIELDS: dict = {
        "REGISTER": ("username", "password"),
        "LOGIN": ("username", "password"),
        "LOGOUT": (),
        "UPLOAD_FILE": ("filename", "folder_path", "file_size"),
        "DOWNLOAD_FILE": ("file_id",),
        "LIST_MY_FILES": (),
        "GET_FILE_PERMISSIONS": ("file_id",),
        "DELETE_FILE": ("file_id",),
        "RENAME_FILE": ("file_id", "new_name"),
        "SHARE_FILE": ("file_id", "target_username", "permissions"),
        "REVOKE_PERMISSION": ("file_id", "target_username"),
        "LIST_SHARED_FILES": (),
        # פקודות מדף עבודה 2
        "PING": (),
        "ECHO": ("text",),
        "TIME": (),
        "EXIT": (),
        "CLIENTS": (),
    }

    ERROR_CODES: tuple = (
        "INVALID_CREDENTIALS", "USERNAME_EXISTS", "NOT_AUTHENTICATED",
        "FILE_TOO_LARGE", "INVALID_FILENAME", "FILE_NOT_FOUND",
        "PERMISSION_DENIED", "UNKNOWN_ACTION", "INVALID_REQUEST",
        "DATABASE_ERROR",
    )

    @staticmethod
    def send(sock: socket.socket, message: ProtocolMessage) -> None:
        """
        שולח הודעה שלמה. אם היא גדולה מדי לא נשלח כלום.

        Args:
            sock: השקע לשליחה.
            message: ההודעה.

        Raises:
            ProtocolError: אם הכותרת או הקובץ חורגים מהמגבלה.
        """
        header_bytes = message.to_bytes()

        if len(header_bytes) > Protocol.MAX_LENGTH:
            raise ProtocolError("Header is too large")

        content = message.content

        if content is not None and len(content) > Protocol.MAX_FILE_SIZE:
            raise ProtocolError("File is too large", "FILE_TOO_LARGE")

        length = len(header_bytes).to_bytes(Protocol.HEADER_SIZE, Protocol.BYTE_ORDER)
        sock.sendall(length + header_bytes)

        if content:
            sock.sendall(content)

    @staticmethod
    def receive(sock: socket.socket) -> Optional[ProtocolMessage]:
        """
        קורא הודעה שלמה, כולל הקובץ אם יש.

        Args:
            sock: השקע לקריאה.

        Returns:
            ההודעה, או None אם הצד השני התנתק (גם באמצע הודעה).

        Raises:
            ProtocolError: אם ההודעה לא תקינה. אחרי זה חייבים לסגור את החיבור,
                כי כבר לא יודעים איפה מתחילה ההודעה הבאה.
        """
        length_bytes = Protocol._recv_exact(sock, Protocol.HEADER_SIZE)

        if length_bytes is None:
            return None

        length = int.from_bytes(length_bytes, Protocol.BYTE_ORDER)

        if length > Protocol.MAX_LENGTH:
            raise ProtocolError("Header is too large")

        header_bytes = Protocol._recv_exact(sock, length)

        if header_bytes is None:
            return None

        header = ProtocolMessage.parse_header(header_bytes)
        content = None

        if "file_size" in header["data"]:
            file_size = header["data"]["file_size"]

            # bool הוא תת-סוג של int בפייתון, לכן בודקים את הסוג המדויק
            if type(file_size) is not int or file_size < 0:
                raise ProtocolError("Invalid file_size")

            if file_size > Protocol.MAX_FILE_SIZE:
                raise ProtocolError("File is too large", "FILE_TOO_LARGE")

            content = Protocol._recv_exact(sock, file_size)

            if content is None:
                return None

        return ProtocolMessage.from_header(header, content)

    @staticmethod
    def _recv_exact(sock: socket.socket, n: int) -> Optional[bytes]:
        """
        קורא בדיוק n בתים (recv יכול להחזיר רק חלק מהם).

        Args:
            sock: השקע לקריאה.
            n: כמה בתים לקרוא.

        Returns:
            הבתים, או None אם החיבור נסגר לפני שהגיעו כולם.
        """
        data = bytearray()

        while len(data) < n:
            packet = sock.recv(n - len(data))

            if not packet:
                return None

            data.extend(packet)

        return bytes(data)
