"""Export a whole Cinema 4D document to the chosen folder without asking where.

It returns an ExportResult instead of showing dialogs, so it can also run where nobody can click one.
"""
import os
import shutil
import sys

import c4d

from . import naming, settings

SETTINGS_FILE_NAME = "quick_export.json"

# The same ids in the 2023, 2024 and 2026 SDKs. Numbers rather than c4d constants because the constant names
# differ between versions (STL is FORMAT_STL_EXPORT in 2026).
FORMAT_IDS = {"fbx": 1026370, "obj": 1030178, "stl": 1001021, "c4d": 1001026}

_DONT_ADD_TO_RECENT = getattr(c4d, "SAVEDOCUMENTFLAGS_DONTADDTORECENTLIST", 4)


def _flag(name, value):
    return getattr(c4d, name, value)


# 保存工程（包含资源） without dialogs, leaving the open document as it was even when textures are missing.
# The numbers are the same in the 2023, 2024 and 2026 SDKs.
_PROJECT_FLAGS = (_flag("SAVEPROJECT_ASSETS", 1 << 1) | _flag("SAVEPROJECT_SCENEFILE", 1 << 2)
                  | _flag("SAVEPROJECT_PROGRESSALLOWED", 1 << 7) | _flag("SAVEPROJECT_DONTTOUCHDOCUMENT", 1 << 8)
                  | _flag("SAVEPROJECT_DONTFAILONMISSINGASSETS", 1 << 9)
                  | _flag("SAVEPROJECT_USEDOCUMENTNAMEASFILENAME", 1 << 11))
_COPY_FILE_ASSETS = _flag("SAVEPROJECT_ASSETLINKS_COPY_FILEASSETS", 1 << 15)
_COPY_NODE_ASSETS = _flag("SAVEPROJECT_ASSETLINKS_COPY_NODEASSETS", 1 << 16)
# The C4D exporter's "Copy File Assets to Texture Folder" and "Copy Node Assets to Scene Database" settings.
_SETTING_COPY_FILE_ASSETS, _SETTING_COPY_NODE_ASSETS = 2000, 2001


class ExportResult(object):
    def __init__(self, ok, message, path=None, missing=()):
        self.ok = ok
        self.message = message
        self.path = path
        self.missing = list(missing)


def settings_file():
    """quick_export.json in this Cinema 4D version's preferences folder."""
    return os.path.join(c4d.storage.GeGetC4DPath(c4d.C4D_PATH_PREFS), SETTINGS_FILE_NAME)


def default_folder():
    return settings.default_folder(sys.platform, os.path.expanduser("~"))


def export_folder(settings_path=None):
    """The folder picked in 快速导出设置, or the default when none was picked."""
    return settings.load_folder(settings_path or settings_file(), default_folder())


def save_export_folder(folder):
    """Make folder the export folder, as 快速导出设置 does; raises OSError when the settings cannot be saved."""
    settings.save_folder(settings_file(), folder)


def has_file(doc):
    """Whether doc was saved as, or opened from, a file; a scene that never was has no folder."""
    return bool(doc.GetDocumentPath())


def export_document(doc, fmt, folder):
    """Export doc as fmt ("fbx", "obj", "stl" or "c4d") into folder with the format's current settings. A file of the
    same name stays; the export then gets the next number (场景_001.fbx)."""
    if doc.GetFirstObject() is None:
        return ExportResult(False, naming.EMPTY_SCENE)
    try:
        os.makedirs(folder, exist_ok=True)
        names = os.listdir(folder)
    except OSError as error:
        return ExportResult(False, naming.folder_message(folder, error))
    path = naming.export_path(folder, doc.GetDocumentName(), fmt, has_file(doc), names)
    was_changed = doc.GetChanged()
    c4d.StopAllThreads()
    # Without SAVEDOCUMENTFLAGS_DIALOGSALLOWED the exporter shows no options dialog and uses its current settings.
    saved = c4d.documents.SaveDocument(doc, path, _DONT_ADD_TO_RECENT, FORMAT_IDS[fmt])
    # Saving a .c4d copy clears the "unsaved changes" mark although the user's own file was not saved.
    if was_changed and not doc.GetChanged():
        doc.SetChanged()
    if saved:
        return ExportResult(True, naming.success_message(path), path)
    return ExportResult(False, naming.failure_message(path, _free_bytes(folder)), path)


