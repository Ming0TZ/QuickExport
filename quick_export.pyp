"""快速导出: buttons that export the whole scene as FBX, OBJ, STL or C4D, or as a project with its textures, without
asking where, into the folder chosen in 快速导出设置 (C:\\TEMP3D by default). The 快速导出 panel has a button for each,
a box for the scene name the exported files take and a box for that folder."""
import os
import sys

import c4d

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))

if PLUGIN_DIR not in sys.path:
    sys.path.insert(0, PLUGIN_DIR)
# Drop cached modules so "Reload Python Plugins" picks up code changes.
for _name in [n for n in sys.modules if n == "quickexport" or n.startswith("quickexport.")]:
    del sys.modules[_name]

from quickexport import dialog, exporter  # noqa: E402

# Ids Maxon reserves for testing: any plugin may use them, and of two plugins with the same id only the first to load
# gets registered. Replace them with ids registered at plugincafe.maxon.net before publishing (see CONTRIBUTING.md).
# In the order the 快速导出 panel lists them, which is also the order of Cinema 4D's own menu.
EXPORT_COMMANDS = (
    (1000004, "c4d", "C4D"),
    (1000008, "fbx", "FBX"),
    (1000009, "obj", "OBJ"),
    (1000010, "stl", "STL"),
)
PROJECT_COMMAND = 1000005
PANEL_COMMAND = 1000003
SETTINGS_COMMAND = 1000006
PROJECT_LABEL = "工程（包含资源）"
PROJECT_BUTTON = "归档"  # the 快速导出 panel's name for it, short enough for the narrow strip


def report(result):
    """A clean export only shows in the status bar; failures and missing textures get a message box."""
    print("[快速导出] " + result.message)
    if result.ok:
        c4d.StatusSetText(result.message.split("\n")[0])
    if not result.ok or result.missing:
        c4d.gui.MessageDialog(result.message)


class QuickExportCommand(c4d.plugins.CommandData):
    def __init__(self, fmt):
        self.fmt = fmt

    def Execute(self, doc):
        report(exporter.export_document(doc, self.fmt, exporter.export_folder()))
        return True


class ProjectCommand(c4d.plugins.CommandData):
    def Execute(self, doc):
        report(exporter.export_project(doc, exporter.export_folder()))
        return True


class PanelCommand(c4d.plugins.CommandData):
    """快速导出, the only entry in the Extensions menu: opens the 快速导出 panel. Docked in a layout, Cinema 4D brings
    the panel back with the layout."""

    def __init__(self, exports):
        self.exports = exports
        self.panel = None

    def _panel(self):
        if self.panel is None:
            self.panel = dialog.Panel(self.exports, SETTINGS_COMMAND, c4d.CallCommand, c4d.gui.MessageDialog,
                                      c4d.StatusSetText, exporter.export_folder, exporter.save_export_folder)
        return self.panel

    def Execute(self, doc):
        return self._panel().Open(dialog.PANEL_KIND, PANEL_COMMAND, -1, -1, dialog.PANEL_WIDTH, 0)

    def RestoreLayout(self, sec_ref):
        return self._panel().Restore(PANEL_COMMAND, sec_ref)


class SettingsCommand(c4d.plugins.CommandData):
    def Execute(self, doc):
        settings_window = dialog.SettingsDialog(exporter.settings_file(), exporter.default_folder())
        settings_window.Open(c4d.DLG_TYPE_MODAL, 0, -1, -1, 480, 0)
        return True


def register(plugin_id, name, icon, help_text, command, in_menu=False):
    """Commands are kept out of the Extensions menu unless in_menu; the panel runs them, and Shift+C still finds them
    for anyone who wants one as a button of its own."""
    if c4d.plugins.FindPlugin(plugin_id) is not None:
        print("[快速导出] 插件 ID %d 已被其他插件占用，“%s”没有注册" % (plugin_id, name))
        return
    flags = 0 if in_menu else c4d.PLUGINFLAG_HIDEPLUGINMENU
    c4d.plugins.RegisterCommandPlugin(plugin_id, name, flags, dialog.load_icon(icon), help_text, command)


def register_all():
    folder = "设置的导出文件夹（默认 %s）" % exporter.default_folder()
    exports = []
    for plugin_id, fmt, label in EXPORT_COMMANDS:
        if fmt == "c4d":
            help_text = "把整个场景另存一份 .c4d 到%s，不带贴图，重名时自动加 _001、_002……" % folder
        else:
            help_text = "把整个场景导出为 %s，保存到%s，重名时自动加 _001、_002……" % (label, folder)
        register(plugin_id, "快速导出 " + label, fmt, help_text, QuickExportCommand(fmt))
        exports.append((plugin_id, label, help_text))
    help_text = "把场景和用到的贴图一起存到%s里的同名文件夹，重名时自动加 _001、_002……" % folder
    register(PROJECT_COMMAND, "快速导出 " + PROJECT_LABEL, "project", help_text, ProjectCommand())
    exports.append((PROJECT_COMMAND, PROJECT_BUTTON, "%s（%s）：%s" % (PROJECT_BUTTON, PROJECT_LABEL, help_text)))
    register(PANEL_COMMAND, "快速导出", "panel",
             "打开快速导出面板：一键导出 C4D、FBX、OBJ、STL 和归档（工程包含资源），在面板里直接改场景名和导出路径",
             PanelCommand(exports), in_menu=True)
    register(SETTINGS_COMMAND, "快速导出设置", "settings", "设置快速导出把文件存到哪个文件夹", SettingsCommand())


if __name__ == "__main__":
    register_all()
