import unittest

from quickexport.naming import (editable_name, export_path, failure_message, folder_message, missing_assets_message,
                                project_folder, scene_name, squeeze, step_number)

FOLDER = "C:\\TEMP3D"
MB = 1024 * 1024
FORBIDDEN_HINT = '名字里不能有这些字符：\\ / : * ? " < > |'


def up_to(places):
    """Whether a text fits, counting each character as one place, for testing squeeze without measuring."""
    return lambda text: len(text) <= places


class SqueezeTest(unittest.TestCase):
    """What a box of the 快速导出 panel shows of a name or folder too long for it."""

    def test_text_that_fits_shows_whole(self):
        self.assertEqual(squeeze("未命名", up_to(5)), "未命名")

    def test_a_name_keeps_its_start(self):
        self.assertEqual(squeeze("期末作业第三版", up_to(5)), "期末作业…")
        self.assertEqual(squeeze("未标题 12345", up_to(5)), "未标题…")

    def test_a_folder_keeps_whole_folder_names_at_its_end(self):
        self.assertEqual(squeeze("D:\\Projects\\Client\\2026\\exports", up_to(16), folder=True), "…\\2026\\exports")
        self.assertEqual(squeeze("D:\\Projects\\Client\\2026\\exports", up_to(9), folder=True), "…\\exports")
        self.assertEqual(squeeze("/Users/a/TEMP3D", up_to(8), folder=True), "…/TEMP3D")

    def test_a_folder_name_too_long_to_fit_keeps_its_end(self):
        self.assertEqual(squeeze("C:\\TEMP3D", up_to(6), folder=True), "…EMP3D")


class StepNumberTest(unittest.TestCase):
    """The - and + by the scene name, worked out by Blender's rules for its file name box."""

    def test_plus_counts_up_the_number_at_the_end(self):
        self.assertEqual(step_number("椅子", 1), "椅子1")
        self.assertEqual(step_number("椅子1", 1), "椅子2")
        self.assertEqual(step_number("椅子9", 1), "椅子10")
        self.assertEqual(step_number("未标题 1", 1), "未标题 2")
        self.assertEqual(step_number("第1版", 1), "第1版1")

    def test_minus_counts_down_and_drops_the_number_after_1(self):
        self.assertEqual(step_number("椅子2", -1), "椅子1")
        self.assertEqual(step_number("椅子10", -1), "椅子9")
        self.assertEqual(step_number("椅子1", -1), "椅子")
        self.assertEqual(step_number("椅子", -1), "椅子")

    def test_minus_never_leaves_an_empty_name(self):
        self.assertEqual(step_number("1", -1), "0")
        self.assertEqual(step_number("0", -1), "0")

    def test_leading_zeros_stay(self):
        self.assertEqual(step_number("椅子01", 1), "椅子02")
        self.assertEqual(step_number("椅子09", 1), "椅子10")
        self.assertEqual(step_number("椅子099", 1), "椅子100")
        self.assertEqual(step_number("椅子010", -1), "椅子009")
        self.assertEqual(step_number("椅子01", -1), "椅子00")
        self.assertEqual(step_number("椅子0", 1), "椅子1")


class SceneNameTest(unittest.TestCase):
    def test_an_unsaved_scene_takes_the_name_as_typed(self):
        self.assertEqual(scene_name("  椅子 ", False), ("椅子", None))
        self.assertEqual(scene_name("椅子1.5", False), ("椅子1.5", None))

    def test_a_saved_scene_keeps_its_c4d_extension(self):
        self.assertEqual(scene_name("椅子", True), ("椅子.c4d", None))

    def test_a_typed_c4d_extension_is_not_doubled(self):
        self.assertEqual(scene_name("椅子.c4d", True), ("椅子.c4d", None))
        self.assertEqual(scene_name("椅子.C4D", False), ("椅子", None))

    def test_drops_trailing_spaces_and_dots(self):
        self.assertEqual(scene_name("椅子. .", False), ("椅子", None))

    def test_rejects_an_empty_name(self):
        for text in ("", "   ", ".c4d", " . "):
            self.assertEqual(scene_name(text, False), (None, "请填写名字。"), text)

    def test_rejects_characters_windows_forbids(self):
        for text in ("a:b", "a/b", "a\\b", 'a"b', "a|b", "a?b", "a*b", "a<b>", "a\tb"):
            self.assertEqual(scene_name(text, True), (None, FORBIDDEN_HINT), text)


class EditableNameTest(unittest.TestCase):
    def test_shows_a_saved_scene_without_its_extension(self):
        self.assertEqual(editable_name("期末作业.c4d", True), "期末作业")
        self.assertEqual(editable_name("模型.fbx", True), "模型")

    def test_shows_an_unsaved_scene_name_as_it_is(self):
        self.assertEqual(editable_name("未标题 1", False), "未标题 1")
        self.assertEqual(editable_name("椅子1.5", False), "椅子1.5")
        self.assertEqual(editable_name("场景.c4d", False), "场景")


