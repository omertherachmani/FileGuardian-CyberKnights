import threading
import socket
import datetime
import secrets
from typing import TYPE_CHECKING

from protocol import Protocol, ProtocolMessage, ProtocolError

if TYPE_CHECKING:
    # נטען רק לצורכי בדיקת טיפוסים; ייבוא רגיל היה יוצר ייבוא מעגלי עם network_server
    from network_server import NetworkServer


class ClientHandler(threading.Thread):
    """
    מטפל בלקוח יחיד ב-Thread משלו. PING, ECHO, TIME, EXIT ו-CLIENTS מטופלות
    כאן, ושאר הפעולות ב-RequestRouter. בסוף הריצה הוא מנתק את המשתמש, סוגר את
    ה-socket ומסיר את עצמו מהשרת.
    """

    TIME_FORMAT = "%H:%M:%S"

    # שמות הפקודות שמטופלות ב-handler
    PING = "PING"
    ECHO = "ECHO"
    TIME = "TIME"
    EXIT = "EXIT"
    CLIENTS = "CLIENTS"

    REPLY_PONG = "PONG"
    REPLY_BYE = "BYE"

    def __init__(self, client_socket: socket.socket, address: tuple, server: "NetworkServer") -> None:
        """
        שומרת את ה-socket, את כתובת הלקוח ואת השרת שיצר את ה-handler, ומגרילה
        session_id לחיבור. המזהה נוצר בשרת ולא נשלח ללקוח.
        """
        super().__init__()
        self.__sock = client_socket
        self.__address = address
        self.__server = server
        # מזהה ההתחברות של החיבור, נוצר בשרת ולא נשלח ללקוח
        self.__session_id = secrets.token_urlsafe(32)
        # שם ה-Thread משמש בלוגים
        self.name = f"Client {address[0]}:{address[1]}"

    def run(self) -> None:
        """
        נקודת הכניסה של ה-Thread. ב-finally המשתמש מנותק וה-handler מוסר מהשרת,
        גם אם הייתה שגיאה.
        """
        print(f"- {self.name}: Connected\n")

        try:
            self.__serve()

        finally:
            # ניתוק מנקה את מצב ההתחברות
            self.__server.router.logout(self.__session_id)
            self.__server.remove_handler(self)
            print(f"- {self.name}: Disconnected\n")

    def __serve(self) -> None:
        """
        לולאת הקבלה, העיבוד והשליחה. מסתיימת ב-EXIT, בניתוק, בכישלון שליחה או
        בהודעה לא תקינה, ו-with סוגר את ה-socket.
        """
        with self.__sock:
            try:

                while True:
                    try:
                        request = Protocol.receive(self.__sock)

                        if request is None:
                            break

                    # אחרי ProtocolError לא ידוע איפה מתחילה ההודעה הבאה, ולכן מנתקים
                    except ProtocolError as e:
                        print(f"- {self.name}: Protocol error - {e}\n")
                        self.__reply(ProtocolMessage.error(e.error_code, str(e)))
                        break

                    status = self.__reply(self.__process(request))

                    if request.action == self.EXIT or not status:
                        break

            # ConnectionError הוא תת-סוג של OSError ולכן מכוסה כאן
            except OSError as e:
                print(f"- {self.name}: Error - {e}\n")

    def __process(self, msg: ProtocolMessage) -> ProtocolMessage:
        """
        מחזירה את התשובה להודעה מהלקוח. קודם בודקת את הבקשה, ואז מטפלת בפקודות
        דף 2 כאן ומעבירה את השאר ל-RequestRouter.
        """
        error = self.__server.router.validate(msg)

        if error is not None:
            return error

        action = msg.action

        if action == self.PING:
            return ProtocolMessage.success({"reply": self.REPLY_PONG})

        if action == self.ECHO:
            return ProtocolMessage.success({"text": msg.data["text"]})

        if action == self.TIME:
            now = datetime.datetime.now().strftime(self.TIME_FORMAT)
            return ProtocolMessage.success({"time": now})

        if action == self.EXIT:
            return ProtocolMessage.success({"reply": self.REPLY_BYE})

        if action == self.CLIENTS:
            return ProtocolMessage.success({"count": self.__server.client_count()})

        return self.__server.router.route(msg, self.__session_id)

    def __reply(self, message: ProtocolMessage) -> bool:
        """
        שולחת הודעה ללקוח. מחזירה True אם נשלחה, ו-False אם השליחה נכשלה.
        """
        try:
            Protocol.send(self.__sock, message)
            return True

        except (OSError, ProtocolError):  # כולל ConnectionError ותשובה גדולה מדי
            return False

    def stop(self) -> None:
        """
        עוצרת את ה-handler מבחוץ בזמן סגירת השרת. shutdown ו-close משחררים את
        ה-recv החסום, וכך ה-Thread מסתיים.
        """
        try:
            self.__sock.shutdown(socket.SHUT_RDWR)

        except OSError:
            pass

        # ב-Windows shutdown לבדו לא תמיד מעיר recv חסום ב-thread אחר,
        # ולכן סוגרים גם את ה-socket (סגירה כפולה ב-with של __serve בטוחה).
        try:
            self.__sock.close()

        except OSError:
            pass
