from pathlib import Path
from folder_utils import normalize_folder_path
from models import VaultFile
from datetime import datetime

MAX_SIZE = 5 * 1024 * 1024

def upload_file(session, owner_id, source_path, folder_path="/"):
    normalized_folder_path = normalize_folder_path(folder_path)
    source = Path(source_path)
    raw = source.read_bytes()
    if len(raw) == 0:
        raise ValueError("Empty file")
    if len(raw) > MAX_SIZE:
        raise ValueError("The file is too large")

    file = VaultFile(owner_id = owner_id, original_name = source.name, folder_path = normalized_folder_path, content =raw,
                     size_bytes =len(raw), uploaded_at = datetime.now())

    session.add(file)
    session.flush()
    return file.id

