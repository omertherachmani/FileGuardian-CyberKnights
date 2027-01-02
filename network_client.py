import socket
from threading import Lock

from protocol import Protocol, ProtocolMessage, ProtocolError


class NetworkClient:
    """
    לקוח TCP לשימוש חוזר, ממסוף (run) וגם מה-UI (request). כל בקשה נשלחת ונענית
    תחת lock, ואחרי שגיאה, timeout או EXIT החיבור נסגר ולא משתמשים בו שוב.
    """
    # קבועים
    CONNECT_TIMEOUT: int = 5     # כמה שניות מחכים להתחברות לשרת
    REPLY_TIMEOUT: int = 10      # כמה שניות מחכים לתשובה מהשרת
    DEFAULT_IP = "127.0.0.1"
    DEFAULT_PORT = 8000
    EXIT = "EXIT"

    def __init__(self, ip: str = DEFAULT_IP, port: int = DEFAULT_PORT) -> None:
        """
        יוצרת את ה-socket ומתחברת לשרת. OSError אם ההתחברות נכשלה או שנגמר הזמן,
        וה-socket נסגר לפני כן.
        """
        self.__lock: Lock = Lock()
        self.__sock: socket.socket = socket.socket()
        self.__connected: bool = False
        self.address: tuple = (ip, port)

        try:
            self.__sock.settimeout(self.CONNECT_TIMEOUT)
            self.__sock.connect(self.address)
            self.__connected = True

        except OSError:
            self.close()
            raise

    @property
    def connected(self) -> bool:
        """
        האם החיבור לשרת פעיל, לקריאה בלבד.
        """
        return self.__connected

    def request(self, message: ProtocolMessage) -> ProtocolMessage:
        """
        שולחת בקשה ומחזירה את תשובת השרת, תחת lock. TimeoutError, ConnectionError או
        ProtocolError סוגרים את החיבור. ValueError אם ההודעה גדולה מדי, ואז לא נשלח
        דבר והחיבור נשאר תקין.
        """
        with self.__lock:
            if not self.__connected:
                raise ConnectionError("The client isn't connected")

            try:
                self.__sock.settimeout(self.REPLY_TIMEOUT)

                try:
                    Protocol.send(self.__sock, message)

                except ProtocolError as err:
                    # ההודעה גדולה מדי ולא נשלח כלום, לכן החיבור נשאר תקין
                    raise ValueError(str(err)) from err

                response = Protocol.receive(self.__sock)

                if response is None:
                    self._close_unlocked()
                    raise ConnectionError("The server closed the connection")

                if message.action == self.EXIT:
                    self._close_unlocked()

                return response

            except socket.timeout as err:
                self._close_unlocked()
                raise TimeoutError("תם הזמן להמתנה לתשובה מהשרת.") from err

            except (OSError, ProtocolError):
                self._close_unlocked()
                raise

    def close(self) -> None:
        """
        סוגרת את ה-socket ומסמנת שהחיבור לא פעיל. בטוחה לקריאה חוזרת.
        """
        with self.__lock:
            self._close_unlocked()

    def _close_unlocked(self) -> None:
        """
        הסגירה בפועל, ללא נעילה, כשה-lock כבר מוחזק. OSError לא מפיל את הלקוח.
        """
        self.__connected = False

        try:
            self.__sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

        try:
            self.__sock.close()
        except OSError:
            pass

    def run(self) -> None:
        """
        ממשק מסוף לבדיקות: קורא פקודות בפורמט ACTION|value|value עד EXIT או ניתוק,
        ובסוף סוגר את החיבור.
        """
        try:
            while self.__connected:
                line = input("Enter command:\n> ")

                try:
                    message = self._parse_input(line)

                except ValueError as e:
                    print(f"Invalid input: {e}")
                    continue

                try:
                    response = self.request(message)

                    if response.status == "error":
                        print(f"{response.error_code}: {response.message}")
                    else:
                        print(response.data)

                except ValueError as e:  # הודעה גדולה מדי, החיבור תקין
                    print(f"Invalid input: {e}")

        except (OSError, ProtocolError) as e:  # כולל ConnectionError ו-TimeoutError
            print(f"Client connection error: {e}")

        except (KeyboardInterrupt, EOFError):
            print("Client stopped by user")

        finally:
            self.close()

    def _parse_input(self, line: str) -> ProtocolMessage:
        """
        הופכת שורה כמו LOGIN|daniel|demo לבקשה, לפי Protocol.REQUEST_FIELDS.
        ValueError אם הפקודה לא מוכרת, אם מספר הערכים שגוי, או אם היא דורשת קובץ
        או מילון הרשאות ולכן זמינה רק דרך ה-UI.
        """
        action, *values = line.split("|")
        action = action.strip().upper()
        fields = Protocol.REQUEST_FIELDS.get(action)

        if fields is None:
            raise ValueError("unknown command")

        if action in ("UPLOAD_FILE", "DOWNLOAD_FILE", "SHARE_FILE"):
            raise ValueError("this command is available only in the UI")

        if len(values) != len(fields):
            raise ValueError(f"expected {action}|{'|'.join(fields)}")

        data = dict(zip(fields, values))

        if "file_id" in data:
            data["file_id"] = int(data["file_id"])

        return ProtocolMessage.request(action, data)


def main() -> None:
    """
    נקודת הכניסה ללקוח המסוף: מתחברת לשרת ברירת המחדל ומפעילה את run.
    """
    try:
        client = NetworkClient()

    except OSError as e:
        print(f"Could not connect to the server: {e}")
        return

    client.run()


if __name__ == "__main__":
    main()