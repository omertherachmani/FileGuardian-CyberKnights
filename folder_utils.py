
def normalize_folder_path(path):

    if len(path) == 0:
        return "/"

    path = path.replace("\\","/")
    words = path.split("/")

    clean = []
    for word in words:
        word = word.strip()
        if word != "":
            clean.append(word)

    if not clean:
        return "/"
    result = "/".join(clean)

    return "/"+result+"/"




