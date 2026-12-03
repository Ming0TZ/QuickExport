"""The plugin's windows: 快速导出设置, where the export folder is chosen, and the 快速导出 panel, a narrow strip the
plugin draws itself: a button for each export, a box for the scene name the exported files take and one for the
export folder."""
import os
import sys
import time

import c4d

from . import editing, exporter, naming, settings
from .desktop import DRAG_LIMIT_S, Desktop

ICON_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "res", "icons")
ID_PATH = 1001
ID_ERROR = 1002
ID_DEFAULT = 1003
ID_OK = 1004
ID_CANCEL = 1005
ID_NAME = 1006  # the name box
ID_MINUS = 1009
ID_PLUS = 1010
ID_FOLDER = 1011  # the path box
ID_SETTINGS = 1012
ID_TITLE = 1013
ID_NAME_LABEL = 1014
ID_FOLDER_LABEL = 1015
ID_SPACER = 1016
ID_STEPS = 1017  # the row of - and +
ID_EXPORTS = 1100  # the export buttons: ID_EXPORTS and then their place in the list of exports
TITLE = "快速导出"
# A window with Cinema 4D's own small title bar: Windows lets a window with its own title bar be no narrower than 136
# pixels, this kind can be as narrow as the strip.
PANEL_KIND = c4d.DLG_TYPE_ASYNC_TOOLBAR
PANEL_WIDTH = 88  # with the 8 pixel frame Windows adds on each side, the strip is 72 pixels across
MARGIN = 10  # between the sides of the strip and its buttons
TILE_H, TILE_GAP = 28, 7  # the export buttons, and the room under each
# The text boxes reach closer to the sides than the buttons, so C:\TEMP3D fits in a 72 pixel strip: their room to
# the sides, their height, the room under each, and inside them left and right of the text.
BOX_MARGIN, BOX_H, BOX_GAP, TEXT_PAD = 4, 22, 6, 2
STEP_W, STEP_H, STEP_GAP = 22, 20, 6  # - and +, side by side in the middle, and the room between them
LINK_PAD = 8  # around 设置, inside the part that lights up under the mouse
RADIUS = 4  # of the round corners
TILE, STEP, LINK = "tile", "step", "link"  # the kinds of Button
# The export buttons' font. Cinema 4D 2023 and 2024 hide the big font in their preferences and draw nothing in it;
# 2026 has it. Earlier versions, and 2025, which could not be tried, use bold like the panel's title.
TILE_FONT = c4d.FONT_BIG if c4d.GetC4DVersion() >= 2026000 else c4d.FONT_BOLD


def load_icon(name):
    """An icon from res/icons, marked as double resolution so it shows at half its size like Cinema 4D's own icons."""
    bmp = c4d.bitmaps.BaseBitmap()
    if bmp.InitWith(os.path.join(ICON_DIR, name + ".png"))[0] != c4d.IMAGERESULT_OK:
        return None
    pixel_ratio = getattr(c4d, "BASEBITMAP_DATA_GUIPIXELRATIO", None)
    if pixel_ratio is not None:
        bmp.SetData(pixel_ratio, 2.0)
    return bmp


def _color(color_id):
    """A colour of Cinema 4D's interface, so the drawn gadgets follow the interface's colours."""
    return c4d.gui.GetGuiWorldColor(color_id)


def _lighter(color, delta):
    """color made lighter by delta out of 255, or darker for a negative delta."""
    return c4d.Vector(*(min(max(part + delta / 255.0, 0.0), 1.0) for part in (color.x, color.y, color.z)))


def _mix(color, other, share):
    """color with share (0 to 1) of other mixed in."""
    return color * (1.0 - share) + other * share


def _add_ok_cancel(dialog, with_default=False):
    dialog.GroupBegin(200, c4d.BFH_SCALEFIT, 4, 0)
    dialog.GroupBorderSpace(10, 4, 10, 10)
    if with_default:
        dialog.AddButton(ID_DEFAULT, c4d.BFH_LEFT, name="恢复默认")
    dialog.AddStaticText(201, c4d.BFH_SCALEFIT, 0, 0, "")
    dialog.AddButton(ID_OK, c4d.BFH_RIGHT, name="确定")
    dialog.AddButton(ID_CANCEL, c4d.BFH_RIGHT, name="取消")
    dialog.GroupEnd()


