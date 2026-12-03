"""File names and messages for Quick Export. Plain Python, no Cinema 4D needed, so it can be tested anywhere."""
import os
import re

_EXTENSION = re.compile(r"\.[A-Za-z0-9]{1,5}$")
_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_NUMBER_AT_END = re.compile(r"[0-9]+$")
_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % i for i in range(1, 10)} | {"LPT%d" % i for i in range(1, 10)}
# Files an export writes next to the one it is named for, named like it.
_COMPANIONS = {"obj": ["mtl"]}
UNTITLED = "未标题"
MAX_NAME_LENGTH = 150
LOW_DISK_BYTES = 1024 * 1024 * 1024
MAX_LISTED_ASSETS = 10
EMPTY_SCENE = "场景是空的，没有导出。"


def _without_extension(doc_name, has_file):
    """A scene saved as (or opened from) a file loses its extension; any other scene only a .c4d it may carry."""
    if has_file:
        return _EXTENSION.sub("", doc_name)
    return doc_name[:-4] if doc_name.lower().endswith(".c4d") else doc_name


def _stem(doc_name, has_file):
    """The scene name made safe as a Windows file name, without its extension."""
    stem = _FORBIDDEN.sub("_", _without_extension(doc_name, has_file))
    stem = stem[:MAX_NAME_LENGTH].rstrip(" .")
    if not stem.strip():
        stem = UNTITLED
    if stem.split(".")[0].strip().upper() in _RESERVED:
        stem = "_" + stem
    return stem


def _free(stem, names, endings):
    """stem while no name in names is stem with one of endings; otherwise stem_001, stem_002 … one past the highest
    number in names, so the newest export always has the highest number. Like Windows, it ignores case."""
    names = {name.lower() for name in names}
    endings = [ending.lower() for ending in endings]
    numbered = re.compile(re.escape(stem.lower()) + "_([0-9]{3,})(?:" + "|".join(map(re.escape, endings)) + ")")
    numbers = [int(match.group(1)) for match in map(numbered.fullmatch, names) if match]
    if any(stem.lower() + ending in names for ending in endings):
        numbers.append(0)
    return "%s_%03d" % (stem, max(numbers) + 1) if numbers else stem


def export_path(folder, doc_name, extension, has_file=True, names=()):
    """Where the scene called doc_name is exported to: <folder>\\<scene name>.<extension>.

    has_file is False for a scene that was never saved; its name ("未标题 1", or one typed into the panel's name
    box) carries no extension other than perhaps .c4d, so a dot in it stays. names are those already in folder."""
    extension = extension.lower()
    endings = ["." + written for written in [extension] + _COMPANIONS.get(extension, [])]
    stem = _free(_stem(doc_name, has_file), names, endings)
    return os.path.join(folder, stem + "." + extension)


def success_message(path):
    return "已导出：" + path


def project_success_message(project_dir):
    return "已导出工程：" + project_dir


def project_folder(folder, doc_name, has_file=True, names=()):
    """Where a project with assets goes: <folder>\\<scene name>, holding the .c4d and its tex folder. names are those
    already in folder; a scene name in use gets a number, as in export_path."""
    return os.path.join(folder, _free(_stem(doc_name, has_file), names, [""]))


def editable_name(doc_name, has_file):
    """The scene name as the 快速导出 panel's name box shows it, without its extension."""
    return _without_extension(doc_name, has_file)


def scene_name(text, has_file):
    """The new scene name for what was typed in the 快速导出 panel's name box. Returns (name, None), or (None, why not).

    A scene saved as a file keeps its .c4d extension, as Cinema 4D shows it; an unsaved one has none."""
    name = text.strip()
    if name.lower().endswith(".c4d"):
        name = name[:-4]
    name = name.rstrip(" .").strip()
    if not name:
        return None, "请填写名字。"
    if _FORBIDDEN.search(name):
        return None, '名字里不能有这些字符：\\ / : * ? " < > |'
    return (name + ".c4d" if has_file else name), None


def squeeze(text, fits, folder=False):
    """What a box of the 快速导出 panel shows of text: all of it if fits(text), otherwise as much as fits with … for
    the rest. A name keeps its start (期末作业…); a folder keeps its end, whole folder names first (…\\exports), and
    only when even its last folder name is too long, as much of that as fits (…ports)."""
    if fits(text):
        return text
    if folder:
        separator = "\\" if "\\" in text else "/"
        parts = text.split(separator)
        for count in range(len(parts) - 1, 0, -1):
            ending = "…" + separator + separator.join(parts[-count:])
            if fits(ending):
                return ending
        shorter = ("…" + text[cut:] for cut in range(1, len(text)))
    else:
        shorter = (text[:keep].rstrip() + "…" for keep in range(len(text) - 1, 0, -1))
    return next((candidate for candidate in shorter if fits(candidate)), "…")


def step_number(name, step):
    """name with the number at its end one up (step 1) or one down (step -1), like the - and + by Blender's file
    name box: 椅子 → 椅子1 → 椅子2, and back down to 椅子. A number written with leading zeros keeps its width:
    椅子09 → 椅子10, 椅子01 → 椅子00."""
    match = _NUMBER_AT_END.search(name)
    if match is None:
        return name + "1" if step > 0 else name
    digits = match.group()
    head, number = name[:match.start()], max(0, int(digits) + step)
    width = len(digits) if digits.startswith("0") else 0
    if number == 0 and not width and head:
        return head
    return head + str(number).zfill(width)


def missing_assets_message(project_dir, missing):
    """Text after a project export that could not find some textures; missing is [(file name, material), ...]."""
    lines = ["工程已导出：" + project_dir, "", "这些贴图没找到，没有复制："]
    for file_name, owner in missing[:MAX_LISTED_ASSETS]:
        lines.append("· %s（%s）" % (file_name, owner) if owner else "· " + file_name)
    if len(missing) > MAX_LISTED_ASSETS:
        lines.append("· ……还有 %d 个" % (len(missing) - MAX_LISTED_ASSETS))
    return "\n".join(lines)


def folder_message(folder, error):
    """Text for a folder that could not be created; error is the OSError that stopped it."""
    return "没法建立文件夹：%s\n\n%s\n\n可以在“快速导出设置”里换一个文件夹。" % (folder, getattr(error, "strerror", None) or error)


def failure_message(path, free_bytes):
    """Text for a failed export; free_bytes is the free space on the target drive, or None if unknown."""
    lines = ["导出失败：" + path, "", "可能的原因：", "· 场景里没有这个格式能导出的内容"]
    if free_bytes is not None and free_bytes < LOW_DISK_BYTES:
        drive = os.path.splitdrive(path)[0].rstrip(":")
        disk = drive + " 盘" if drive else "磁盘"
        lines.append("· %s空间不够（剩 %d MB）" % (disk, free_bytes // (1024 * 1024)))
    return "\n".join(lines)
