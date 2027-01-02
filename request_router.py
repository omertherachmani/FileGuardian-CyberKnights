from sqlalchemy.orm import Session, sessionmaker

import file_service
import permission_service
from auth_service import AuthService, AuthServiceError
from file_repository import get_file_by_id
from protocol import Protocol, ProtocolMessage
from session_manager import SessionManager


class RequestRouter:
    """
    מנתבת בקשות לשכבת השירותים ומתרגמת חריגות לקודי שגיאה. לכל בקשה נפתח
    Session משלה, ומזהה המשתמש נלקח רק מה-SessionManager ואף פעם לא מה-data.
    """

    # שדות שהם לא טקסט, כל שאר השדות חייבים להיות str
    FIELD_TYPES = {"file_id": int, "file_size": int, "permissions": dict}

    # פעולות שאפשר לבצע בלי להתחבר
    PUBLIC_ACTIONS = ("REGISTER", "LOGIN", "LOGOUT")

    # תרגום ההודעות של ValueError משכבת השירותים לקודי שגיאה
    VALUE_ERROR_CODES = {
        "Invalid filename": "INVALID_FILENAME",
        "The file is too large": "FILE_TOO_LARGE",
    }

    def __init__(self, session_factory: sessionmaker) -> None:
        """
        יוצרת את ה-SessionManager ואת ה-AuthService. session_factory יוצר Session
        חדש לכל בקשה.
        """
        self.session_factory = session_factory
        self.session_manager = SessionManager()
        self.auth_service = AuthService(session_factory, self.session_manager)

    def validate(self, request: ProtocolMessage) -> ProtocolMessage | None:
        """
        בודקת שהפעולה מוכרת, שכל השדות שלה קיימים ושהסוגים נכונים. מחזירה הודעת
        שגיאה, או None אם הבקשה תקינה.
        """
        fields = Protocol.REQUEST_FIELDS.get(request.action)

        if fields is None:
            return ProtocolMessage.error("UNKNOWN_ACTION", "Unknown action")

        for name in fields:
            # type ולא isinstance, כי bool הוא תת-סוג של int
            if type(request.data.get(name)) is not self.FIELD_TYPES.get(name, str):
                return ProtocolMessage.error("INVALID_REQUEST", f"Invalid field: {name}")

        return None

    def route(self, request: ProtocolMessage, session_id: str) -> ProtocolMessage:
        """
        מבצעת בקשה שכבר עברה validate ומחזירה תשובת הצלחה או שגיאה. אחרי פעולה
        מוצלחת נעשה commit, ובשגיאה ה-Session נסגר בלי לשמור.
        """
        action = request.action
        data = request.data

        try:
            if action == "REGISTER":
                self.auth_service.register(data["username"], data["password"])
                return ProtocolMessage.success({"username": data["username"]})

            if action == "LOGIN":
                # התחברות שנכשלת לא משאירה את המשתמש הקודם מחובר
                self.logout(session_id)
                self.auth_service.login(data["username"], data["password"], session_id)
                return ProtocolMessage.success({"username": data["username"]})

            if action == "LOGOUT":
                self.logout(session_id)
                return ProtocolMessage.success()

            user_id = self.session_manager.get_user_id(session_id)

            if action not in self.PUBLIC_ACTIONS and user_id is None:
                return ProtocolMessage.error("NOT_AUTHENTICATED", "Please log in first")

            with self.session_factory() as session:
                response = self._run_action(session, user_id, request)
                # נדרש עבור SHARE ו-REVOKE, שלא עושים commit בעצמם
                session.commit()

            return response

        except AuthServiceError as e:
            return ProtocolMessage.error(e.error_code, e.message)

        except FileNotFoundError:
            return ProtocolMessage.error("FILE_NOT_FOUND", "File not found")

        except PermissionError:
            return ProtocolMessage.error("PERMISSION_DENIED", "Permission denied")

        except ValueError as e:
            code = self.VALUE_ERROR_CODES.get(str(e), "INVALID_REQUEST")
            return ProtocolMessage.error(code, str(e))

        except Exception as e:
            # מדפיסים רק את סוג החריגה, כדי שנתונים רגישים לא ייכנסו ללוג
            print(f"- Router: {action} failed - {type(e).__name__}\n")
            return ProtocolMessage.error("DATABASE_ERROR", "The request failed")

    def logout(self, session_id: str) -> None:
        """
        מנתקת את המשתמש של החיבור. בטוחה גם אם אף אחד לא מחובר.
        """
        self.auth_service.logout(session_id)

    def _run_action(self, session: Session, user_id: int,
                    request: ProtocolMessage) -> ProtocolMessage:
        """
        קוראת לפונקציית השירות שמתאימה לפעולה של משתמש מחובר ומחזירה את תשובת
        ההצלחה.
        """
        action = request.action
        data = request.data
        file_id = data.get("file_id")

        if action == "UPLOAD_FILE":
            new_id = file_service.upload_file(session, user_id, data["filename"],
                                              request.content, data["folder_path"])
            return ProtocolMessage.success({"file_id": new_id})

        if action == "DOWNLOAD_FILE":
            content = file_service.download_file(user_id, file_id, session)
            name = get_file_by_id(session, file_id).original_name
            return ProtocolMessage.success({"filename": name}, content)

        if action == "LIST_MY_FILES":
            return ProtocolMessage.success(
                {"files": file_service.get_my_files(session, user_id)})

        if action == "DELETE_FILE":
            file_service.delete_file(user_id, file_id, session)

        elif action == "RENAME_FILE":
            file_service.rename_file(user_id, data["new_name"], file_id, session)

        elif action == "GET_FILE_PERMISSIONS":
            rows = permission_service.get_file_permissions(session, user_id, file_id)
            return ProtocolMessage.success({"permissions": rows})

        elif action == "SHARE_FILE":
            permission_service.share_file(session, user_id, file_id,
                                          data["target_username"], data["permissions"])

        elif action == "REVOKE_PERMISSION":
            permission_service.revoke_permission(session, user_id, file_id,
                                                 data["target_username"])

        elif action == "LIST_SHARED_FILES":
            return ProtocolMessage.success(
                {"files": permission_service.get_shared_with_me(session, user_id)})

        return ProtocolMessage.success()