def export_project(doc, folder):
    """Save doc with its textures into <folder>\\<scene name>, like 保存工程（包含资源）, without changing doc. When
    that folder is there, the project goes into the next numbered one (场景_001\\场景_001.c4d).

    Textures that cannot be found are listed in result.missing; the project is saved anyway."""
    if doc.GetFirstObject() is None:
        return ExportResult(False, naming.EMPTY_SCENE)
    try:
        os.makedirs(folder, exist_ok=True)
        names = os.listdir(folder)
    except OSError as error:
        return ExportResult(False, naming.folder_message(folder, error))
    name = doc.GetDocumentName()
    target = naming.project_folder(folder, name, has_file(doc), names)
    found, missing = [], []
    # Cinema 4D names the .c4d in the project after the scene and cuts what follows its last dot as if it were an
    # extension. A scene without a file has none (椅子1.5), so it is called 椅子1.5.c4d for the moment. A scene with a
    # file keeps its name: renaming it would mark it as changed.
    renamed = not has_file(doc) and "." in name and not name.lower().endswith(".c4d")
    if renamed:
        doc.SetDocumentName(name + ".c4d")
    saved_as = doc.GetDocumentName()
    c4d.StopAllThreads()
    try:
        saved = c4d.documents.SaveProject(doc, _PROJECT_FLAGS | _asset_link_flags(), target, found, missing)
    finally:
        # The progress bar SaveProject shows keeps spinning after it returns, until something clears the status bar.
        c4d.StatusClear()
        if renamed:
            doc.SetDocumentName(name)
    if not saved:
        return ExportResult(False, naming.failure_message(target, _free_bytes(folder)), target)
    _name_like_its_folder(target, saved_as)
    lost = []
    for asset in missing:
        file_name = os.path.basename(str(asset.get("filename", "")))
        owner = str(asset.get("assetname", ""))
        lost.append((file_name, "" if owner == file_name else owner))
    if lost:
        return ExportResult(True, naming.missing_assets_message(target, lost), target, lost)
    return ExportResult(True, naming.project_success_message(target), target)


def _name_like_its_folder(project, saved_as):
    """Give the .c4d in the project folder that folder's name, when the folder got a number (项目_001\\项目.c4d
    becomes 项目_001\\项目_001.c4d). saved_as is the scene name SaveProject named the .c4d after."""
    stem = saved_as.rsplit(".", 1)[0] if "." in saved_as else saved_as
    made = os.path.join(project, stem + ".c4d")
    wanted = os.path.join(project, os.path.basename(project) + ".c4d")
    if made != wanted:
        try:
            os.rename(made, wanted)
        except OSError:
            pass  # The project is complete either way; its .c4d then keeps the scene's name.


def _asset_link_flags():
    """Copy asset-browser files and node assets when the C4D exporter's own settings say so."""
    flags = 0
    saver = c4d.plugins.FindPlugin(FORMAT_IDS["c4d"], c4d.PLUGINTYPE_SCENESAVER)
    data = {}
    if saver is not None and saver.Message(c4d.MSG_RETRIEVEPRIVATEDATA, data) and data.get("imexporter") is not None:
        options = data["imexporter"]
        if options[_SETTING_COPY_FILE_ASSETS]:
            flags |= _COPY_FILE_ASSETS
        if options[_SETTING_COPY_NODE_ASSETS]:
            flags |= _COPY_NODE_ASSETS
    return flags


def _free_bytes(folder):
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return None
