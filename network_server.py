import socket
import threading

from client_handler import ClientHandler
from database import SessionLocal
from init_db import init_db
from request_router import RequestRouter


class NetworkServer:
    """
    שרת TCP שמקבל כמה לקוחות במקביל, ClientHandler לכל חיבור. רשימת ה-handlers
    מוגנת ב-lock, ו-RequestRouter אחד משותף לכולם.
    """

    DEFAULT_IP = "127.0.0.1"
    DEFAULT_PORT = 8000
    BACKLOG = 5          # כמה חיבורים יכולים לחכות בתור ל-accept
    JOIN_TIMEOUT = 2     # כמה שניות מחכים לכל handler בזמן סגירה

    def __init__(self, ip: str = DEFAULT_IP, port: int = DEFAULT_PORT,
                 session_factory=SessionLocal) -> None:
        """
        יוצרת את שקע ההאזנה ומתחילה להאזין, בלי לקבל עדיין לקוחות. OSError אם
        הפורט תפוס או שהכתובת לא תקינה.
        """
        self.__handlers = []
        self.__lock = threading.Lock()
        # router אחד לכל ה-handlers, כדי שמצב ההתחברות יהיה משותף לשרת כולו
        self.__router = RequestRouter(session_factory)

        self.__server = socket.socket()
        try:
            # מאפשר להפעיל מחדש את השרת על אותו פורט מיד אחרי סגירה
            self.__server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.__server.bind((ip, port))
            self.__server.listen(self.BACKLOG)
            # timeout קצר מאפשר לזהות בקשת עצירה גם כשהשרת ממתין ב-accept.
            self.__server.settimeout(0.5)
        except OSError:
            self.__server.close()
            raise

    @property
    def router(self) -> RequestRouter:
        """
        ה-RequestRouter המשותף, לשימוש ה-handlers. לקריאה בלבד.
        """
        return self.__router

    def start(self) -> None:
        """
        לולאת ה-accept: יוצרת handler לכל לקוח. רצה עד שגיאה או CTRL + C, ואז
        סוגרת את השרת.
        """
        ip, port = self.__server.getsockname()
        print(f"- Server: Listening on {ip}:{port}\n")

        try:
            while True:
                try:
                    client_socket, address = self.__server.accept()
                except socket.timeout:
                    # ה-timeout מאפשר לזהות שקע האזנה שנסגר מ-Thread אחר.
                    if self.__server.fileno() == -1:
                        break
                    continue
                except OSError:
                    if self.__server.fileno() == -1:
                        break
                    raise

                handler = ClientHandler(client_socket, address, self)

                # רושמים את ה-handler לפני start כדי ש-CLIENTS יספור אותו נכון
                with self.__lock:
                    self.__handlers.append(handler)

                try:
                    handler.start()

                except RuntimeError as e:
                    # ה-Thread לא הופעל (למשל אין משאבים ליצירת Thread חדש).
                    # ה-handler לא ירוץ ולכן גם לא יסיר את עצמו, וה-socket לא ייסגר
                    # על ידו, אז השרת מנקה בעצמו וממשיך לקבל לקוחות אחרים.
                    print(f"- Server: Could not start handler for {address[0]}:{address[1]} - {e}\n")
                    self.remove_handler(handler)
                    client_socket.close()

        except OSError as e:
            # שגיאת accept לא צפויה; סגירת socket יזומה מטופלת בלולאה עצמה.
            print(f"- Server: Stopped accepting connections - {e}\n")

        except KeyboardInterrupt:
            print("- Server: Stopped by user (CTRL + C)\n")

        except Exception as e:
            print(f"- Server: Error - {e}\n")

        finally:
            print("- Server: Shutting down\n")
            self.__shutdown()

    def remove_handler(self, handler: ClientHandler) -> None:
        """
        מסירה handler מהרשימה. בטוחה לקריאה גם אם הוא כבר הוסר.
        """
        with self.__lock:
            if handler in self.__handlers:
                self.__handlers.remove(handler)

    def client_count(self) -> int:
        """
        מחזירה את מספר ה-handlers הרשומים ברגע הקריאה.
        """
        with self.__lock:
            return len(self.__handlers)

    def __shutdown(self) -> None:
        """
        סוגרת את שקע ההאזנה, עוצרת את כל ה-handlers ומחכה שיסיימו. stop ו-join
        נקראים מחוץ ל-lock, כדי שלא יהיה deadlock עם remove_handler.
        """
        try:
            self.__server.close()
            print("- Server: Socket closed\n")

        except OSError:
            # ייתכן שהשקע כבר נסגר על ידי מערכת ההפעלה או על ידי בדיקה.
            pass

        except Exception as e:
            print(f"- Server: Error - {e}\n")

        # מעתיקים את הרשימה כדי לעבור עליה בלי להחזיק את ה-Lock
        with self.__lock:
            handlers_copy = self.__handlers.copy()

        # stop משחרר את ה-recv החסום של כל handler
        for handler in handlers_copy:
            handler.stop()

        # מחכים שכל handler יסיים (לכל היותר JOIN_TIMEOUT שניות לכל אחד)
        still_running = []
        for handler in handlers_copy:
            handler.join(self.JOIN_TIMEOUT)
            if handler.is_alive():
                still_running.append(handler.name)

        # אין לנקות ידנית handlers שעדיין רצים: כל אחד מסיר את עצמו
        # ב-finally של run. כך handler איטי לא נעלם מהרשימה לפני שסיים.
        if still_running:
            print(f"- Server: Handlers still running: {', '.join(still_running)}\n")
        else:
            print("- Server: All handlers stopped\n")


if __name__ == "__main__":
    # נק' כניסה והתחלת השרת
    init_db()
    NetworkServer().start()
