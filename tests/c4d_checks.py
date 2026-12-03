"""Checks that run inside Cinema 4D.

ExportDocumentTest, ProjectExportTest, ExportFolderTest, SettingsDialogTest and PanelTest use temporary
documents, folders and settings files; they do not touch the open documents or your saved settings, and open no
dialogs that wait for a click (the settings window and the 快速导出 panel are opened non-blocking and closed again).
PanelTest hands the panel its temporary scenes as if they were the active one, so your tabs stay as they are.
RegisteredCommandsTest needs the plugin installed and Cinema 4D restarted: it points the saved export folder at a
temporary folder, clicks the export commands on a temporary document it opens and closes again, and then puts your
saved setting back. If the active document is an empty untitled one, Cinema 4D closes it when a temporary
document opens and starts a new empty one afterwards, as it always does.

Run it from Cinema 4D's Script Manager: open this file there and execute it; the results show in the console. There
it checks the installed plugin, as a script run by Cinema 4D is not told where its own file is. Or exec this file
from outside, with __file__ set to its path, to check the copy it belongs to; exec it under another __name__ and
call run(["ExportDocumentTest", ...]) to run only some classes.
"""
import io
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import contextmanager, redirect_stdout

import c4d

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Run from the Script Manager, __file__ is not this file's path; then the installed plugin, which put its own folder
# on sys.path when Cinema 4D started, is the one that gets checked.
if os.path.isdir(os.path.join(PLUGIN_DIR, "quickexport")) and PLUGIN_DIR not in sys.path:
    sys.path.insert(0, PLUGIN_DIR)
# Drop cached modules so every run checks the code currently on disk.
for _name in [n for n in sys.modules if n == "quickexport" or n.startswith("quickexport.")]:
    del sys.modules[_name]

from quickexport import dialog, exporter, settings  # noqa: E402

WINDOWS_DEFAULT = "C:\\TEMP3D"
FULL_PATH_HINT = "请填写完整的路径，比如 C:\\TEMP3D。"


def _objects(op):
    while op:
        yield op
        for child in _objects(op.GetDown()):
            yield child
        op = op.GetNext()


def polygon_count(path):
    """Polygons Cinema 4D reads back from an exported file."""
    loaded = c4d.documents.LoadDocument(path, c4d.SCENEFILTER_OBJECTS, None)
    if loaded is None:
        return 0
    try:
        return sum(op.GetPolygonCount() for op in _objects(loaded.GetFirstObject()) if op.CheckType(c4d.Opolygon))
    finally:
        c4d.documents.KillDocument(loaded)


def object_types(path):
    """The types of the objects in a saved .c4d file."""
    loaded = c4d.documents.LoadDocument(path, c4d.SCENEFILTER_OBJECTS, None)
    if loaded is None:
        return []
    try:
        return [op.GetType() for op in _objects(loaded.GetFirstObject())]
    finally:
        c4d.documents.KillDocument(loaded)


def files_in(folder):
    """Every file under folder, as paths relative to it."""
    return sorted(os.path.relpath(os.path.join(parent, name), folder)
                  for parent, _, names in os.walk(folder) for name in names)


def document_state(doc):
    return doc.GetDocumentName(), doc.GetDocumentPath(), doc.GetChanged()


@contextmanager
def recording(module, name, calls):
    """Note each call of module.name in calls, and let it do its job as usual."""
    real = getattr(module, name)

    def note(*args, **kwargs):
        calls.append(name)
        return real(*args, **kwargs)

    setattr(module, name, note)
    try:
        yield
    finally:
        setattr(module, name, real)


class ExportDocumentTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="quickexport_")
        self.docs = []

    def tearDown(self):
        for doc in self.docs:
            c4d.documents.KillDocument(doc)
        shutil.rmtree(self.folder, ignore_errors=True)

    def scene(self, name, with_cube=True):
        doc = c4d.documents.BaseDocument()
        self.docs.append(doc)
        doc.SetDocumentName(name)
        if with_cube:
            doc.InsertObject(c4d.BaseObject(c4d.Ocube))
            doc.ExecutePasses(None, True, True, True, c4d.BUILDFLAGS_NONE)
        return doc

    def test_exports_every_format_as_a_file_c4d_can_read_back(self):
        doc = self.scene("场景.c4d")
        for fmt in ("fbx", "obj", "stl"):
            with self.subTest(fmt=fmt):
                expected = os.path.join(self.folder, "场景." + fmt)
                result = exporter.export_document(doc, fmt, self.folder)
                self.assertTrue(result.ok, result.message)
                self.assertEqual(result.path, expected)
                self.assertEqual(result.message, "已导出：" + expected)
                self.assertGreater(polygon_count(expected), 0)
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "场景.mtl")))

    def test_unsaved_scene_is_named_after_its_tab(self):
        result = exporter.export_document(self.scene("未标题 1"), "fbx", self.folder)
        self.assertTrue(result.ok, result.message)
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "未标题 1.fbx")))

    def test_a_dot_in_an_unsaved_scene_name_stays(self):
        result = exporter.export_document(self.scene("椅子1.5"), "fbx", self.folder)
        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.path, os.path.join(self.folder, "椅子1.5.fbx"))

    def test_a_file_of_the_same_name_stays_and_the_export_gets_001(self):
        path = os.path.join(self.folder, "重名.stl")
        with open(path, "wb") as f:
            f.write(b"old")
        result = exporter.export_document(self.scene("重名"), "stl", self.folder)
        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.path, os.path.join(self.folder, "重名_001.stl"))
        self.assertEqual(result.message, "已导出：" + result.path)
        self.assertGreater(polygon_count(result.path), 0)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), b"old")

    def test_creates_the_folder_when_it_is_missing(self):
        target = os.path.join(self.folder, "新", "更深")
        result = exporter.export_document(self.scene("建目录"), "obj", target)
        self.assertTrue(result.ok, result.message)
        self.assertTrue(os.path.isfile(os.path.join(target, "建目录.obj")))

    def test_does_not_export_an_empty_scene(self):
        result = exporter.export_document(self.scene("空", with_cube=False), "fbx", self.folder)
        self.assertFalse(result.ok)
        self.assertIn("场景是空的", result.message)
        self.assertEqual(os.listdir(self.folder), [])

    def test_reports_a_folder_that_cannot_be_created(self):
        blocker = os.path.join(self.folder, "是个文件")
        open(blocker, "wb").close()
        target = os.path.join(blocker, "子文件夹")
        result = exporter.export_document(self.scene("x"), "obj", target)
        self.assertFalse(result.ok)
        self.assertIn(target, result.message)

    def test_leaves_the_document_as_it_was(self):
        doc = self.scene("原样.c4d")
        doc.SetDocumentPath(os.path.join(self.folder, "项目"))
        before = (doc.GetDocumentName(), doc.GetDocumentPath(), doc.GetChanged())
        for fmt in ("fbx", "obj", "stl"):
            exporter.export_document(doc, fmt, self.folder)
            self.assertEqual((doc.GetDocumentName(), doc.GetDocumentPath(), doc.GetChanged()), before, fmt)

    def test_c4d_copy_holds_the_scene_and_keeps_the_unsaved_mark(self):
        doc = self.scene("场景.c4d")
        doc.SetDocumentPath(os.path.join(self.folder, "项目"))
        doc.SetChanged()
        before = document_state(doc)
        path = os.path.join(self.folder, "场景.c4d")
        result = exporter.export_document(doc, "c4d", self.folder)
        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.path, path)
        self.assertEqual(object_types(path), [c4d.Ocube])
        self.assertEqual(document_state(doc), before)


class ProjectExportTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="quickexport_")
        self.out = os.path.join(self.root, "导出")
        self.source = os.path.join(self.root, "原工程")
        self.docs = []

    def tearDown(self):
        for doc in self.docs:
            c4d.documents.KillDocument(doc)
        shutil.rmtree(self.root, ignore_errors=True)

    def textured_scene(self, name, folder, present=(), missing=()):
        """A scene saved in folder whose cube has one material per texture; present textures exist in folder\\tex."""
        os.makedirs(os.path.join(folder, "tex"), exist_ok=True)
        for texture in present:
            bitmap = c4d.bitmaps.BaseBitmap()
            bitmap.Init(16, 16)
            bitmap.Save(os.path.join(folder, "tex", texture), c4d.FILTER_PNG)
        doc = c4d.documents.BaseDocument()
        self.docs.append(doc)
        doc.SetDocumentName(name)
        doc.SetDocumentPath(folder)
        cube = c4d.BaseObject(c4d.Ocube)
        doc.InsertObject(cube)
        for texture in list(present) + list(missing):
            material = c4d.BaseMaterial(c4d.Mmaterial)
            material.SetName("材质 " + texture)
            shader = c4d.BaseShader(c4d.Xbitmap)
            shader[c4d.BITMAPSHADER_FILENAME] = texture
            material.InsertShader(shader)
            material[c4d.MATERIAL_COLOR_SHADER] = shader
            doc.InsertMaterial(material)
            cube.MakeTag(c4d.Ttexture)[c4d.TEXTURETAG_MATERIAL] = material
        return doc

    def test_saves_the_scene_and_its_textures_in_a_folder_named_after_it(self):
        doc = self.textured_scene("项目.c4d", self.source, present=["wood.png"])
        doc.SetChanged()
        before = document_state(doc)
        target = os.path.join(self.out, "项目")
        result = exporter.export_project(doc, self.out)
        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.path, target)
        self.assertEqual(result.message, "已导出工程：" + target)
        self.assertEqual(files_in(target), [os.path.join("tex", "wood.png"), "项目.c4d"])
        self.assertEqual(document_state(doc), before)

    def test_lists_missing_textures_and_still_exports(self):
        doc = self.textured_scene("项目.c4d", self.source, present=["wood.png"], missing=["丢了.png"])
        result = exporter.export_project(doc, self.out)
        self.assertTrue(result.ok, result.message)
        self.assertEqual([file_name for file_name, _ in result.missing], ["丢了.png"])
        self.assertIn("· 丢了.png（材质 丢了.png）", result.message)
        self.assertEqual(files_in(os.path.join(self.out, "项目")), [os.path.join("tex", "wood.png"), "项目.c4d"])

    def test_a_second_export_gets_its_own_numbered_folder(self):
        doc = self.textured_scene("项目.c4d", self.source, present=["wood.png"])
        first = exporter.export_project(doc, self.out)
        first_scene = os.path.join(first.path, "项目.c4d")
        os.utime(first_scene, (1000000000, 1000000000))
        second = exporter.export_project(doc, self.out)
        self.assertTrue(second.ok, second.message)
        self.assertEqual(second.path, os.path.join(self.out, "项目_001"))
        self.assertEqual(second.message, "已导出工程：" + second.path)
        self.assertEqual(files_in(second.path), [os.path.join("tex", "wood.png"), "项目_001.c4d"])
        self.assertEqual(os.path.getmtime(first_scene), 1000000000)
        self.assertEqual(document_state(doc), ("项目.c4d", self.source, True))

    def test_a_saved_scene_without_changes_stays_without_changes(self):
        doc = self.textured_scene("项目.c4d", self.source, present=["wood.png"])
        c4d.documents.SaveDocument(doc, os.path.join(self.source, "项目.c4d"), c4d.SAVEDOCUMENTFLAGS_DONTADDTORECENTLIST,
                                   exporter.FORMAT_IDS["c4d"])
        self.assertFalse(doc.GetChanged())
        exporter.export_project(doc, self.out)
        exporter.export_project(doc, self.out)
        self.assertEqual(document_state(doc), ("项目.c4d", self.source, False))

    def test_exporting_into_its_own_folder_keeps_the_textures(self):
        target = os.path.join(self.out, "项目")
        doc = self.textured_scene("项目.c4d", target, present=["wood.png"])
        with open(os.path.join(target, "tex", "wood.png"), "rb") as f:
            before = f.read()
        result = exporter.export_project(doc, self.out)
        self.assertTrue(result.ok, result.message)
        with open(os.path.join(target, "tex", "wood.png"), "rb") as f:
            self.assertEqual(f.read(), before)

    def test_unsaved_scene_gets_a_folder_named_after_its_tab(self):
        doc = c4d.documents.BaseDocument()
        self.docs.append(doc)
        doc.SetDocumentName("未标题 1")
        doc.InsertObject(c4d.BaseObject(c4d.Ocube))
        result = exporter.export_project(doc, self.out)
        self.assertTrue(result.ok, result.message)
        self.assertEqual(files_in(os.path.join(self.out, "未标题 1")), ["未标题 1.c4d"])

    def test_a_dot_in_an_unsaved_scene_name_stays(self):
        doc = c4d.documents.BaseDocument()
        self.docs.append(doc)
        doc.SetDocumentName("椅子1.5")
        doc.InsertObject(c4d.BaseObject(c4d.Ocube))
        result = exporter.export_project(doc, self.out)
        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.path, os.path.join(self.out, "椅子1.5"))
        self.assertEqual(files_in(result.path), ["椅子1.5.c4d"])
        self.assertEqual(document_state(doc), ("椅子1.5", "", True))

    def test_hides_the_progress_bar_when_done(self):
        # Cinema 4D has no way to read the status bar, so this notes what the export tells it.
        doc = c4d.documents.BaseDocument()
        self.docs.append(doc)
        doc.SetDocumentName("进度条")
        doc.InsertObject(c4d.BaseObject(c4d.Ocube))
        calls = []
        with recording(c4d.documents, "SaveProject", calls), recording(c4d, "StatusClear", calls):
            result = exporter.export_project(doc, self.out)
        self.assertTrue(result.ok, result.message)
        self.assertEqual(calls[-2:], ["SaveProject", "StatusClear"])

    def test_does_not_export_an_empty_scene(self):
        doc = c4d.documents.BaseDocument()
        self.docs.append(doc)
        doc.SetDocumentName("空")
        result = exporter.export_project(doc, self.out)
        self.assertFalse(result.ok)
        self.assertIn("场景是空的", result.message)
        self.assertFalse(os.path.exists(self.out))


