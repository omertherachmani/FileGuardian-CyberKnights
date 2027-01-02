import tempfile
from threading import Lock

import gradio as gr

from network_client import NetworkClient
from protocol import Protocol, ProtocolError, ProtocolMessage

PERMISSIONS = {"Download": "can_download", "Edit": "can_edit", "Delete": "can_delete"}


class GradioClientUI:
    """
    ממשק Gradio לכספת (משימה 9). לכל לשונית בדפדפן יש NetworkClient משלה, וכל
    פעולה נשלחת לשרת, שבודק את הזהות וההרשאות.
    """
    def __init__(self, ip=NetworkClient.DEFAULT_IP, port=NetworkClient.DEFAULT_PORT):
        """
        שומרת את כתובת השרת, יוצרת את מילון החיבורים ואת ה-lock ובונה את המסך.
        """
        self.__clients = {}  # חיבור נפרד לכל לשונית בדפדפן
        self.__lock = Lock()
        self.__address = (ip, port)
        self.demo = self.__build()

    def launch(self, **kwargs):
        """
        מפעילה את שרת ה-Gradio.
        """
        self.demo.launch(**kwargs)

    # ---------- תקשורת ----------
    def __send(self, request, action, data=None, content=None):
        """
        שולחת בקשה לשרת בחיבור של הלשונית ומחזירה את התשובה. תקלת תקשורת
        מוחזרת כהודעת שגיאה עם הקוד CONNECTION.
        """
        try:
            with self.__lock:
                client = self.__clients.get(request.session_hash)
                if client is None or not client.connected:
                    client = NetworkClient(*self.__address)
                    self.__clients[request.session_hash] = client
            return client.request(ProtocolMessage.request(action, data, content))
        except (OSError, ProtocolError, ValueError) as e:
            return ProtocolMessage.error("CONNECTION", f"Connection error: {e}")

    def __close(self, request: gr.Request):
        """
        סוגרת ומסירה את החיבור של הלשונית.
        """
        with self.__lock:
            client = self.__clients.pop(request.session_hash, None)
        if client:
            client.close()

    # ---------- רענון המסך ----------
    def __view(self, request, message=""):
        """
        טוענת מחדש את הקבצים שלי ואת הקבצים המשותפים ומנקה את הבחירה.
        """
        mine = self.__send(request, "LIST_MY_FILES")
        shared = self.__send(request, "LIST_SHARED_FILES")
        my_rows = []
        shared_rows = []
        choices = []

        for f in mine.data.get("files", []):
            my_rows.append([f["file_id"], f["original_name"], f["folder_path"], f["size_bytes"]])
            label = f'{f["original_name"]} ({f["file_id"]})'
            choices.append((label, f["file_id"]))

        for f in shared.data.get("files", []):
            allowed = self.__permission_names(f)
            shared_rows.append([f["file_id"], f["original_name"], f["owner_username"], allowed])
            label = f'{f["original_name"]} ({f["file_id"]})'
            choices.append((label, f["file_id"]))

        if not message and mine.status == "error":
            message = mine.message

        if not message and shared.status == "error":
            message = shared.message

        # טבלה ריקה מקבלת None
        if not my_rows:
            my_rows = None
        if not shared_rows:
            shared_rows = None

        return (message, gr.update(value=my_rows), gr.update(value=shared_rows),
                gr.update(choices=choices, value=None), gr.update(value=None), None)

    def __permission_names(self, item):
        """
        מחזירה את שמות ההרשאות הדלוקות, מופרדים בפסיקים.
        """
        names = []
        for name, key in PERMISSIONS.items():
            if item[key]:
                names.append(name)
        return ", ".join(names)

    def __do(self, request, action, data, done, content=None):
        """
        מבצעת פעולה ומרעננת את המסך עם הודעת הצלחה או שגיאה.
        """
        res = self.__send(request, action, data, content)
        if res.status == "error":
            return self.__view(request, res.message)
        return self.__view(request, done)

    # ---------- חשבון ----------
    def __show_register(self):
        """
        עוברת למסך ההרשמה.
        """
        return gr.update(visible=False), gr.update(visible=True), ""

    def __show_login(self):
        """
        חוזרת למסך ההתחברות ומנקה את שדות ההרשמה.
        """
        return gr.update(visible=True), gr.update(visible=False), "", "", "", ""

    def __register(self, username, password, confirm, request: gr.Request):
        """
        בודקת שהסיסמאות תואמות ושולחת REGISTER.
        """
        # בשגיאה נשארים במסך ההרשמה והשדות לא משתנים
        stay = (gr.update(), gr.update())
        keep = (gr.update(), gr.update(), gr.update())

        if password != confirm:
            return (*stay, "Passwords do not match", *keep)

        data = {"username": username.strip(), "password": password}
        res = self.__send(request, "REGISTER", data)
        if res.status == "error":
            return (*stay, res.message, *keep)

        # הצלחה: חוזרים למסך ההתחברות
        return (gr.update(visible=True), gr.update(visible=False),
                "Registered successfully, you can log in", "", "", "")

    def __login(self, username, password, request: gr.Request):
        """
        שולחת LOGIN, ובהצלחה מציגה את המסך הראשי עם שם המשתמש.
        """
        data = {"username": username.strip(), "password": password}
        res = self.__send(request, "LOGIN", data)

        if res.status == "error":
            # נשארים במסך ההתחברות
            empty_view = ("", None, None, gr.update(), None, None)
            return (gr.update(visible=True), gr.update(visible=False), res.message, "",
                    "", *empty_view)

        view = self.__view(request)
        return (gr.update(visible=False), gr.update(visible=True), "", "",
                data["username"], *view)

    def __logout(self, request: gr.Request):
        """
        שולחת LOGOUT, סוגרת את החיבור ומנקה את המסך.
        """
        self.__send(request, "LOGOUT")
        self.__close(request)
        return self.__login_page("Logged out")

    def __login_page(self, text):
        """
        מחזירה למסך ההתחברות ומנקה את כל המידע האישי מהשדות.
        """
        return (gr.update(visible=True), gr.update(visible=False), text,
                "", "", "",          # שם משתמש, סיסמה, המשתמש המחובר
                "", "", [], None,    # שם חדש, משתמש יעד, הרשאות, קובץ להעלאה
                "", None, None, gr.update(choices=[], value=None), None, None)

    def __check_session(self, request: gr.Request):
        """
        רצה אחרי כל פעולה. אם החיבור נפל או שהמשתמש כבר לא מחובר, מחזירה
        למסך ההתחברות, ואחרת לא משנה דבר.
        """
        res = self.__send(request, "LIST_MY_FILES")
        if res.error_code in ("NOT_AUTHENTICATED", "CONNECTION"):
            return self.__login_page("Disconnected, please log in again")
        return tuple(gr.update() for _ in range(16))

    # ---------- קבצים ----------
    def __upload(self, path, request: gr.Request):
        """
        מעלה את הקובץ שנבחר, עד 5MiB.
        """
        if not path:
            return (*self.__view(request, "No file selected"), gr.update())
        with open(path, "rb") as f:
            content = f.read()
        if len(content) > Protocol.MAX_FILE_SIZE:
            view = self.__view(request, "The file is too large (maximum 5 MiB)")
            return (*view, gr.update())
        # שם הקובץ הוא החלק שאחרי הלוכסן האחרון
        filename = path.replace("\\", "/").split("/")[-1]
        data = {"filename": filename, "folder_path": "/"}
        res = self.__send(request, "UPLOAD_FILE", data, content)
        if res.status == "error":
            return (*self.__view(request, res.message), gr.update())
        return (*self.__view(request, "File uploaded"), None)

    def __download(self, file_id, request: gr.Request):
        """
        מורידה קובץ לתיקייה זמנית חדשה, בשם בטוח.
        """
        if file_id is None:
            return "No file selected", None
        res = self.__send(request, "DOWNLOAD_FILE", {"file_id": file_id})
        if res.status == "error":
            return res.message, None
        # שם בטוח: בלי תיקיות, בלי אות כונן ובלי נקודות בהתחלה
        name = res.data["filename"].replace("\\", "/").split("/")[-1]
        name = name.replace(":", "_").strip(". ")
        if name == "":
            name = "file"

        folder = tempfile.mkdtemp()  # תיקייה זמנית חדשה
        path = folder + "/" + name  # תיקייה ושם קובץ
        with open(path, "wb") as f:
            f.write(res.content or b"")
        return "The file is ready to download", path

    def __rename(self, file_id, new_name, request: gr.Request):
        """
        משנה את שם הקובץ שנבחר.
        """
        if file_id is None:
            return self.__view(request, "No file selected")
        data = {"file_id": file_id, "new_name": new_name.strip()}
        return self.__do(request, "RENAME_FILE", data, "File renamed")

    def __delete(self, file_id, request: gr.Request):
        """
        מוחקת את הקובץ שנבחר.
        """
        if file_id is None:
            return self.__view(request, "No file selected")
        return self.__do(request, "DELETE_FILE", {"file_id": file_id}, "File deleted")

    # ---------- הרשאות ----------
    def __permissions(self, file_id, request: gr.Request, message=""):
        """
        מציגה את ההרשאות על הקובץ שנבחר, לבעלים בלבד.
        """
        if file_id is None:
            return "No file selected", None
        res = self.__send(request, "GET_FILE_PERMISSIONS", {"file_id": file_id})
        if res.status == "error":
            if message:
                return message, None
            return res.message, None

        rows = []
        for p in res.data["permissions"]:
            allowed = self.__permission_names(p)
            if not allowed:
                allowed = "View only"
            rows.append([p["username"], allowed])

        if not rows:
            if not message:
                message = "This file is private"
            return message, gr.update(value=None)
        return message, gr.update(value=rows)

    def __share(self, file_id, target, chosen, request: gr.Request):
        """
        משתפת את הקובץ עם משתמש. הרשאת צפייה נוספת תמיד.
        """
        if file_id is None:
            return "No file selected", None
        permissions = {"can_view": True}
        for name, key in PERMISSIONS.items():
            permissions[key] = name in chosen
        res = self.__send(request, "SHARE_FILE", {"file_id": file_id,
                          "target_username": target.strip(), "permissions": permissions})
        return self.__permissions(file_id, request, res.message or "File shared")

    def __revoke(self, file_id, target, request: gr.Request):
        """
        מבטלת את ההרשאה של משתמש על הקובץ.
        """
        if file_id is None:
            return "No file selected", None
        res = self.__send(request, "REVOKE_PERMISSION",
                          {"file_id": file_id, "target_username": target.strip()})
        return self.__permissions(file_id, request, res.message or "Permission revoked")

    def __refresh(self, request: gr.Request):
        """
        מרעננת את המסך.
        """
        return self.__view(request)

    # ---------- בניית המסך ----------
    def __build(self):
        """
        בונה את המסכים ומחברת את הכפתורים לפעולות.
        """
        with gr.Blocks(title="CyberVault") as MyVault:
            gr.Markdown("# CyberVault")

            auth_msg = gr.Markdown()

            with gr.Column() as login_panel:
                user = gr.Textbox(label="Username")
                password = gr.Textbox(label="Password", type="password")
                login_btn = gr.Button("Log in", variant="primary")
                to_register_btn = gr.Button("Register")

            with gr.Column(visible=False) as register_panel:
                new_user = gr.Textbox(label="Username")
                new_pass = gr.Textbox(label="Password", type="password")
                confirm = gr.Textbox(label="Confirm password", type="password")
                register_btn = gr.Button("Create account", variant="primary")
                back_btn = gr.Button("Back to login")

            with gr.Column(visible=False) as main_panel:
                current_user = gr.Textbox(label="Logged in as", interactive=False)
                message = gr.Textbox(label="Message", interactive=False)
                files = gr.Dataframe(headers=["ID", "Name", "Folder", "Size"],
                                     label="My files", interactive=False)
                shared = gr.Dataframe(headers=["ID", "Name", "Owner", "Permissions"],
                                      label="Shared with me", interactive=False)
                upload = gr.File(label="Upload file", type="filepath")
                upload_btn = gr.Button("Upload")
                selected = gr.Dropdown(label="Choose a file", choices=[])
                with gr.Tab("Actions"):

                    download_btn = gr.Button("Download", variant="primary")
                    download_file = gr.File(label="File to download", interactive=False)
                    new_name = gr.Textbox(label="New name")
                    rename_btn = gr.Button("Rename")
                    delete_btn = gr.Button("Delete", variant="stop")
                with gr.Tab("Permissions"):
                    perms_btn = gr.Button("Show permissions")
                    perms = gr.Dataframe(headers=["User", "Permissions"], interactive=False)
                    target = gr.Textbox(label="Username")
                    chosen = gr.CheckboxGroup(list(PERMISSIONS), label="In addition to view")
                    share_btn = gr.Button("Share")
                    revoke_btn = gr.Button("Revoke")
                refresh_btn = gr.Button("Refresh")
                logout_btn = gr.Button("Log out")

            view = [message, files, shared, selected, perms, download_file]
            auth = [login_panel, main_panel, auth_msg, password, current_user, *view]
            reset = [login_panel, main_panel, auth_msg, user, password, current_user,
                     new_name, target, chosen, upload, *view]
            register_page = [login_panel, register_panel, auth_msg, new_user, new_pass, confirm]
            to_register_btn.click(self.__show_register, None,
                                  [login_panel, register_panel, auth_msg])
            back_btn.click(self.__show_login, None, register_page)
            register_btn.click(self.__register, [new_user, new_pass, confirm], register_page)
            login_btn.click(self.__login, [user, password], auth)
            logout_btn.click(self.__logout, None, reset)
            # הקובץ נשלח רק בלחיצה על הכפתור
            upload_btn.click(self.__upload, upload, [*view, upload]).then(
                self.__check_session, None, reset)
            download_btn.click(self.__download, selected, [message, download_file]).then(
                self.__check_session, None, reset)
            rename_btn.click(self.__rename, [selected, new_name], view).then(
                self.__check_session, None, reset)
            delete_btn.click(self.__delete, selected, view).then(
                self.__check_session, None, reset)
            perms_btn.click(self.__permissions, selected, [message, perms]).then(
                self.__check_session, None, reset)
            share_btn.click(self.__share, [selected, target, chosen], [message, perms]).then(
                self.__check_session, None, reset)
            revoke_btn.click(self.__revoke, [selected, target], [message, perms]).then(
                self.__check_session, None, reset)
            refresh_btn.click(self.__refresh, None, view).then(
                self.__check_session, None, reset)
            MyVault.unload(self.__close)
        return MyVault


if __name__ == "__main__":
    GradioClientUI().launch()