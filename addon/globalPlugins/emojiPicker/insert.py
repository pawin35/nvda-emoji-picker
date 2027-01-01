# Emoji Picker: an add-on for NVDA
# Copyright (C) 2026-2027 pawin35
# Released under the GNU General Public License, version 2. See COPYING.txt.

"""Types text into the window that was in front before the picker opened."""

import ctypes
from collections.abc import Callable
from ctypes import wintypes
from typing import Any

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 2
KEYEVENTF_UNICODE = 4
# Enter, Shift, Control, Alt, left and right Windows
HELD_KEYS = (0x0D, 0x10, 0x11, 0x12, 0x5B, 0x5C)
POLL_MS = 30
MAX_POLLS = 70  # about two seconds
SETTLE_MS = 120  # lets the application put focus back in its text field


class KEYBDINPUT(ctypes.Structure):
	_fields_ = (
		("wVk", wintypes.WORD),
		("wScan", wintypes.WORD),
		("dwFlags", wintypes.DWORD),
		("time", wintypes.DWORD),
		("dwExtraInfo", ctypes.c_size_t),
	)


class MOUSEINPUT(ctypes.Structure):
	# Unused, but it is the largest member and so sets the size Windows expects.
	_fields_ = (
		("dx", wintypes.LONG),
		("dy", wintypes.LONG),
		("mouseData", wintypes.DWORD),
		("dwFlags", wintypes.DWORD),
		("time", wintypes.DWORD),
		("dwExtraInfo", ctypes.c_size_t),
	)


class _UNION(ctypes.Union):
	_fields_ = (("ki", KEYBDINPUT), ("mi", MOUSEINPUT))


class INPUT(ctypes.Structure):
	_fields_ = (("type", wintypes.DWORD), ("u", _UNION))


# A private instance, so these argument types do not affect NVDA's own user32.
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
_user32.SendInput.restype = wintypes.UINT
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
_user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
_user32.GetAsyncKeyState.restype = ctypes.c_short


def foregroundWindow() -> int | None:
	hwnd: int | None = _user32.GetForegroundWindow()
	return hwnd


def activate(hwnd: int | None) -> None:
	_user32.SetForegroundWindow(hwnd)


def buildInputs(text: str) -> ctypes.Array[INPUT]:
	raw = text.encode("utf-16-le")
	units = [int.from_bytes(raw[i : i + 2], "little") for i in range(0, len(raw), 2)]
	inputs = (INPUT * (len(units) * 2))()
	for i, unit in enumerate(units):
		for j, flags in enumerate((KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)):
			event = inputs[i * 2 + j]
			event.type = INPUT_KEYBOARD
			event.u.ki = KEYBDINPUT(0, unit, flags, 0, 0)
	return inputs


def _send(text: str) -> bool:
	inputs = buildInputs(text)
	sent: int = _user32.SendInput(len(inputs), inputs, ctypes.sizeof(INPUT))
	return sent == len(inputs)


def insertWhenReady(
	hwnd: int | None,
	text: str,
	later: Callable[..., Any],
	onDone: Callable[[bool], None],
) -> None:
	"""Wait for the window to be in front and the keys released, then type.

	later(ms, function, *args) schedules a call. onDone(True or False) reports the result.
	A held Alt or Control would turn the characters into shortcuts, hence the wait.
	"""

	def poll(remaining: int) -> None:
		inFront = foregroundWindow() == hwnd
		held = any(_user32.GetAsyncKeyState(k) & 0x8000 for k in HELD_KEYS)
		if inFront and not held:
			later(SETTLE_MS, finish)
		elif remaining:
			later(POLL_MS, poll, remaining - 1)
		else:
			onDone(False)

	def finish() -> None:
		onDone(foregroundWindow() == hwnd and _send(text))

	poll(MAX_POLLS)
