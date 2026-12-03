"""Where Quick Export saves files: the default folder and the folder the user picked. Plain Python, no Cinema 4D."""
import json
import ntpath
import os
import posixpath
import re

WINDOWS_DEFAULT = "C:\\TEMP3D"


def default_folder(platform, home):
    """C:\\TEMP3D on Windows; TEMP3D in the home folder on macOS, which has no C: drive."""
    if platform.startswith("win"):
        return WINDOWS_DEFAULT
    return posixpath.join(home, "TEMP3D")


def normalize_folder(text, platform):
    """Tidy a folder the user typed or pasted. Returns (folder, None), or (None, why it is not usable)."""
    text = text.replace('"', "").strip()
    # Cinema 4D's path box turns a pasted "D:\path" (quoted, as Explorer copies it) into ./"D:/path".
    if text.startswith(("./", ".\\")) and re.match(r"^\s*([A-Za-z]:[\\/]|/)", text[2:]):
        text = text[2:].strip()
    if not text:
        return None, "请填写导出路径。"
    if platform.startswith("win"):
        # A drive letter (C:\...) or a network share (\\server\share...); "C:x" and "\x" depend on the current folder.
        if not re.match(r"^([A-Za-z]:[\\/]|[\\/]{2}[^\\/]+[\\/][^\\/]+)", text):
            return None, "请填写完整的路径，比如 C:\\TEMP3D。"
        return ntpath.normpath(text), None
    if not text.startswith("/"):
        return None, "请填写完整的路径，比如 /Users/你的名字/TEMP3D。"
    return posixpath.normpath(text), None


def load_folder(settings_file, default):
    """The saved export folder, or default when nothing usable was saved."""
    try:
        with open(settings_file, encoding="utf-8") as f:
            folder = json.load(f).get("export_folder")
    except (OSError, ValueError, AttributeError):
        return default
    return folder if isinstance(folder, str) and folder else default


def save_folder(settings_file, folder):
    """Save the export folder right away, so it survives a crash; raises OSError if the file cannot be written."""
    os.makedirs(os.path.dirname(settings_file), exist_ok=True)
    temporary = settings_file + ".tmp"
    with open(temporary, "w", encoding="utf-8") as f:
        json.dump({"export_folder": folder}, f, ensure_ascii=False, indent=2)
    os.replace(temporary, settings_file)
