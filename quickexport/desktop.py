"""What the 快速导出 panel needs from the operating system that Cinema 4D does not offer: where the mouse is on the
screen, and moving the panel's own window while a blank part of it is dragged. Only on Windows; elsewhere
mouse_position gives None, so the panel asks Cinema 4D instead, and the window moves by its title bar."""
import ctypes
import os
import sys
import time

import c4d

WINDOWS = sys.platform == "win32"
DRAG_LIMIT_S = 30  # a drag never holds Cinema 4D up longer than this, even if the button going up was missed

if WINDOWS:
    from ctypes import wintypes

    # A library object of our own, so the argument types set here do not change them for other plugins.
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    _user32.WindowFromPoint.argtypes = [wintypes.POINT]
    _user32.WindowFromPoint.restype = wintypes.HWND
    _user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetAncestor.restype = wintypes.HWND
    _user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, wintypes.UINT]
    _user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    _user32.GetAsyncKeyState.restype = ctypes.c_short
    _user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    _GA_ROOT = 2
    _SWP_NOSIZE, _SWP_NOZORDER, _SWP_NOACTIVATE = 0x0001, 0x0004, 0x0010
    _VK_LBUTTON, _VK_RBUTTON, _SM_SWAPBUTTON = 0x01, 0x02, 23


def _title(hwnd):
    text = ctypes.create_unicode_buffer(256)
    _user32.GetWindowTextW(hwnd, text, 256)
    return text.value


def _owned(hwnd):
    process = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process))
    return process.value == os.getpid()


def _button_down():
    """Whether the main mouse button is still down; it is the right one for a mouse set up for the left hand."""
    button = _VK_RBUTTON if _user32.GetSystemMetrics(_SM_SWAPBUTTON) else _VK_LBUTTON
    return bool(_user32.GetAsyncKeyState(button) & 0x8000)


class Desktop(object):
    def mouse_position(self):
        """Where the mouse is, in screen pixels, as Windows has it right now; None where that cannot be asked."""
        if not WINDOWS:
            return None
        point = wintypes.POINT()
        if not _user32.GetCursorPos(ctypes.byref(point)):
            return None
        return point.x, point.y

    def button_down(self):
        """Whether the main mouse button is held down right now; None where that cannot be asked."""
        return _button_down() if WINDOWS else None

    def drag(self, area, msg, title):
        """Move the window titled title along with the mouse while the button pressed on area stays down, the way
        dragging its title bar does. Nothing happens when the panel is docked, and so in Cinema 4D's main window, or
        shares its window with other panels; True if the window was dragged."""
        start = self.mouse_position()
        if start is None:
            return False
        window = _user32.GetAncestor(_user32.WindowFromPoint(wintypes.POINT(*start)), _GA_ROOT)
        if not window or not _owned(window) or _title(window) != title:
            return False
        rect = wintypes.RECT()
        _user32.GetWindowRect(window, ctypes.byref(rect))
        area.MouseDragStart(c4d.BFM_INPUT_MOUSELEFT, msg[c4d.BFM_INPUT_X], msg[c4d.BFM_INPUT_Y],
                            c4d.MOUSEDRAGFLAGS_DONTHIDEMOUSE)
        began = time.time()
        try:
            while time.time() - began < DRAG_LIMIT_S:
                if area.MouseDrag()[0] != c4d.MOUSEDRAGRESULT_CONTINUE or not _button_down():
                    break
                x, y = self.mouse_position() or start
                _user32.SetWindowPos(window, None, rect.left + x - start[0], rect.top + y - start[1], 0, 0,
                                     _SWP_NOSIZE | _SWP_NOZORDER | _SWP_NOACTIVATE)
        finally:
            area.MouseDragEnd()
        return True
