"""The rules of the 快速导出 panel's text boxes, which the plugin draws itself so their text can stay centred: what
typing, deleting, moving the caret and selecting do, the way a Windows text box does them. Plain Python, no Cinema 4D
needed, so it can be tested anywhere."""


class LineEdit(object):
    """One line of text with a caret, the place where typing goes in, counted in characters from the start. The
    selection runs from the anchor to the caret; the anchor stays put while Shift and the arrows move the caret."""

    def __init__(self, text=""):
        self.text = text
        self.caret = self.anchor = len(text)

    def selection(self):
        """Where the selection starts and ends; the same place twice when nothing is selected."""
        return min(self.anchor, self.caret), max(self.anchor, self.caret)

    def selected(self):
        start, end = self.selection()
        return self.text[start:end]

    def _replace_selection(self, typed):
        start, end = self.selection()
        self.text = self.text[:start] + typed + self.text[end:]
        self.caret = self.anchor = start + len(typed)

    def insert(self, typed):
        self._replace_selection(typed)

    def backspace(self):
        if self.anchor == self.caret and self.caret:
            self.anchor -= 1
        self._replace_selection("")

    def delete(self):
        if self.anchor == self.caret:
            self.caret = min(len(self.text), self.caret + 1)
        self._replace_selection("")

    def move(self, place, extend=False):
        """Put the caret at place, selecting from the anchor if extend (Shift is held)."""
        self.caret = max(0, min(len(self.text), place))
        if not extend:
            self.anchor = self.caret

    def left(self, extend=False):
        start, end = self.selection()
        self.move(start if start != end and not extend else self.caret - 1, extend)

    def right(self, extend=False):
        start, end = self.selection()
        self.move(end if start != end and not extend else self.caret + 1, extend)

    def home(self, extend=False):
        self.move(0, extend)

    def end(self, extend=False):
        self.move(len(self.text), extend)

    def select_all(self):
        self.anchor, self.caret = 0, len(self.text)

    def copy(self):
        return self.selected()

    def cut(self):
        taken = self.selected()
        self._replace_selection("")
        return taken

    def paste(self, pasted):
        """Paste replaces the selection; a one-line box has no room for line breaks or tabs, so they are dropped."""
        self._replace_selection("".join(ch for ch in pasted if ch.isprintable()))