class SettingsDialog(c4d.gui.GeDialog):
    def __init__(self, settings_file, default_folder):
        super(SettingsDialog, self).__init__()
        self.settings_file = settings_file
        self.default_folder = default_folder

    def CreateLayout(self):
        self.SetTitle("快速导出 - 设置")
        self.GroupBegin(100, c4d.BFH_SCALEFIT | c4d.BFV_TOP, 1, 0)
        self.GroupBorderSpace(10, 10, 10, 4)
        self.GroupSpace(0, 6)
        self.AddStaticText(101, c4d.BFH_LEFT, 0, 0, "导出路径：")
        path_box = c4d.BaseContainer()
        path_box[c4d.FILENAME_DIRECTORY] = True
        self.AddCustomGui(ID_PATH, c4d.CUSTOMGUI_FILENAME, "", c4d.BFH_SCALEFIT, c4d.gui.SizePix(420), 0, path_box)
        self.AddStaticText(ID_ERROR, c4d.BFH_SCALEFIT, 0, 0, "")
        self.GroupEnd()
        _add_ok_cancel(self, with_default=True)
        return True

    def InitValues(self):
        self.SetFilename(ID_PATH, settings.load_folder(self.settings_file, self.default_folder))
        return True

    def Command(self, cid, msg):
        if cid == ID_DEFAULT:
            self.SetFilename(ID_PATH, self.default_folder)
            self.SetString(ID_ERROR, "")
        elif cid == ID_OK:
            self._save()
        elif cid == ID_CANCEL:
            self.Close()
        return True

    def _save(self):
        folder, error = settings.normalize_folder(self.GetFilename(ID_PATH), sys.platform)
        if error is None:
            try:
                settings.save_folder(self.settings_file, folder)
            except OSError as problem:
                error = "保存失败：%s" % (problem.strerror or problem)
        if error is not None:
            self.SetString(ID_ERROR, error)
            return
        c4d.StatusSetText("快速导出：导出文件夹已设为 " + folder)
        self.Close()


def _corner_cells(radius, samples=4, cache={}):
    """How much of each pixel in the corner of a block with round corners the block covers, from 0 to 1, as
    [(column, row, share), ...] counted from the corner pixel; worked out once for each radius."""
    if radius not in cache:
        cells = []
        for row in range(radius):
            for column in range(radius):
                inside = 0
                for sy in range(samples):
                    for sx in range(samples):
                        dx = radius - column - (sx + 0.5) / samples
                        dy = radius - row - (sy + 0.5) / samples
                        inside += dx * dx + dy * dy <= radius * radius
                cells.append((column, row, inside / float(samples * samples)))
        cache[radius] = cells
    return cache[radius]