class ProjectFolderTest(unittest.TestCase):
    def test_is_named_like_the_exported_files(self):
        self.assertEqual(project_folder(FOLDER, "我的场景.c4d"), "C:\\TEMP3D\\我的场景")
        self.assertEqual(project_folder(FOLDER, "未标题 1"), "C:\\TEMP3D\\未标题 1")
        self.assertEqual(project_folder(FOLDER, "con.c4d"), "C:\\TEMP3D\\_con")


class MissingAssetsMessageTest(unittest.TestCase):
    def test_lists_each_missing_texture_with_its_material(self):
        text = missing_assets_message("C:\\TEMP3D\\项目", [("a.png", "木纹"), ("b.jpg", "")])
        self.assertTrue(text.startswith("工程已导出：C:\\TEMP3D\\项目"), text)
        self.assertIn("这些贴图没找到，没有复制：", text)
        self.assertIn("· a.png（木纹）", text)
        self.assertIn("· b.jpg\n", text + "\n")

    def test_lists_ten_and_counts_the_rest(self):
        text = missing_assets_message("C:\\TEMP3D\\项目", [("t%d.png" % i, "") for i in range(1, 13)])
        self.assertIn("· t10.png", text)
        self.assertNotIn("t11.png", text)
        self.assertIn("还有 2 个", text)


class ExportPathTest(unittest.TestCase):
    def test_drops_the_scene_file_extension(self):
        self.assertEqual(export_path(FOLDER, "我的场景.c4d", "fbx"), "C:\\TEMP3D\\我的场景.fbx")
        self.assertEqual(export_path(FOLDER, "model.fbx", "obj"), "C:\\TEMP3D\\model.obj")
        self.assertEqual(export_path(FOLDER, "scene.v2.c4d", "stl"), "C:\\TEMP3D\\scene.v2.stl")

    def test_keeps_an_unsaved_scene_name(self):
        self.assertEqual(export_path(FOLDER, "未标题 1", "fbx"), "C:\\TEMP3D\\未标题 1.fbx")

    def test_an_unsaved_scene_name_has_no_extension_to_drop(self):
        self.assertEqual(export_path(FOLDER, "椅子1.5", "fbx", has_file=False), "C:\\TEMP3D\\椅子1.5.fbx")
        self.assertEqual(project_folder(FOLDER, "椅子1.5", has_file=False), "C:\\TEMP3D\\椅子1.5")
        self.assertEqual(export_path(FOLDER, "椅子1.5.c4d", "fbx"), "C:\\TEMP3D\\椅子1.5.fbx")

    def test_a_c4d_extension_always_goes(self):
        self.assertEqual(export_path(FOLDER, "场景.c4d", "fbx", has_file=False), "C:\\TEMP3D\\场景.fbx")
        self.assertEqual(project_folder(FOLDER, "场景.C4D", has_file=False), "C:\\TEMP3D\\场景")

    def test_extension_is_lowercase(self):
        self.assertEqual(export_path(FOLDER, "Scene.C4D", "FBX"), "C:\\TEMP3D\\Scene.fbx")

    def test_replaces_characters_windows_forbids(self):
        self.assertEqual(export_path(FOLDER, 'a:b*c?"d<e>f|g/h\\i.c4d', "fbx"), "C:\\TEMP3D\\a_b_c__d_e_f_g_h_i.fbx")
        self.assertEqual(export_path(FOLDER, "tab\there\x01", "obj"), "C:\\TEMP3D\\tab_here_.obj")

    def test_drops_trailing_spaces_and_dots(self):
        self.assertEqual(export_path(FOLDER, "name. .c4d", "fbx"), "C:\\TEMP3D\\name.fbx")
        self.assertEqual(export_path(FOLDER, "draft...", "stl"), "C:\\TEMP3D\\draft.stl")

    def test_prefixes_windows_reserved_names(self):
        self.assertEqual(export_path(FOLDER, "con.c4d", "fbx"), "C:\\TEMP3D\\_con.fbx")
        self.assertEqual(export_path(FOLDER, "NUL.backup.c4d", "fbx"), "C:\\TEMP3D\\_NUL.backup.fbx")
        self.assertEqual(export_path(FOLDER, "lpt9 .c4d", "obj"), "C:\\TEMP3D\\_lpt9.obj")
        self.assertEqual(export_path(FOLDER, "console.c4d", "obj"), "C:\\TEMP3D\\console.obj")
        self.assertEqual(export_path(FOLDER, "com10.c4d", "stl"), "C:\\TEMP3D\\com10.stl")

    def test_empty_name_becomes_untitled(self):
        self.assertEqual(export_path(FOLDER, ".c4d", "fbx"), "C:\\TEMP3D\\未标题.fbx")
        self.assertEqual(export_path(FOLDER, " . ", "obj"), "C:\\TEMP3D\\未标题.obj")
        self.assertEqual(export_path(FOLDER, "", "stl"), "C:\\TEMP3D\\未标题.stl")

    def test_shortens_names_longer_than_150_characters(self):
        self.assertEqual(export_path(FOLDER, "长" * 200 + ".c4d", "fbx"), "C:\\TEMP3D\\" + "长" * 150 + ".fbx")
        self.assertEqual(export_path(FOLDER, "a" * 149 + " bbb.c4d", "obj"), "C:\\TEMP3D\\" + "a" * 149 + ".obj")