class ExportFolderTest(unittest.TestCase):
    def test_is_the_saved_folder_or_the_default(self):
        temp = tempfile.mkdtemp(prefix="quickexport_")
        try:
            path = os.path.join(temp, "quick_export.json")
            self.assertEqual(exporter.export_folder(path), WINDOWS_DEFAULT)
            settings.save_folder(path, "D:\\导出测试")
            self.assertEqual(exporter.export_folder(path), "D:\\导出测试")
        finally:
            shutil.rmtree(temp, ignore_errors=True)


class SettingsDialogTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.mkdtemp(prefix="quickexport_")
        self.file = os.path.join(self.temp, "quick_export.json")
        self.dialog = None

    def tearDown(self):
        if self.dialog is not None and self.dialog.IsOpen():
            self.dialog.Close()
        shutil.rmtree(self.temp, ignore_errors=True)

    def open(self):
        self.dialog = dialog.SettingsDialog(self.file, WINDOWS_DEFAULT)
        self.assertTrue(self.dialog.Open(c4d.DLG_TYPE_ASYNC, 0, -1, -1, 480, 0))

    def click(self, button):
        self.dialog.Command(button, c4d.BaseContainer())

    def path_box(self):
        return self.dialog.GetFilename(dialog.ID_PATH)

    def test_starts_with_the_saved_folder_or_the_default(self):
        self.open()
        self.assertEqual(self.path_box(), WINDOWS_DEFAULT)
        self.dialog.Close()
        settings.save_folder(self.file, "D:\\之前")
        self.open()
        self.assertEqual(self.path_box(), "D:\\之前")

    def test_ok_saves_the_cleaned_folder_and_closes(self):
        self.open()
        self.dialog.SetFilename(dialog.ID_PATH, ' "D:\\导出\\" ')
        self.click(dialog.ID_OK)
        self.assertEqual(settings.load_folder(self.file, None), "D:\\导出")
        self.assertFalse(self.dialog.IsOpen())

    def test_ok_with_a_partial_path_explains_and_stays_open(self):
        self.open()
        self.dialog.SetFilename(dialog.ID_PATH, "TEMP3D")
        self.click(dialog.ID_OK)
        self.assertFalse(os.path.exists(self.file))
        self.assertEqual(self.dialog.GetString(dialog.ID_ERROR), FULL_PATH_HINT)
        self.assertTrue(self.dialog.IsOpen())

    def test_restore_default_fills_in_the_default_without_saving(self):
        settings.save_folder(self.file, "D:\\之前")
        self.open()
        self.click(dialog.ID_DEFAULT)
        self.assertEqual(self.path_box(), WINDOWS_DEFAULT)
        self.assertEqual(settings.load_folder(self.file, None), "D:\\之前")

    def test_cancel_keeps_the_saved_folder(self):
        settings.save_folder(self.file, "D:\\之前")
        self.open()
        self.dialog.SetFilename(dialog.ID_PATH, "E:\\别的")
        self.click(dialog.ID_CANCEL)
        self.assertEqual(settings.load_folder(self.file, None), "D:\\之前")
        self.assertFalse(self.dialog.IsOpen())