def _round_block(area, left, top, right, bottom, color, background=None, edges=True):
    """A block with soft round corners, blended into what is behind it, the panel's background unless said; with
    edges, a little lighter along its top and darker along its bottom like Cinema 4D's buttons. Drawn pixel by pixel
    at the corners, as Cinema 4D 2023 cannot draw round corners itself."""
    background = _color(c4d.COLOR_BG) if background is None else background
    radius = max(0, min(RADIUS, (right - left + 1) // 2, (bottom - top + 1) // 2))
    area.DrawSetPen(color)
    area.DrawRectangle(left + radius, top, right - radius, bottom)
    area.DrawRectangle(left, top + radius, right, bottom - radius)
    if edges:
        area.DrawSetPen(_lighter(color, 12))
        area.DrawLine(left + radius, top, right - radius, top)
        area.DrawSetPen(_lighter(color, -12))
        area.DrawLine(left + radius, bottom, right - radius, bottom)
    for column, row, share in _corner_cells(radius):
        if share > 0:
            area.DrawSetPen(_mix(background, color, share))
            for x, y in ((left + column, top + row), (right - column, top + row), (left + column, bottom - row),
                         (right - column, bottom - row)):
                area.DrawRectangle(x, y, x, y)


def _text_in(area, text, font, color, left, top, width, height):
    """text in the middle of a rectangle."""
    area.DrawSetFont(font)
    area.DrawSetTextCol(color, c4d.COLOR_TRANS)
    area.DrawText(text, left + (width - area.DrawGetTextWidth(text)) // 2,
                  top + (height - area.DrawGetFontHeight()) // 2)


class _Area(c4d.gui.GeUserArea):
    """A drawn part of the 快速导出 panel, as wide as the strip with its margins and the room under it, so pressing
    anywhere off its button or box, its hot part, drags the window the way its title bar does. A button lights up
    under the mouse like Cinema 4D's own and, when clicked, tells the panel the way Cinema 4D's own buttons do: its
    Command gets the part's id.

    Cinema 4D says where the mouse is while it moves over a part, in screen coordinates, but not when it has left. So
    while a button is lit, a timer asks Windows where the mouse is (asked of Cinema 4D, it can be an older position),
    and the button goes dark once two checks in a row find the mouse off it."""
    MOUSE_CHECK_MS = 100
    CHECKS_AWAY = 2

    def __init__(self, height, tooltip=""):
        self.height = height
        self.tooltip = tooltip
        self.lit = False
        self._away = 0

    def GetMinSize(self):
        return 0, self.height

    def hot(self, x, y):
        """Whether a point, in the part's own coordinates, is on its button or box; a part without one has none."""
        return False

    def lights(self):
        """Whether its hot part lights up under the mouse."""
        return False

    def DrawMsg(self, x1, y1, x2, y2, msg):
        self.OffScreenOn()
        self.DrawSetPen(c4d.COLOR_BG)
        self.DrawRectangle(0, 0, self.GetWidth() - 1, self.GetHeight() - 1)
        self.paint(self.GetWidth(), self.GetHeight())

    def paint(self, width, height):
        pass

    def Message(self, msg, result):
        if msg.GetId() == c4d.BFM_GETCURSORINFO:
            over = self._hot_at(msg[c4d.BFM_DRAG_SCREENX], msg[c4d.BFM_DRAG_SCREENY], self.Screen2Local)
            panel = self.GetDialog()
            if panel is not None:
                panel.light(self if over and self.lights() else None)
            if over and self.tooltip:
                result.SetId(c4d.BFM_GETCURSORINFO)
                result.SetString(c4d.RESULT_BUBBLEHELP, self.tooltip)
                return True
        return c4d.gui.GeUserArea.Message(self, msg, result)

    def set_lit(self, lit):
        if lit != self.lit:
            self.lit = lit
            self._away = 0
            self.SetTimer(self.MOUSE_CHECK_MS if lit else 0)
            self.Redraw()

    def Timer(self, msg):
        if not self.lit:
            return
        if self._mouse_on_hot_part():
            self._away = 0
            return
        self._away += 1
        if self._away >= self.CHECKS_AWAY:
            self.set_lit(False)

    def _mouse_on_hot_part(self):
        panel = self.GetDialog()
        position = panel.desktop.mouse_position() if panel is not None else None
        if position is not None:
            return self._hot_at(position[0], position[1], self.Screen2Local)
        mouse = c4d.BaseContainer()
        return bool(self.GetInputState(c4d.BFM_INPUT_MOUSE, c4d.BFM_INPUT_MOUSELEFT, mouse)) and \
            self._hot_at(mouse[c4d.BFM_INPUT_X], mouse[c4d.BFM_INPUT_Y], self.Global2Local)

    def InputEvent(self, msg):
        if msg[c4d.BFM_INPUT_DEVICE] != c4d.BFM_INPUT_MOUSE or msg[c4d.BFM_INPUT_CHANNEL] != c4d.BFM_INPUT_MOUSELEFT:
            return False
        if self._hot_at(msg[c4d.BFM_INPUT_X], msg[c4d.BFM_INPUT_Y], self.Global2Local):
            self.pressed(msg)
        else:
            panel = self.GetDialog()
            if panel is not None:
                panel.desktop.drag(self, msg, TITLE)
        return True

    def pressed(self, msg):
        """A click on the hot part."""
        click = c4d.BaseContainer(c4d.BFM_ACTION)
        click.SetInt32(c4d.BFM_ACTION_ID, self.GetId())
        self.SendParentMessage(click)

    def local_x(self, msg):
        """Where an input event happened across the part."""
        offset = self.Global2Local()
        return int(msg[c4d.BFM_INPUT_X]) + (offset["x"] if offset else 0)

    def _hot_at(self, x, y, to_local):
        """Whether a point is on the hot part; to_local gives the offset that makes the point's coordinates local:
        Global2Local for the window coordinates of input events, Screen2Local for screen coordinates."""
        offset = to_local()
        return bool(offset) and self.hot(int(x) + offset["x"], int(y) + offset["y"])


class Label(_Area):
    """Text in the middle of the strip: its bold title with a line under it, or a grey heading like 场景命名."""

    def __init__(self, text, title=False):
        _Area.__init__(self, 0)
        self.text = text
        self.title = title

    def _font(self):
        self.DrawSetFont(c4d.FONT_BOLD if self.title else c4d.FONT_STANDARD)

    def GetMinSize(self):
        self._font()
        return self.DrawGetTextWidth(self.text) + 4, self.DrawGetFontHeight() + (20 if self.title else 14)

    def paint(self, width, height):
        if self.title:
            _text_in(self, self.text, c4d.FONT_BOLD, c4d.COLOR_TEXT_BUTTON, 0, 0, width, height - 8)
            self.DrawSetPen(_lighter(_color(c4d.COLOR_BG), 11))
            self.DrawLine(MARGIN, height - 5, width - 1 - MARGIN, height - 5)
        else:
            _text_in(self, self.text, c4d.FONT_STANDARD, c4d.COLOR_TEXT, 0, 8, width, height - 11)


class Blank(_Area):
    """Room that grows with a docked panel, so 设置 stays at the bottom."""

    def __init__(self):
        _Area.__init__(self, 10)


class Button(_Area):
    """A button of the strip: a dark block with soft round corners, inset from the sides of the strip, that turns
    blue grey under the mouse, for an export (TILE); a small lighter block for - and +, which sit side by side in
    the middle, - left of it and + right (STEP); or just a name with a line over it, on a block only under the
    mouse, for 设置 (LINK). pad is the room around an export's block: left, top, right, bottom."""

    def __init__(self, name, tooltip="", kind=TILE, pad=(MARGIN, 0, MARGIN, TILE_GAP), left_of_middle=False):
        _Area.__init__(self, 0, tooltip)
        self.name = name
        self.kind = kind
        self.pad = pad
        self.left_of_middle = left_of_middle

    def _font(self):
        self.DrawSetFont(TILE_FONT if self.kind == TILE else c4d.FONT_STANDARD)
        return self.DrawGetTextWidth(self.name), self.DrawGetFontHeight()

    def GetMinSize(self):
        width, height = self._font()
        if self.kind == LINK:
            return width + 2 * LINK_PAD + 2 * MARGIN, height + 20
        if self.kind == STEP:
            return STEP_W + STEP_GAP, STEP_H
        left, top, right, bottom = self.pad
        return width + 8 + left + right, TILE_H + top + bottom

    def block(self, width, height):
        """The block's left, top, right and bottom, in the part's own coordinates."""
        if self.kind == LINK:
            text_width = self._font()[0] + 2 * LINK_PAD
            left = (width - text_width) // 2
            return left, 7, left + text_width - 1, height - 4
        if self.kind == STEP:
            # Each of - and + has half the row; the room between them is split between the two halves.
            if self.left_of_middle:
                right = width - 1 - STEP_GAP // 2
                return right - STEP_W + 1, 0, right, STEP_H - 1
            left = STEP_GAP - STEP_GAP // 2
            return left, 0, left + STEP_W - 1, STEP_H - 1
        left, top, right, bottom = self.pad
        return left, top, width - 1 - right, height - 1 - bottom

    def hot(self, x, y):
        left, top, right, bottom = self.block(self.GetWidth(), self.GetHeight())
        return left <= x <= right and top <= y <= bottom

    def lights(self):
        return True

    def paint(self, width, height):
        left, top, right, bottom = self.block(width, height)
        if self.kind == LINK:
            self.DrawSetPen(_lighter(_color(c4d.COLOR_BG), 11))
            self.DrawLine(MARGIN, 3, width - 1 - MARGIN, 3)
            if self.lit:
                _round_block(self, left, top, right, bottom, _color(c4d.COLOR_ICONS_BG_HIGHLIGHT), edges=False)
        elif self.kind == TILE:
            if self.lit:
                color = _lighter(_mix(_color(c4d.COLOR_BGGADGET), _color(c4d.COLOR_BGFOCUS), 0.45), 5)
            else:
                color = _lighter(_color(c4d.COLOR_BG), 15)
            _round_block(self, left, top, right, bottom, color)
        else:
            _round_block(self, left, top, right, bottom, _lighter(_color(c4d.COLOR_BGGADGET), 22 if self.lit else 0))
        font = TILE_FONT if self.kind == TILE else c4d.FONT_STANDARD
        _text_in(self, self.name, font, c4d.COLOR_TEXT_BUTTON, left, top, right - left + 1, bottom - top + 1)


class TextBox(_Area):
    """A text box the plugin draws itself, so its text can stay in the middle, even while typing, which Cinema 4D's
    own text box cannot do. Clicking puts the caret where clicked, a double click selects everything, dragging
    selects; the keys work as in a Windows text box (see editing.LineEdit), and Chinese comes in through the input
    method. Enter, Tab or a click elsewhere end the typing; Esc puts back the text from before. A name or folder too
    long for the box shows shortened while nobody types (naming.squeeze), and scrolls with the caret while somebody
    does.

    While typing it tells the panel the way Cinema 4D's own text box does: a command marked BFM_ACTION_STRCHG for each
    change, then one without when the typing ends."""
    BLINK_MS = 530

    def __init__(self, folder=False):
        _Area.__init__(self, BOX_H + BOX_GAP)
        self.folder = folder
        self.edit = editing.LineEdit()
        self.editing = False
        self._before = ""
        self._caret_on = True
        self._scroll = 0

    @property
    def text(self):
        return self.edit.text

    def show(self, text):
        """Show text, unless somebody is typing."""
        if not self.editing and text != self.edit.text:
            self.edit = editing.LineEdit(text)
            self.Redraw()

    def end(self, keep=True):
        """Stop typing, keeping what was typed unless not keep; the panel, which calls this, is not told."""
        if self.editing:
            if not keep:
                self.edit = editing.LineEdit(self._before)
            self.editing = False
            self._scroll = 0
            self.SetTimer(0)
            self.Redraw()

    def shown_text(self):
        """What the box shows while nobody types: the text, or as much as fits."""
        self.DrawSetFont(c4d.FONT_STANDARD)
        room = self._room()
        return naming.squeeze(self.edit.text, lambda text: self.DrawGetTextWidth(text) <= room, self.folder)

    def GetMinSize(self):
        return 2 * BOX_MARGIN + 20, self.height

    def _box(self):
        return BOX_MARGIN, 0, self.GetWidth() - 1 - BOX_MARGIN, BOX_H - 1

    def _room(self):
        """How wide the text can show."""
        return self.GetWidth() - 2 * BOX_MARGIN - 2 * TEXT_PAD

    def hot(self, x, y):
        left, top, right, bottom = self._box()
        return left <= x <= right and top <= y <= bottom

    def _text_left(self, text):
        """Where text starts: in the middle when it fits; while typing a text too long for the box, scrolled so the
        caret stays in view."""
        self.DrawSetFont(c4d.FONT_STANDARD)
        room, width = self._room(), self.DrawGetTextWidth(text)
        if width <= room:
            return BOX_MARGIN + TEXT_PAD + (room - width) // 2
        caret = self.DrawGetTextWidth(text[:self.edit.caret])
        self._scroll = max(0, min(width - room, caret, max(self._scroll, caret - room)))
        return BOX_MARGIN + TEXT_PAD - self._scroll

    def paint(self, width, height):
        left, top, right, bottom = self._box()
        fill = _color(c4d.COLOR_BGEDIT)
        if self.editing:
            outline = _color(c4d.COLOR_BGFOCUS)
            _round_block(self, left, top, right, bottom, outline, edges=False)
            _round_block(self, left + 1, top + 1, right - 1, bottom - 1, fill, outline, edges=False)
        else:
            _round_block(self, left, top, right, bottom, fill, edges=False)
        text = self.edit.text if self.editing else self.shown_text()
        x = self._text_left(text)
        self.DrawSetFont(c4d.FONT_STANDARD)
        y = top + (BOX_H - self.DrawGetFontHeight()) // 2
        self.SetClippingRegion(left + 2, top, right - left - 3, BOX_H)
        start, end = self.edit.selection() if self.editing else (0, 0)
        if start != end:
            self.DrawSetPen(c4d.COLOR_BGSELECTEDTEXT)
            self.DrawRectangle(x + self.DrawGetTextWidth(text[:start]), top + 3,
                               x + self.DrawGetTextWidth(text[:end]) - 1, bottom - 3)
        for part, begin, color in ((text[:start], 0, c4d.COLOR_TEXT_EDIT),
                                   (text[start:end], start, c4d.COLOR_TEXT_BUTTON),
                                   (text[end:], end, c4d.COLOR_TEXT_EDIT)):
            if part:
                self.DrawSetTextCol(color, c4d.COLOR_TRANS)
                self.DrawText(part, x + self.DrawGetTextWidth(text[:begin]), y)
        if self.editing and self._caret_on and start == end:
            caret = x + self.DrawGetTextWidth(text[:self.edit.caret])
            self.DrawSetPen(c4d.COLOR_TEXT_EDIT)
            self.DrawLine(caret, top + 4, caret, bottom - 4)
        self.ClearClippingRegion()

    def _place_at(self, x):
        """The place in the text nearest to x, across the part."""
        self.DrawSetFont(c4d.FONT_STANDARD)
        text = self.edit.text
        left = self._text_left(text)
        return min(range(len(text) + 1), key=lambda place: abs(left + self.DrawGetTextWidth(text[:place]) - x))

    def pressed(self, msg):
        if not self.editing:
            self.editing = True
            self._before = self.edit.text
            self._scroll = 0
            panel = self.GetDialog()
            if panel is not None:
                panel.Activate(self.GetId())
        if msg.GetBool(c4d.BFM_INPUT_DOUBLECLICK):
            self.edit.select_all()
        else:
            shift = bool(msg.GetInt32(c4d.BFM_INPUT_QUALIFIER) & c4d.QSHIFT)
            self.edit.move(self._place_at(self.local_x(msg)), shift)
            self._drag_to_select(msg)
        self._show_caret()

    def _drag_to_select(self, msg):
        """Select from where the button went down to where the mouse is, until it goes up."""
        panel = self.GetDialog()
        if panel is None or panel.desktop.button_down() is False:
            return
        x = self.local_x(msg)
        self.MouseDragStart(c4d.BFM_INPUT_MOUSELEFT, msg[c4d.BFM_INPUT_X], msg[c4d.BFM_INPUT_Y],
                            c4d.MOUSEDRAGFLAGS_DONTHIDEMOUSE)
        began = time.time()
        try:
            while time.time() - began < DRAG_LIMIT_S:
                result, dx, dy, channels = self.MouseDrag()
                if result != c4d.MOUSEDRAGRESULT_CONTINUE or panel.desktop.button_down() is False:
                    break
                x -= dx
                self.edit.move(self._place_at(x), True)
                self._show_caret()
        finally:
            self.MouseDragEnd()

    def InputEvent(self, msg):
        if msg[c4d.BFM_INPUT_DEVICE] == c4d.BFM_INPUT_KEYBOARD:
            return self._key(msg) if self.editing else False
        return _Area.InputEvent(self, msg)

    def _key(self, msg):
        """A key typed into the box. Every key is kept, so none sets off a shortcut of Cinema 4D's while typing, except
        with Alt and the function keys F1 to F24."""
        channel = msg[c4d.BFM_INPUT_CHANNEL]
        typed = msg.GetString(c4d.BFM_INPUT_ASC)
        qualifier = msg.GetInt32(c4d.BFM_INPUT_QUALIFIER)
        if qualifier & c4d.QALT or c4d.KEY_F1 <= channel <= c4d.KEY_F24:
            return False
        shift, ctrl = bool(qualifier & c4d.QSHIFT), bool(qualifier & c4d.QCTRL)
        edit, before = self.edit, self.edit.text
        moves = {c4d.KEY_LEFT: edit.left, c4d.KEY_RIGHT: edit.right, c4d.KEY_HOME: edit.home, c4d.KEY_END: edit.end}
        if channel in (c4d.KEY_ENTER, c4d.KEY_TAB, c4d.KEY_ESC):
            self._typing_ended(keep=channel != c4d.KEY_ESC)
            return True
        if channel == c4d.KEY_BACKSPACE:
            edit.backspace()
        elif channel == c4d.KEY_DELETE:
            edit.delete()
        elif channel in moves:
            moves[channel](shift)
        elif ctrl:
            letter = chr(channel).upper() if 0 < channel < 0x110000 else ""
            if letter == "A":
                edit.select_all()
            elif letter in ("C", "X") and edit.selected():
                c4d.CopyStringToClipboard(edit.copy() if letter == "C" else edit.cut())
            elif letter == "V":
                edit.paste(c4d.GetStringFromClipboard() or "")
            # Other keys with Ctrl, such as Ctrl+Z, do nothing here rather than undo something in the scene.
        elif typed and typed.isprintable():
            edit.insert(typed)
        if edit.text != before:
            self._tell(typing=True)
        self._show_caret()
        return True

    def Message(self, msg, result):
        if msg.GetId() == c4d.BFM_LOSTFOCUS:
            self._typing_ended(keep=True)
        return _Area.Message(self, msg, result)

    def Timer(self, msg):
        if self.editing:
            self._caret_on = not self._caret_on
            self.Redraw()

    def _show_caret(self):
        self._caret_on = True
        if self.editing:
            self.SetTimer(self.BLINK_MS)
        self.Redraw()

    def _typing_ended(self, keep):
        if self.editing:
            self.end(keep)
            self._tell(typing=False)

    def _tell(self, typing):
        action = c4d.BaseContainer(c4d.BFM_ACTION)
        action.SetInt32(c4d.BFM_ACTION_ID, self.GetId())
        action.SetBool(c4d.BFM_ACTION_STRCHG, typing)
        self.SendParentMessage(action)


class Panel(c4d.gui.GeDialog):
    """快速导出: the plugin's own panel, a narrow strip to dock in the layout or leave floating: the title, a button
    for each export, a box for the active scene's name with - and + under it, a box for the export folder, and 设置
    at the bottom. Pressing a blank part of a floating strip drags it.

    Typing a new name and pressing Enter, or clicking elsewhere, renames that scene, so the export buttons name their
    files after it; Esc keeps the name. - and + count the number at the end of the name down and up, the way Blender's
    file name box does, and rename right away. The path box works the same way for the export folder: what is typed
    there becomes the folder the exports go to, as in 快速导出设置, which 设置 opens to pick a folder or go back to the
    default one."""

    def __init__(self, exports, settings_command, run_command, show_problem, show_status, export_folder,
                 save_folder, active_document=c4d.documents.GetActiveDocument, desktop=None):
        """exports: [(command id, name, tooltip), ...]; save_folder(folder) makes folder the export folder, raising
        OSError when it cannot be saved; desktop: what is asked of Windows (desktop.Desktop)."""
        super(Panel, self).__init__()
        self.exports = exports
        self.areas = {ID_TITLE: Label(TITLE, title=True)}
        for index, (_, name, tooltip) in enumerate(exports):
            self.areas[ID_EXPORTS + index] = Button(name, tooltip)
        self.areas[ID_NAME_LABEL] = Label("场景命名")
        self.areas[ID_NAME] = TextBox()
        self.areas[ID_MINUS] = Button("−", "名字末尾的数字减 1", STEP, left_of_middle=True)
        self.areas[ID_PLUS] = Button("+", "名字末尾的数字加 1", STEP)
        self.areas[ID_FOLDER_LABEL] = Label("导出路径")
        self.areas[ID_FOLDER] = TextBox(folder=True)
        self.areas[ID_SPACER] = Blank()
        self.areas[ID_SETTINGS] = Button("设置", "快速导出设置：选导出文件夹、恢复默认", LINK)
        self.settings_command = settings_command
        self.run_command = run_command
        self.show_problem = show_problem
        self.show_status = show_status
        self.export_folder = export_folder
        self.save_folder = save_folder
        self.active_document = active_document
        self.desktop = desktop if desktop is not None else Desktop()
        self._typed_for = None  # the scene whose new name is being typed
        self._folder_typed = False  # whether a new export folder is being typed

    def CreateLayout(self):
        self.SetTitle(TITLE)
        self.GroupBegin(100, c4d.BFH_SCALEFIT | c4d.BFV_SCALEFIT, 1, 0)
        self.GroupBorderSpace(0, 0, 0, 0)
        self.GroupSpace(0, 0)
        for gid in [ID_TITLE] + [ID_EXPORTS + index for index in range(len(self.exports))] + [ID_NAME_LABEL, ID_NAME]:
            self._add_area(gid)
        self.GroupBegin(ID_STEPS, c4d.BFH_SCALEFIT | c4d.BFV_GRIDGROUP_EQUALCOLS, 2, 0)
        self.GroupBorderSpace(0, 0, 0, 0)
        self.GroupSpace(0, 0)
        self._add_area(ID_MINUS)
        self._add_area(ID_PLUS)
        self.GroupEnd()
        self._add_area(ID_FOLDER_LABEL)
        self._add_area(ID_FOLDER)
        self._add_area(ID_SPACER, c4d.BFH_SCALEFIT | c4d.BFV_SCALEFIT)
        self._add_area(ID_SETTINGS)
        self.GroupEnd()
        return True

    def _add_area(self, gid, flags=c4d.BFH_SCALEFIT):
        self.AddUserArea(gid, flags)
        self.AttachUserArea(self.areas[gid], gid)

    def light(self, area):
        """Light the button area up, and only it; None for none."""
        for part in self.areas.values():
            if part.lights():
                part.set_lit(part is area)

    def InitValues(self):
        self._typed_for = None
        self._folder_typed = False
        self._show_active_scene()
        self._show_export_folder()
        # Saving under a new name may not announce itself, nor may a new export folder chosen elsewhere, so look again
        # every half second.
        self.SetTimer(500)
        return True

    def CoreMessage(self, cid, msg):
        if cid == c4d.EVMSG_CHANGE:
            self._show_active_scene()
        return c4d.gui.GeDialog.CoreMessage(self, cid, msg)

    def Timer(self, msg):
        self._show_active_scene()
        self._show_export_folder()

    def Command(self, cid, msg):
        if cid in (ID_MINUS, ID_PLUS):
            self._step(-1 if cid == ID_MINUS else 1)
        elif cid == ID_SETTINGS:
            self._run(self.settings_command)
        elif ID_EXPORTS <= cid < ID_EXPORTS + len(self.exports):
            self._run(self.exports[cid - ID_EXPORTS][0])
        # The boxes send BFM_ACTION_STRCHG while the user types, then one more command when the typing ends.
        elif cid == ID_NAME:
            if msg.GetBool(c4d.BFM_ACTION_STRCHG):
                if self._typed_for is None:
                    self._typed_for = self.active_document()
            else:
                self._end_edit()
        elif cid == ID_FOLDER:
            if msg.GetBool(c4d.BFM_ACTION_STRCHG):
                self._folder_typed = True
            elif self._folder_typed:
                self._end_folder_edit()
        return True

    def _step(self, step):
        # - or + may be clicked before or after the name box hears that the typing ended; either way this numbers the
        # name the box shows, typed or not, for the scene it was typed for.
        doc, self._typed_for = self._typed_for or self.active_document(), None
        box = self.areas[ID_NAME]
        box.end()
        box.show(naming.step_number(box.text, step))
        self._rename(doc)

    def _run(self, command):
        # A button may be clicked before a box hears that the typing ended; the command still gets the new name and
        # folder, and does not run when one was refused.
        if self._typed_for is not None and not self._end_edit():
            return
        if self._folder_typed and not self._end_folder_edit():
            return
        for gid in (ID_NAME, ID_FOLDER):
            self.areas[gid].end()
        self.run_command(command)
        # The settings window may have just chosen another export folder.
        self._show_export_folder()

    def _end_folder_edit(self):
        """Make the folder typed in the path box the export folder; False if it was refused."""
        self._folder_typed = False
        box = self.areas[ID_FOLDER]
        box.end()
        folder, problem = settings.normalize_folder(box.text, sys.platform)
        if problem is None and folder != self.export_folder():
            try:
                self.save_folder(folder)
            except OSError as error:
                problem = "保存失败：%s" % (error.strerror or error)
            else:
                self.show_status("快速导出：导出文件夹已设为 " + folder)
        # Show the folder in use, tidied up or as it was, before a message box takes the focus.
        self._show_export_folder()
        if problem is not None:
            self.show_problem("没有改导出路径。" + problem)
            return False
        return True

    def _show_export_folder(self):
        if not self._folder_typed:
            self.areas[ID_FOLDER].show(self.export_folder())

    def _end_edit(self):
        """Rename the scene the name was typed for; False if the name was refused."""
        doc, self._typed_for = self._typed_for, None
        self.areas[ID_NAME].end()
        if doc is None:
            self._show_active_scene()
            return True
        return self._rename(doc)

    def _rename(self, doc):
        has_file = exporter.has_file(doc)
        name, problem = naming.scene_name(self.areas[ID_NAME].text, has_file)
        if problem is not None:
            # Put the name back before the message box takes the focus.
            self._show_active_scene()
            self.show_problem("没有改名。" + problem)
            return False
        # Compared without extensions, so a scene opened from 模型.fbx is not renamed 模型.c4d by an unchanged name.
        if naming.editable_name(name, has_file) != naming.editable_name(doc.GetDocumentName(), has_file):
            doc.SetDocumentName(name)
            c4d.EventAdd()
            message = "快速导出：场景已改名为 " + name
            if has_file:
                # A saved scene's name is its file name, so Ctrl+S saves the renamed scene as a new file.
                message += "，按 Ctrl+S 会存成新名字的文件，原文件不变"
            self.show_status(message)
        self._show_active_scene()
        return True

    def _show_active_scene(self):
        if self._typed_for is not None:
            return
        doc = self.active_document()
        if doc is not None:
            self.areas[ID_NAME].show(naming.editable_name(doc.GetDocumentName(), exporter.has_file(doc)))
