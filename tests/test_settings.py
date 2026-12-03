import os
import tempfile
import unittest

from quickexport.settings import default_folder, load_folder, normalize_folder, save_folder

FULL_PATH_HINT = "请填写完整的路径，比如 C:\\TEMP3D。"


class DefaultFolderTest(unittest.TestCase):
    def test_windows_uses_c_temp3d(self):
        self.assertEqual(default_folder("win32", "C:\\Users\\a"), "C:\\TEMP3D")

    def test_mac_uses_temp3d_in_the_home_folder(self):
        self.assertEqual(default_folder("darwin", "/Users/a"), "/Users/a/TEMP3D")


class NormalizeFolderTest(unittest.TestCase):
    def test_cleans_a_full_windows_path(self):
        self.assertEqual(normalize_folder('  "D:\\导出\\模型\\" ', "win32"), ("D:\\导出\\模型", None))
        self.assertEqual(normalize_folder("c:/temp3d/out/", "win32"), ("c:\\temp3d\\out", None))
        self.assertEqual(normalize_folder("C:\\", "win32"), ("C:\\", None))

    def test_accepts_a_network_folder(self):
        self.assertEqual(normalize_folder("\\\\NAS\\共享\\3D\\", "win32"), ("\\\\NAS\\共享\\3D", None))

    def test_undoes_what_c4d_does_to_a_pasted_quoted_path(self):
        # Cinema 4D's path box turns a pasted "D:\导出\" into ./"D:/导出/"
        self.assertEqual(normalize_folder('./ "D:/导出/" ', "win32"), ("D:\\导出", None))
        self.assertEqual(normalize_folder('./"/Users/a/导出"', "darwin"), ("/Users/a/导出", None))
        self.assertEqual(normalize_folder("./TEMP3D", "win32"), (None, FULL_PATH_HINT))

    def test_rejects_an_empty_path(self):
        self.assertEqual(normalize_folder("", "win32"), (None, "请填写导出路径。"))
        self.assertEqual(normalize_folder('  ""  ', "win32"), (None, "请填写导出路径。"))

    def test_rejects_a_windows_path_without_drive(self):
        for text in ("TEMP3D", "C:TEMP3D", "\\TEMP3D"):
            self.assertEqual(normalize_folder(text, "win32"), (None, FULL_PATH_HINT), text)

    def test_mac_paths_start_at_the_root(self):
        self.assertEqual(normalize_folder("/Users/a/导出/", "darwin"), ("/Users/a/导出", None))
        self.assertEqual(normalize_folder("导出", "darwin"), (None, "请填写完整的路径，比如 /Users/你的名字/TEMP3D。"))


class SavedFolderTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.file = os.path.join(self.temp.name, "prefs", "quick_export.json")

    def tearDown(self):
        self.temp.cleanup()

    def test_reads_back_the_saved_folder(self):
        save_folder(self.file, "D:\\导出")
        self.assertEqual(load_folder(self.file, "C:\\TEMP3D"), "D:\\导出")
        save_folder(self.file, "E:\\新的")
        self.assertEqual(load_folder(self.file, "C:\\TEMP3D"), "E:\\新的")

    def test_uses_the_default_when_nothing_was_saved(self):
        self.assertEqual(load_folder(self.file, "C:\\TEMP3D"), "C:\\TEMP3D")

    def test_uses_the_default_when_the_file_is_damaged(self):
        os.makedirs(os.path.dirname(self.file))
        for content in ("not json", "[]", '{"export_folder": 5}', '{"export_folder": ""}'):
            with open(self.file, "w", encoding="utf-8") as f:
                f.write(content)
            self.assertEqual(load_folder(self.file, "C:\\TEMP3D"), "C:\\TEMP3D", content)


if __name__ == "__main__":
    unittest.main()
