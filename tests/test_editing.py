import unittest

from quickexport.editing import LineEdit


class TypingTest(unittest.TestCase):
    """The text box in the 快速导出 panel, edited the way a Windows text box is."""

    def test_typing_goes_in_at_the_caret(self):
        box = LineEdit("椅子")
        box.insert("1")
        box.left()
        box.insert("x")
        self.assertEqual((box.text, box.caret), ("椅子x1", 3))

    def test_backspace_deletes_before_the_caret_and_delete_after_it(self):
        box = LineEdit("椅子12")
        box.left()
        box.backspace()
        self.assertEqual((box.text, box.caret), ("椅子2", 2))
        box.delete()
        self.assertEqual((box.text, box.caret), ("椅子", 2))

    def test_nothing_is_deleted_past_either_end(self):
        box = LineEdit("椅子")
        box.delete()
        box.home()
        box.backspace()
        self.assertEqual((box.text, box.caret), ("椅子", 0))


class SelectingTest(unittest.TestCase):
    def test_shift_and_the_arrows_select_and_typing_replaces_the_selection(self):
        box = LineEdit("期末作业")
        box.left(extend=True)
        box.left(extend=True)
        self.assertEqual(box.selected(), "作业")
        box.insert("考试")
        self.assertEqual((box.text, box.caret, box.selected()), ("期末考试", 4, ""))

    def test_backspace_and_delete_remove_the_selection(self):
        box = LineEdit("期末作业")
        box.home()
        box.right(extend=True)
        box.right(extend=True)
        box.delete()
        self.assertEqual((box.text, box.caret), ("作业", 0))
        box.select_all()
        box.backspace()
        self.assertEqual((box.text, box.caret), ("", 0))

    def test_an_arrow_without_shift_ends_the_selection_at_its_side(self):
        box = LineEdit("期末作业")
        box.select_all()
        box.left()
        self.assertEqual((box.caret, box.selected()), (0, ""))
        box.select_all()
        box.right()
        self.assertEqual((box.caret, box.selected()), (4, ""))

    def test_home_and_end_with_shift_select_to_the_start_and_the_end(self):
        box = LineEdit("期末作业")
        box.left()
        box.home(extend=True)
        self.assertEqual(box.selected(), "期末作")
        box.end(extend=True)
        self.assertEqual(box.selected(), "业")


class ClipboardTest(unittest.TestCase):
    def test_copy_gives_the_selection_and_cut_also_removes_it(self):
        box = LineEdit("期末作业")
        box.left(extend=True)
        box.left(extend=True)
        self.assertEqual((box.copy(), box.text), ("作业", "期末作业"))
        self.assertEqual((box.cut(), box.text, box.caret), ("作业", "期末", 2))

    def test_paste_replaces_the_selection_and_drops_line_breaks(self):
        box = LineEdit("C:\\TEMP3D")
        box.select_all()
        box.paste('"D:\\导出"\r\n')
        self.assertEqual((box.text, box.caret), ('"D:\\导出"', 7))