class NameInUseTest(unittest.TestCase):
    """names are those already in the export folder."""

    def test_a_name_in_use_gets_001(self):
        self.assertEqual(export_path(FOLDER, "未标题 1", "fbx", names=["未标题 1.fbx"]), "C:\\TEMP3D\\未标题 1_001.fbx")

    def test_the_newest_gets_the_highest_number(self):
        self.assertEqual(export_path(FOLDER, "椅子", "stl", names=["椅子.stl", "椅子_001.stl"]), "C:\\TEMP3D\\椅子_002.stl")
        self.assertEqual(export_path(FOLDER, "椅子", "stl", names=["椅子.stl", "椅子_001.stl", "椅子_005.stl"]),
                         "C:\\TEMP3D\\椅子_006.stl")
        self.assertEqual(export_path(FOLDER, "椅子", "stl", names=["椅子_002.stl"]), "C:\\TEMP3D\\椅子_003.stl")
        self.assertEqual(export_path(FOLDER, "椅子", "stl", names=["椅子.stl", "椅子_999.stl"]), "C:\\TEMP3D\\椅子_1000.stl")

    def test_windows_ignores_case(self):
        self.assertEqual(export_path(FOLDER, "chair", "fbx", names=["Chair.FBX"]), "C:\\TEMP3D\\chair_001.fbx")
        self.assertEqual(export_path(FOLDER, "chair", "fbx", names=["CHAIR_004.Fbx"]), "C:\\TEMP3D\\chair_005.fbx")

    def test_only_files_the_format_writes_count(self):
        self.assertEqual(export_path(FOLDER, "椅子", "obj", names=["椅子.mtl"]), "C:\\TEMP3D\\椅子_001.obj")
        self.assertEqual(export_path(FOLDER, "椅子", "obj", names=["椅子.obj", "椅子_003.mtl"]), "C:\\TEMP3D\\椅子_004.obj")
        self.assertEqual(export_path(FOLDER, "椅子", "obj", names=["椅子.fbx", "椅子_001.stl", "椅子"]), "C:\\TEMP3D\\椅子.obj")

    def test_a_project_folder_in_use_gets_a_number_too(self):
        self.assertEqual(project_folder(FOLDER, "未标题 1", False, names=["未标题 1"]), "C:\\TEMP3D\\未标题 1_001")
        self.assertEqual(project_folder(FOLDER, "项目.c4d", names=["项目", "项目_001", "项目.fbx", "项目_007.fbx"]),
                         "C:\\TEMP3D\\项目_002")

    def test_a_name_ending_in_a_number_keeps_it(self):
        self.assertEqual(export_path(FOLDER, "未标题 1_001", "fbx", names=["未标题 1_001.fbx"]),
                         "C:\\TEMP3D\\未标题 1_001_001.fbx")
        self.assertEqual(export_path(FOLDER, "未标题 1", "fbx", names=["未标题 1.fbx", "未标题 1_001_001.fbx"]),
                         "C:\\TEMP3D\\未标题 1_001.fbx")
        self.assertEqual(export_path(FOLDER, "椅子(新)", "fbx", names=["椅子(新).fbx"]), "C:\\TEMP3D\\椅子(新)_001.fbx")


class FailureMessageTest(unittest.TestCase):
    def test_names_the_file_and_the_usual_causes(self):
        text = failure_message("C:\\TEMP3D\\a.fbx", 5000 * MB)
        self.assertTrue(text.startswith("导出失败：C:\\TEMP3D\\a.fbx"))
        # An export never writes over a file that is there, so one held open elsewhere cannot be the cause.
        self.assertNotIn("正被别的软件打开", text)
        self.assertIn("场景里没有这个格式能导出的内容", text)
        self.assertNotIn("空间不够", text)

    def test_mentions_disk_space_only_below_1_gb(self):
        self.assertIn("C 盘空间不够（剩 300 MB）", failure_message("C:\\TEMP3D\\a.fbx", 300 * MB))
        self.assertNotIn("空间不够", failure_message("C:\\TEMP3D\\a.fbx", 1024 * MB))
        self.assertNotIn("空间不够", failure_message("C:\\TEMP3D\\a.fbx", None))


class FolderMessageTest(unittest.TestCase):
    def test_gives_the_reason_and_points_to_the_settings(self):
        text = folder_message("Z:\\导出", OSError(2, "系统找不到指定的路径。"))
        self.assertTrue(text.startswith("没法建立文件夹：Z:\\导出"), text)
        self.assertIn("系统找不到指定的路径。", text)
        self.assertIn("可以在“快速导出设置”里换一个文件夹", text)


if __name__ == "__main__":
    unittest.main()