class FakeDesktop(object):
    """Stands in for what the panel asks Windows: where the mouse is, far away unless a check puts it somewhere; that
    no mouse button is held down; and dragging the panel's window, which it only notes."""

    def __init__(self):
        self.mouse = (-10000, -10000)
        self.drags = []

    def mouse_position(self):
        return self.mouse

    def button_down(self):
        return False

    def drag(self, area, msg, title):
        self.drags.append((area.GetId(), title))
        return True


class PanelTest(unittest.TestCase):
    """The 快速导出 panel, driven the way Cinema 4D drives it: clicks, the mouse moving over it and keys typed into its
    boxes reach its drawn parts as the input events Cinema 4D sends. The panel is handed temporary scenes as the
    active one, so the scenes open in Cinema 4D are never switched, renamed or closed, and a stand-in for Windows, so
    the real mouse and windows are not touched.

    Logged in Cinema 4D 2026 with the real keyboard: a letter arrives as its upper-case key code with the letter as
    text, a character the Chinese input method puts in as key 229 with the character; a click elsewhere takes the
    focus away with BFM_LOSTFOCUS."""
    SAVED_IN = "D:\\作业"
    ENTER, FOCUS_LOST = "Enter", "a click elsewhere"
    EXPORTS = [(1000004, "C4D", ""), (1000008, "FBX", ""), (1000009, "OBJ", ""), (1000010, "STL", ""),
               (1000005, "归档", "归档（工程（包含资源））：场景和贴图一起存成一个文件夹")]
    SETTINGS = 1000006
    IME = 229

    def setUp(self):
        self.active = None
        self.docs = []
        self.problems = []
        self.status = []
        self.ran = []
        self.folder = "C:\\TEMP3D"
        self.saved = []
        self.save_problem = None
        self.while_running = None
        self.desktop = FakeDesktop()
        self.panel = None

    def tearDown(self):
        if self.panel is not None and self.panel.IsOpen():
            self.panel.Close()
        for doc in self.docs:
            c4d.documents.KillDocument(doc)

    def scene(self, name, folder=""):
        """A temporary scene that becomes the active one, as if its tab had been clicked."""
        doc = c4d.documents.BaseDocument()
        doc.SetDocumentName(name)
        doc.SetDocumentPath(folder)
        self.docs.append(doc)
        self.active = doc
        return doc

    def open_panel(self):
        self.panel = dialog.Panel(self.EXPORTS, self.SETTINGS, self.note_run, self.problems.append,
                                  self.status.append, lambda: self.folder, self.save_folder,
                                  active_document=lambda: self.active, desktop=self.desktop)
        self.assertTrue(self.panel.Open(dialog.PANEL_KIND, 0, -1, -1, dialog.PANEL_WIDTH, 0))

    def save_folder(self, folder):
        """Stands in for saving the export folder: notes it and makes it the one in use, or fails the way a settings
        file that cannot be written does, when self.save_problem says so."""
        if self.save_problem is not None:
            raise self.save_problem
        self.saved.append(folder)
        self.folder = folder

    def note_run(self, command):
        """Stands in for running a command: notes it, with the name of the scene it would run on."""
        self.ran.append((command, self.active.GetDocumentName()))
        if self.while_running is not None:
            self.while_running(command)

    def area(self, gid):
        return self.panel.areas[gid]

    def export_button(self, index):
        """The button of the index-th entry of EXPORTS."""
        return self.area(dialog.ID_EXPORTS + index)

    def shown(self):
        return self.area(dialog.ID_NAME).text

    def folder_box(self):
        return self.area(dialog.ID_FOLDER).text

    def key(self, gid, channel, text="", qualifier=0):
        """A key pressed while the box gid has the focus; whether the box kept it, so Cinema 4D does nothing else
        with it."""
        msg = c4d.BaseContainer(c4d.BFM_INPUT)
        msg.SetInt32(c4d.BFM_INPUT_DEVICE, c4d.BFM_INPUT_KEYBOARD)
        msg.SetInt32(c4d.BFM_INPUT_CHANNEL, channel)
        msg.SetString(c4d.BFM_INPUT_ASC, text)
        msg.SetInt32(c4d.BFM_INPUT_QUALIFIER, qualifier)
        return self.area(gid).InputEvent(msg)

    def type_in(self, text, gid=dialog.ID_NAME):
        """Click into a box, select all of its text with Ctrl+A and type text over it, Chinese through the input
        method."""
        self.click(self.area(gid))
        self.key(gid, ord("A"), "a", c4d.QCTRL)
        for ch in text:
            self.key(gid, ord(ch.upper()) if ch.isascii() else self.IME, ch)

    def end_edit(self, how, gid=dialog.ID_NAME):
        if how == self.ENTER:
            self.key(gid, c4d.KEY_ENTER)
        else:
            self.area(gid).Message(c4d.BaseContainer(c4d.BFM_LOSTFOCUS), c4d.BaseContainer())

    def press_esc(self, gid=dialog.ID_NAME):
        self.key(gid, c4d.KEY_ESC)

    def click(self, area, x=None, double=False):
        """A left click on one of the panel's drawn parts, in its middle unless x says where, in the global
        coordinates Cinema 4D reports clicks in."""
        to_global = area.Local2Global()
        msg = c4d.BaseContainer(c4d.BFM_INPUT)
        msg.SetInt32(c4d.BFM_INPUT_DEVICE, c4d.BFM_INPUT_MOUSE)
        msg.SetInt32(c4d.BFM_INPUT_CHANNEL, c4d.BFM_INPUT_MOUSELEFT)
        msg.SetFloat(c4d.BFM_INPUT_X, (area.GetWidth() // 2 if x is None else x) + to_global["x"])
        msg.SetFloat(c4d.BFM_INPUT_Y, area.GetHeight() // 2 + to_global["y"])
        msg.SetBool(c4d.BFM_INPUT_DOUBLECLICK, double)
        area.InputEvent(msg)

    def on_screen(self, area):
        """The middle of one of the panel's drawn parts, in screen coordinates."""
        to_screen = area.Local2Screen()
        return area.GetWidth() // 2 + to_screen["x"], area.GetHeight() // 2 + to_screen["y"]

    def hover(self, area, x=None):
        """The mouse over one of the panel's drawn parts, in its middle unless x says where, as Cinema 4D reports
        it: in screen coordinates. Returns what the part answers, such as its tooltip."""
        to_screen = area.Local2Screen()
        msg = c4d.BaseContainer(c4d.BFM_GETCURSORINFO)
        msg.SetFloat(c4d.BFM_DRAG_SCREENX, (area.GetWidth() // 2 if x is None else x) + to_screen["x"])
        msg.SetFloat(c4d.BFM_DRAG_SCREENY, area.GetHeight() // 2 + to_screen["y"])
        result = c4d.BaseContainer()
        area.Message(msg, result)
        return result

    def lit(self):
        return [self.export_button(index).lit for index in range(len(self.EXPORTS))]

    def test_the_button_under_the_mouse_lights_up(self):
        """Seen with the real mouse in Cinema 4D 2026: the position in the message is where the mouse is, while
        asking for the mouse position right then can still give an older one."""
        self.scene("未标题 1")
        self.open_panel()
        self.hover(self.export_button(4))
        self.assertEqual(self.lit(), [False, False, False, False, True])

    def test_only_one_button_is_lit_at_a_time(self):
        """Seen in an earlier version: FBX and OBJ both stayed lit after the mouse went from one to the other."""
        self.scene("未标题 1")
        self.open_panel()
        self.hover(self.export_button(1))
        self.hover(self.export_button(2))
        self.assertEqual(self.lit(), [False, False, True, False, False])

    def test_a_lit_button_stays_lit_while_the_mouse_is_on_it_and_goes_dark_once_it_has_left(self):
        self.scene("未标题 1")
        self.open_panel()
        button = self.export_button(1)
        self.hover(button)
        self.desktop.mouse = self.on_screen(button)
        button.Timer(c4d.BaseContainer())
        button.Timer(c4d.BaseContainer())
        self.assertTrue(button.lit)
        self.desktop.mouse = (-10000, -10000)
        button.Timer(c4d.BaseContainer())
        button.Timer(c4d.BaseContainer())
        self.assertFalse(button.lit)

    def test_pressing_a_blank_part_drags_the_window(self):
        self.scene("未标题 1")
        self.open_panel()
        for gid in (dialog.ID_TITLE, dialog.ID_NAME_LABEL, dialog.ID_SPACER):
            self.click(self.area(gid))
        self.click(self.export_button(0), x=1)
        self.click(self.area(dialog.ID_NAME), x=1)
        self.click(self.area(dialog.ID_SETTINGS), x=1)
        self.assertEqual(self.desktop.drags, [(gid, "快速导出") for gid in (
            dialog.ID_TITLE, dialog.ID_NAME_LABEL, dialog.ID_SPACER, dialog.ID_EXPORTS, dialog.ID_NAME,
            dialog.ID_SETTINGS)])
        self.assertEqual(self.ran, [])

    def test_pressing_a_button_or_a_box_does_not_drag_the_window(self):
        self.scene("未标题 1")
        self.open_panel()
        self.click(self.export_button(0))
        self.click(self.area(dialog.ID_NAME))
        self.assertEqual((self.desktop.drags, self.ran), ([], [(1000004, "未标题 1")]))

    def test_minus_and_plus_rename_right_away(self):
        doc = self.scene("椅子")
        self.open_panel()
        plus, minus = self.area(dialog.ID_PLUS), self.area(dialog.ID_MINUS)
        self.click(plus)
        self.click(plus)
        self.assertEqual((doc.GetDocumentName(), self.shown()), ("椅子2", "椅子2"))
        self.click(minus)
        self.click(minus)
        self.assertEqual((doc.GetDocumentName(), self.shown()), ("椅子", "椅子"))
        self.assertEqual(self.status[-1], "快速导出：场景已改名为 椅子")

    def test_minus_plus_settings_and_archive_say_what_they_do_under_the_mouse(self):
        self.scene("未标题 1")
        self.open_panel()
        tips = [self.hover(self.area(gid)).GetString(c4d.RESULT_BUBBLEHELP)
                for gid in (dialog.ID_MINUS, dialog.ID_PLUS, dialog.ID_SETTINGS, dialog.ID_EXPORTS + 4)]
        self.assertEqual(tips, ["名字末尾的数字减 1", "名字末尾的数字加 1", "快速导出设置：选导出文件夹、恢复默认",
                                "归档（工程（包含资源））：场景和贴图一起存成一个文件夹"])

    def test_plus_right_after_typing_numbers_the_typed_name(self):
        doc = self.scene("期末作业.c4d", self.SAVED_IN)
        self.open_panel()
        self.type_in("桌子")
        self.end_edit(self.FOCUS_LOST)
        self.click(self.area(dialog.ID_PLUS))
        self.assertEqual(document_state(doc)[:2], ("桌子1.c4d", self.SAVED_IN))

    def test_plus_clicked_before_the_typing_ends_numbers_the_typed_name(self):
        """+ may hear the click before the name box hears that it lost the focus."""
        doc = self.scene("期末作业.c4d", self.SAVED_IN)
        self.open_panel()
        self.type_in("桌子")
        self.click(self.area(dialog.ID_PLUS))
        self.end_edit(self.FOCUS_LOST)
        self.assertEqual((document_state(doc)[:2], self.shown()), (("桌子1.c4d", self.SAVED_IN), "桌子1"))

    def test_clicking_a_button_runs_its_command(self):
        self.scene("未标题 1")
        self.open_panel()
        self.click(self.export_button(2))
        self.click(self.export_button(4))
        self.assertEqual(self.ran, [(1000009, "未标题 1"), (1000005, "未标题 1")])

    def test_shows_where_the_exports_go(self):
        self.scene("未标题 1")
        self.open_panel()
        self.assertEqual(self.folder_box(), "C:\\TEMP3D")

    def test_a_long_folder_shows_its_end_in_the_box(self):
        self.folder = "D:\\Projects\\Client\\2026\\exports"
        self.scene("未标题 1")
        self.open_panel()
        shown = self.area(dialog.ID_FOLDER).shown_text()
        self.assertTrue(shown.startswith("…") and self.folder.endswith(shown[1:]), shown)

    def test_typing_a_folder_and_pressing_enter_makes_it_the_export_folder(self):
        """Quoted, as Explorer's 复制文件地址 copies it, and with a backslash at the end."""
        self.scene("未标题 1")
        self.open_panel()
        self.type_in(' "D:\\导出\\" ', dialog.ID_FOLDER)
        self.end_edit(self.ENTER, dialog.ID_FOLDER)
        self.assertEqual((self.saved, self.folder_box()), (["D:\\导出"], "D:\\导出"))
        self.assertEqual(self.status, ["快速导出：导出文件夹已设为 D:\\导出"])

    def test_a_partial_folder_is_explained_and_the_old_one_comes_back(self):
        self.scene("未标题 1")
        self.open_panel()
        self.type_in("TEMP3D", dialog.ID_FOLDER)
        self.end_edit(self.FOCUS_LOST, dialog.ID_FOLDER)
        self.assertEqual((self.saved, self.folder_box()), ([], "C:\\TEMP3D"))
        self.assertEqual(self.problems, ["没有改导出路径。请填写完整的路径，比如 C:\\TEMP3D。"])

    def test_esc_keeps_the_export_folder(self):
        self.scene("未标题 1")
        self.open_panel()
        self.type_in("D:\\导出", dialog.ID_FOLDER)
        self.press_esc(dialog.ID_FOLDER)
        self.assertEqual((self.saved, self.folder_box(), self.status, self.problems), ([], "C:\\TEMP3D", [], []))

    def test_a_folder_that_cannot_be_saved_is_explained(self):
        self.scene("未标题 1")
        self.open_panel()
        self.save_problem = OSError(13, "拒绝访问")
        self.type_in("D:\\导出", dialog.ID_FOLDER)
        self.end_edit(self.ENTER, dialog.ID_FOLDER)
        self.assertEqual((self.folder_box(), self.problems), ("C:\\TEMP3D", ["没有改导出路径。保存失败：拒绝访问"]))

    def test_a_folder_still_being_typed_is_used_by_the_button_clicked_next(self):
        self.scene("未标题 1")
        self.open_panel()
        exported_to = []
        self.while_running = lambda command: exported_to.append(self.folder)
        self.type_in("D:\\导出", dialog.ID_FOLDER)
        self.click(self.export_button(1))
        self.assertEqual((self.saved, exported_to), (["D:\\导出"], ["D:\\导出"]))

    def test_a_bad_folder_still_being_typed_stops_the_button_clicked_next(self):
        self.scene("未标题 1")
        self.open_panel()
        self.type_in("导出", dialog.ID_FOLDER)
        self.click(self.export_button(1))
        self.assertEqual((self.ran, self.saved), ([], []))
        self.assertEqual(self.problems, ["没有改导出路径。请填写完整的路径，比如 C:\\TEMP3D。"])

    def test_a_folder_being_typed_stays_put(self):
        self.scene("未标题 1")
        self.open_panel()
        self.type_in("D:\\导", dialog.ID_FOLDER)
        self.folder = "E:\\别处"
        self.panel.Timer(c4d.BaseContainer())
        self.assertEqual(self.folder_box(), "D:\\导")

    def test_settings_at_the_bottom_opens_the_settings_and_a_new_folder_shows_right_after(self):
        self.scene("未标题 1")
        self.open_panel()
        self.while_running = lambda command: setattr(self, "folder", "D:\\导出")
        self.click(self.area(dialog.ID_SETTINGS))
        self.assertEqual(self.ran, [(1000006, "未标题 1")])
        self.assertEqual(self.folder_box(), "D:\\导出")

    def test_a_folder_set_somewhere_else_shows_soon(self):
        self.scene("未标题 1")
        self.open_panel()
        self.folder = "E:\\别处"
        self.panel.Timer(c4d.BaseContainer())
        self.assertEqual(self.folder_box(), "E:\\别处")

    def test_a_name_still_being_typed_is_used_by_the_button_clicked_next(self):
        self.scene("未标题 1")
        self.open_panel()
        self.type_in("椅子")
        self.click(self.export_button(1))
        self.assertEqual(self.ran, [(1000008, "椅子")])

    def test_a_bad_name_still_being_typed_stops_the_button_clicked_next(self):
        self.scene("未标题 1")
        self.open_panel()
        self.type_in("a:b")
        self.click(self.export_button(1))
        self.assertEqual(self.ran, [])
        self.assertEqual(self.problems, ['没有改名。名字里不能有这些字符：\\ / : * ? " < > |'])

    def test_shows_the_active_scene_name_without_its_extension(self):
        self.scene("期末作业.c4d", self.SAVED_IN)
        self.open_panel()
        self.assertEqual(self.shown(), "期末作业")

    def test_follows_the_active_scene(self):
        self.scene("未标题 1")
        self.open_panel()
        self.scene("模型.fbx", "D:\\下载")
        self.panel.CoreMessage(c4d.EVMSG_CHANGE, c4d.BaseContainer())
        self.assertEqual(self.shown(), "模型")

    def test_catches_up_with_a_new_name_nobody_announced(self):
        doc = self.scene("未标题 1")
        self.open_panel()
        doc.SetDocumentName("椅子.c4d")
        doc.SetDocumentPath(self.SAVED_IN)
        self.panel.Timer(c4d.BaseContainer())
        self.assertEqual(self.shown(), "椅子")

    def test_enter_renames_an_unsaved_scene(self):
        doc = self.scene("未标题 1")
        self.open_panel()
        self.type_in(" 椅子1.5 ")
        self.end_edit(self.ENTER)
        self.assertEqual(document_state(doc)[:2], ("椅子1.5", ""))
        self.assertEqual(self.shown(), "椅子1.5")
        self.assertEqual(self.status, ["快速导出：场景已改名为 椅子1.5"])

    def test_clicking_away_renames_a_saved_scene_and_reminds_about_ctrl_s(self):
        doc = self.scene("期末作业.c4d", self.SAVED_IN)
        self.open_panel()
        self.type_in("椅子")
        self.end_edit(self.FOCUS_LOST)
        self.assertEqual(document_state(doc)[:2], ("椅子.c4d", self.SAVED_IN))
        self.assertEqual(self.shown(), "椅子")
        self.assertEqual(self.status, ["快速导出：场景已改名为 椅子.c4d，按 Ctrl+S 会存成新名字的文件，原文件不变"])

    def test_a_bad_name_is_explained_and_the_old_name_comes_back(self):
        doc = self.scene("未标题 1")
        self.open_panel()
        self.type_in("a:b")
        self.end_edit(self.ENTER)
        self.assertEqual(doc.GetDocumentName(), "未标题 1")
        self.assertEqual(self.shown(), "未标题 1")
        self.assertEqual(self.problems, ['没有改名。名字里不能有这些字符：\\ / : * ? " < > |'])
        self.assertEqual(self.status, [])

    def test_ending_an_edit_without_a_new_name_changes_nothing(self):
        doc = self.scene("模型.fbx", "D:\\下载")
        self.open_panel()
        self.click(self.area(dialog.ID_NAME))
        self.end_edit(self.ENTER)
        self.type_in("模型 ")
        self.end_edit(self.FOCUS_LOST)
        self.assertEqual(document_state(doc)[:2], ("模型.fbx", "D:\\下载"))
        self.assertEqual(self.status, [])

    def test_what_is_being_typed_stays_put(self):
        self.scene("未标题 1")
        self.open_panel()
        self.type_in("椅")
        self.panel.Timer(c4d.BaseContainer())
        self.panel.CoreMessage(c4d.EVMSG_CHANGE, c4d.BaseContainer())
        self.assertEqual(self.shown(), "椅")

    def test_esc_keeps_the_name(self):
        doc = self.scene("期末作业.c4d", self.SAVED_IN)
        self.open_panel()
        self.type_in("椅子")
        self.press_esc()
        self.assertEqual(document_state(doc)[:2], ("期末作业.c4d", self.SAVED_IN))
        self.assertEqual(self.shown(), "期末作业")
        self.assertEqual(self.status, [])

    def test_the_new_name_goes_to_the_scene_it_was_typed_for(self):
        first = self.scene("未标题 1")
        self.open_panel()
        self.type_in("椅子")
        second = self.scene("未标题 2")
        self.end_edit(self.FOCUS_LOST)
        self.assertEqual(first.GetDocumentName(), "椅子")
        self.assertEqual(second.GetDocumentName(), "未标题 2")
        self.assertEqual(self.shown(), "未标题 2")

    def test_part_of_the_text_can_be_selected_with_shift_and_typed_over(self):
        doc = self.scene("期末作业")
        self.open_panel()
        self.click(self.area(dialog.ID_NAME))
        self.key(dialog.ID_NAME, c4d.KEY_END)
        self.key(dialog.ID_NAME, c4d.KEY_LEFT, qualifier=c4d.QSHIFT)
        self.key(dialog.ID_NAME, c4d.KEY_LEFT, qualifier=c4d.QSHIFT)
        for ch in "考试":
            self.key(dialog.ID_NAME, self.IME, ch)
        self.end_edit(self.ENTER)
        self.assertEqual(doc.GetDocumentName(), "期末考试")

    def test_a_double_click_selects_all_of_the_text(self):
        doc = self.scene("期末作业")
        self.open_panel()
        self.click(self.area(dialog.ID_NAME), double=True)
        self.key(dialog.ID_NAME, self.IME, "椅")
        self.end_edit(self.ENTER)
        self.assertEqual(doc.GetDocumentName(), "椅")

    def test_keys_typed_into_a_box_stay_there_instead_of_being_shortcuts(self):
        """Checked with the real keyboard in Cinema 4D 2026: R typed into the box did not switch to the rotate
        tool."""
        self.scene("未标题 1")
        self.open_panel()
        self.click(self.area(dialog.ID_NAME))
        kept = [self.key(dialog.ID_NAME, ord("R"), "r"), self.key(dialog.ID_NAME, c4d.KEY_DELETE),
                self.key(dialog.ID_NAME, ord("Z"), "z", c4d.QCTRL)]
        self.assertEqual(kept, [True, True, True])


@contextmanager
def chosen_export_folder(folder):
    """Point the saved export folder at folder for a moment, then put the user's own setting back exactly."""
    path = exporter.settings_file()
    saved = None
    if os.path.isfile(path):
        with open(path, "rb") as f:
            saved = f.read()
    settings.save_folder(path, folder)
    try:
        yield
    finally:
        if saved is None:
            os.remove(path)
        else:
            with open(path, "wb") as f:
                f.write(saved)


class RegisteredCommandsTest(unittest.TestCase):
    EXPORTS = ((1000008, "FBX"), (1000009, "OBJ"), (1000010, "STL"), (1000004, "C4D"))
    PROJECT_ID = 1000005
    PANEL_ID = 1000003
    SETTINGS_ID = 1000006
    TEST_SCENE = "__快速导出测试__"

    def all_ids(self):
        return [plugin_id for plugin_id, _ in self.EXPORTS] + [self.PROJECT_ID, self.PANEL_ID, self.SETTINGS_ID]

    def test_seven_commands_are_registered_by_name(self):
        names = dict((plugin_id, "快速导出 " + label) for plugin_id, label in self.EXPORTS)
        names[self.PROJECT_ID] = "快速导出 工程（包含资源）"
        names[self.PANEL_ID] = "快速导出"
        names[self.SETTINGS_ID] = "快速导出设置"
        for plugin_id, name in names.items():
            plugin = c4d.plugins.FindPlugin(plugin_id, c4d.PLUGINTYPE_COMMAND)
            self.assertIsNotNone(plugin, "%d is not registered" % plugin_id)
            self.assertEqual(plugin.GetName(), name)

    def test_the_extensions_menu_shows_only_the_panel(self):
        for plugin_id in self.all_ids():
            hidden = bool(c4d.plugins.FindPlugin(plugin_id, c4d.PLUGINTYPE_COMMAND).GetInfo()
                          & c4d.PLUGINFLAG_HIDEPLUGINMENU)
            self.assertEqual(hidden, plugin_id != self.PANEL_ID, plugin_id)

    def test_icons_are_double_resolution_like_cinema_4ds_own(self):
        for plugin_id in self.all_ids():
            icon = c4d.gui.GetIcon(plugin_id)
            self.assertIsNotNone(icon, plugin_id)
            self.assertEqual((icon["w"], icon["h"]), (64, 64), plugin_id)
            self.assertEqual(icon["bmp"].GetData(c4d.BASEBITMAP_DATA_GUIPIXELRATIO, None), 2.0, plugin_id)

    def test_clicking_the_export_commands_saves_to_the_chosen_folder(self):
        folder = tempfile.mkdtemp(prefix="quickexport_")
        original = c4d.documents.GetActiveDocument()
        doc = c4d.documents.BaseDocument()
        doc.SetDocumentName(self.TEST_SCENE)
        doc.InsertObject(c4d.BaseObject(c4d.Ocube))
        doc.ExecutePasses(None, True, True, True, c4d.BUILDFLAGS_NONE)
        c4d.documents.InsertBaseDocument(doc)
        c4d.documents.SetActiveDocument(doc)
        try:
            with chosen_export_folder(folder):
                for plugin_id, label in self.EXPORTS:
                    path = os.path.join(folder, self.TEST_SCENE + "." + label.lower())
                    console = io.StringIO()
                    with redirect_stdout(console):
                        c4d.CallCommand(plugin_id)
                    if label == "C4D":
                        self.assertEqual(object_types(path), [c4d.Ocube])
                    else:
                        self.assertGreater(polygon_count(path), 0, label)
                    self.assertIn("[快速导出] 已导出：" + path, console.getvalue())
                project = os.path.join(folder, self.TEST_SCENE)
                console = io.StringIO()
                with redirect_stdout(console):
                    c4d.CallCommand(self.PROJECT_ID)
                self.assertEqual(files_in(project), [self.TEST_SCENE + ".c4d"])
                self.assertIn("[快速导出] 已导出工程：" + project, console.getvalue())
        finally:
            c4d.documents.KillDocument(doc)
            # Cinema 4D closes an empty untitled document when another one opens; then there is nothing to go back to.
            if original.IsAlive():
                c4d.documents.SetActiveDocument(original)
            shutil.rmtree(folder, ignore_errors=True)


def run(names=None):
    """Run every check, or only the test classes whose names are listed."""
    loader = unittest.defaultTestLoader
    cases = [case for case in (ExportDocumentTest, ProjectExportTest, ExportFolderTest, SettingsDialogTest,
                               PanelTest, RegisteredCommandsTest)
             if names is None or case.__name__ in names]
    suite = unittest.TestSuite([loader.loadTestsFromTestCase(case) for case in cases])
    return unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite).wasSuccessful()


if __name__ == "__main__":
    # c4dpy has no windows: there, pass the classes to run, e.g. ExportDocumentTest RegisteredCommandsTest
    run([arg for arg in sys.argv[1:] if arg.endswith("Test")] or None)
