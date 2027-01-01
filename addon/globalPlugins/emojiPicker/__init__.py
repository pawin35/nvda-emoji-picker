# Emoji Picker: an add-on for NVDA
# Copyright (C) 2026-2027 pawin35
# Released under the GNU General Public License, version 2. See COPYING.txt.

"""Emoji Picker: an accessible replacement for the Windows emoji panel."""

import os

import addonHandler
import globalPluginHandler
import globalVars
import gui
from gui.settingsDialogs import NVDASettingsDialog
from NVDAObjects import NVDAObject
from scriptHandler import script

try:
	addonHandler.initTranslation()
except addonHandler.AddonError:
	pass  # Running from the scratchpad: NVDA's own _() is used, so messages stay in English.

from . import dialog
from .data import State
from .descriptions import Store


class SearchField(NVDAObject):
	"""Stops NVDA from reading the search text after the arrow keys, which move through the results."""

	@script(gestures=("kb:downArrow", "kb:upArrow"))
	def script_moveInResults(self, gesture):
		gesture.send()


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	# Translators: the category of this add-on's commands in the Input Gestures dialog.
	scriptCategory = _("Emoji Picker")

	def __init__(self):
		super().__init__()
		self.picker = None
		if globalVars.appArgs.secure:
			return
		folder = os.path.join(globalVars.appArgs.configPath, "emojiPicker")
		self.picker = dialog.Controller(
			State(os.path.join(folder, "state.json")),
			Store(os.path.join(folder, "descriptions.json")),
		)
		dialog.EmojiPickerPanel.controller = self.picker
		NVDASettingsDialog.categoryClasses.append(dialog.EmojiPickerPanel)

	def terminate(self):
		if self.picker:
			NVDASettingsDialog.categoryClasses.remove(dialog.EmojiPickerPanel)
			self.picker.terminate()
		super().terminate()

	def chooseNVDAObjectOverlayClasses(self, obj, clsList):
		window = self.picker and self.picker.window
		if window and getattr(obj, "windowHandle", None) == window.search.GetHandle():
			clsList.insert(0, SearchField)

	@script(
		# Translators: describes the command that opens the picker.
		description=_("Opens the emoji picker"),
		# The second form is the same physical key while a Thai keyboard layout is active.
		gestures=("kb:windows+.", "kb:windows+ใ"),
	)
	def script_openPicker(self, gesture):
		if not self.picker or gui.message.isModalMessageBoxActive():
			gesture.send()
			return
		self.picker.open()
