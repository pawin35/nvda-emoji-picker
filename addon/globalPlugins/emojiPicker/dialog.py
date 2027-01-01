# Emoji Picker: an add-on for NVDA
# Copyright (C) 2026-2027 pawin35
# Released under the GNU General Public License, version 2. See COPYING.txt.

"""The picker window, its settings panel, and the controller that connects them to the data."""

import os
import threading
import time
import unicodedata
from functools import cached_property

import addonHandler
import api
import core
import gui
import ui
import wx
from gui import guiHelper
from gui.settingsDialogs import NVDASettingsDialog, SettingsPanel
from logHandler import log

from . import descriptions, insert
from .data import SECTIONS, TONES, Item, Library, State

try:
	addonHandler.initTranslation()
except addonHandler.AddonError:
	pass

RECENT = "recent"
FAVORITES = "favorites"
SEARCH_REPORT_MS = 500
DOUBLE_PRESS_SECONDS = 0.6

SECTION_NAMES = {
	# Translators: a section of the picker.
	"emoji": _("Emoji"),
	# Translators: a section of the picker: faces made of text characters.
	"kaomoji": _("Kaomoji"),
	# Translators: a section of the picker.
	"symbols": _("Symbols"),
}


class Controller:
	"""Owns the data and at most one open picker window."""

	def __init__(self, state: State, store: descriptions.Store):
		self.state = state
		self.store = store
		self.window: PickerDialog | None = None
		self.alive = True

	@cached_property
	def library(self) -> Library:
		"""Loaded when the picker first opens, so it does not slow NVDA's start."""
		return Library()

	def terminate(self):
		self.alive = False
		if self.window:
			self.window.Destroy()
			self.window = None

	def open(self):
		if self.window:
			self.window.Raise()
			return
		target = insert.foregroundWindow()
		assert gui.mainFrame  # NVDA creates it before loading add-ons
		gui.mainFrame.prePopup()
		self.window = PickerDialog(gui.mainFrame, self, target)
		self.window.Show()
		self.window.Raise()
		gui.mainFrame.postPopup()

	def insert(self, target: int | None, items: list[Item]) -> None:
		text = "".join(i.char for i in items)
		names = ", ".join(i.name for i in items)

		def done(ok: bool) -> None:
			if not self.alive:
				return
			if ok:
				# Translators: spoken after typing the chosen items.
				ui.message(_("Inserted {names}").format(names=names))
			elif api.copyToClip(text):
				# Translators: spoken when the text could not be typed into the original window.
				ui.message(_("Could not return to the window. Copied {names}").format(names=names))
			else:
				# Translators: spoken when an item could be neither typed nor copied.
				ui.message(_("Could not insert or copy"))

		self.state.used(items, self.library)
		insert.insertWhenReady(target, text, core.callLater, done)

	# Descriptions

	def fallbackDescription(self, item: Item) -> str:
		if item.section != "emoji":
			parts = [unicodedata.name(c, f"U+{ord(c):04X}").lower() for c in item.char if not c.isspace()]
			if len(item.char) == 1:
				parts.append(f"U+{ord(item.char):04X}")
			return f"{item.name}. {item.category}. " + ", ".join(parts)
		# Translators: the description of an emoji when no written description is available.
		return _("{name}. Keywords: {keywords}. Category: {category}").format(
			name=item.name,
			keywords=", ".join(item.keywords),
			category=item.category,
		)

	def describe(self, item: Item) -> None:
		if item.section != "emoji":
			ui.message(self.fallbackDescription(item))
			return
		base = item.base or item
		saved = self.store.get(base.char)
		if saved:
			ui.message(saved)
			return
		# Translators: spoken while a description is being fetched.
		ui.message(_("Looking up"))
		threading.Thread(target=self._lookUp, args=(item, base.char), daemon=True).start()

	def _lookUp(self, item: Item, char: str) -> None:
		try:
			text = descriptions.fetch(char)
			# Nothing found is not saved: the page may appear later, or the site's layout may have changed.
			if text:
				self.store.put(char, text)
		except descriptions.NETWORK_ERRORS:
			log.debugWarning("Emoji description lookup failed", exc_info=True)
			text = ""
		wx.CallAfter(self._reportLookUp, item, text)

	def _reportLookUp(self, item: Item, text: str) -> None:
		# Stay silent if the user has closed the picker or moved to another item.
		if self.alive and self.window and self.window.current() is item:
			ui.message(text or self.fallbackDescription(item))


class ItemList(wx.ListCtrl):
	"""A virtual list: Windows asks for rows as needed.

	Filling a normal list box with 2,000 rows took most of a second and sent NVDA an event per row.
	"""

	def __init__(self, parent, **kwargs):
		style = wx.LC_REPORT | wx.LC_VIRTUAL | wx.LC_SINGLE_SEL | wx.LC_NO_HEADER
		super().__init__(parent, style=style, **kwargs)
		self.labels: list[str] = []
		self.InsertColumn(0, "")
		self.Bind(wx.EVT_SIZE, self.onSize)

	def onSize(self, event):
		self.SetColumnWidth(0, self.GetClientSize().width)
		event.Skip()

	def OnGetItemText(self, item: int, column: int) -> str:
		return self.labels[item] if item < len(self.labels) else ""

	def fill(self, labels: list[str]) -> None:
		self.labels = labels
		self.SetItemCount(len(labels))
		self.Refresh()

	def GetSelection(self) -> int:
		row: int = self.GetFocusedItem()
		return row

	def SetSelection(self, row: int) -> None:
		self.Select(row)
		self.Focus(row)


class PickerDialog(wx.Dialog):
	def __init__(self, parent: wx.Window, controller: Controller, target: int | None):
		super().__init__(parent, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
		self.controller = controller
		self.library = controller.library
		self.state = controller.state
		self.target = target
		self.section = "emoji"
		self.category = RECENT
		self.shown: list[Item] = []
		self.queue: list[Item] = []
		# (items, selected index) while variants are listed
		self.beforeVariants: tuple[list[Item], int] | None = None
		self.lastDescribed: tuple[Item | None, float] = (None, 0.0)
		self.sameRow = False

		mainSizer = wx.BoxSizer(wx.VERTICAL)
		helper = guiHelper.BoxSizerHelper(self, orientation=wx.VERTICAL)
		self.itemList = helper.addLabeledControl(
			# Translators: label of the list of emoji, kaomoji or symbols.
			_("&Items"),
			ItemList,
			size=self.FromDIP(wx.Size(420, 260)),
		)
		# Translators: label of the list of categories.
		self.categoryList = helper.addLabeledControl(_("Cate&gories"), wx.ListBox, style=wx.LB_SINGLE)
		buttons = guiHelper.ButtonHelper(wx.HORIZONTAL)
		# Translators: a button in the picker.
		buttons.addButton(self, label=_("I&nsert")).Bind(wx.EVT_BUTTON, lambda e: self.insertCurrent())
		# Translators: a button in the picker.
		buttons.addButton(self, label=_("&Copy")).Bind(wx.EVT_BUTTON, lambda e: self.copyCurrent())
		# Translators: a button in the picker.
		buttons.addButton(self, label=_("Se&ttings...")).Bind(wx.EVT_BUTTON, self.onSettings)
		# Translators: a button in the picker.
		buttons.addButton(self, id=wx.ID_CLOSE, label=_("C&lose")).Bind(wx.EVT_BUTTON, lambda e: self.Close())
		helper.addItem(buttons)
		# Translators: label of the search field.
		self.search = helper.addLabeledControl(_("&Search"), wx.TextCtrl)
		mainSizer.Add(
			helper.sizer,
			border=guiHelper.BORDER_FOR_DIALOGS,
			flag=wx.ALL | wx.EXPAND,
			proportion=1,
		)
		self.SetSizerAndFit(mainSizer)

		self.searchTimer = wx.Timer(self)
		self.Bind(wx.EVT_TIMER, lambda e: self.reportResults(), self.searchTimer)
		self.Bind(wx.EVT_CHAR_HOOK, self.onKey)
		self.Bind(wx.EVT_CLOSE, self.onClose)
		self.itemList.Bind(wx.EVT_CHAR, self.onListChar)
		self.itemList.Bind(wx.EVT_LEFT_DCLICK, lambda e: self.insertCurrent())
		self.categoryList.Bind(wx.EVT_LISTBOX, self.onCategory)
		self.search.Bind(wx.EVT_TEXT, self.onSearch)

		self.loadSection("emoji")
		self.CentreOnScreen()
		self.itemList.SetFocus()

	# Contents

	def current(self) -> Item | None:
		index = self.itemList.GetSelection()
		return self.shown[index] if 0 <= index < len(self.shown) else None

	def label(self, item: Item) -> str:
		if len(item.family) > 1 and self.beforeVariants is None:
			# Translators: a list row for an emoji that also comes in other skin tones.
			return _("{name}, has variants").format(name=item.name)
		return item.name

	def show(self, items: list[Item], index: int = 0) -> None:
		# NVDA ignores focus staying on the same row, even when the row now holds another item.
		self.sameRow = self.FindFocus() is self.itemList and self.itemList.GetSelection() == index
		self.shown = items
		self.itemList.fill([self.label(i) for i in items])
		if items:
			self.itemList.SetSelection(index)

	def speakSameRow(self):
		"""Call after show() and any message about it; speaks the item only if NVDA will not."""
		item = self.current()
		if self.sameRow and item:
			ui.message(self.label(item))

	def loadSection(self, section: str) -> None:
		self.section = section
		# Translators: the title of the picker. {section} is Emoji, Kaomoji or Symbols.
		self.SetTitle(_("Emoji Picker: {section}").format(section=SECTION_NAMES[section]))
		self.categories = [RECENT, FAVORITES] + self.library.categories(section)
		self.categoryList.Set([self.categoryName(c) for c in self.categories])
		hasRecent = self.state.resolve(self.state.recent, section, self.library)
		self.loadCategory(RECENT if hasRecent else self.categories[2])

	def categoryName(self, category: str) -> str:
		if category == RECENT:
			# Translators: the category of recently used items.
			return _("Recent")
		if category == FAVORITES:
			# Translators: the category of favorite items.
			return _("Favorites")
		return category

	def loadCategory(self, category: str) -> None:
		self.searchTimer.Stop()
		self.search.ChangeValue("")  # does not send EVT_TEXT
		self.beforeVariants = None
		self.category = category
		self.categoryList.SetSelection(self.categories.index(category))
		if category == RECENT:
			recent = self.state.resolve(self.state.recent, self.section, self.library)
			# Everything else follows, so the arrows always have somewhere to go.
			rest = [i for i in self.toned(self.library.items[self.section]) if i not in recent]
			self.show(recent + rest)
		elif category == FAVORITES:
			self.show(self.state.resolve(self.state.favorites, self.section, self.library))
		else:
			self.show(self.toned(self.library.inCategory(self.section, category)))

	def toned(self, items: list[Item]) -> list[Item]:
		return [i.toned(self.state.tone) for i in items]

	def reportCategory(self):
		if self.category == RECENT:
			# Translators: spoken on moving to the recent items, which all other items follow.
			ui.message(_("Recent, then all others"))
			return
		ui.message(
			# Translators: spoken after changing category, for example "Favorites, 3 items".
			ngettext("{category}, {count} item", "{category}, {count} items", len(self.shown)).format(
				category=self.categoryName(self.category),
				count=len(self.shown),
			),
		)

	# Search

	def onSearch(self, event):
		self.beforeVariants = None
		text = self.search.GetValue()
		if text.strip():
			self.show(self.toned(self.library.search(self.section, text)))
			self.searchTimer.StartOnce(SEARCH_REPORT_MS)
		else:
			self.loadCategory(self.category)

	def reportResults(self):
		if not self.shown:
			# Translators: spoken when a search finds nothing.
			ui.message(_("No results"))
			return
		count = len(self.shown)
		ui.message(
			# Translators: spoken after searching. {name} is the first result.
			ngettext("{count} result. {name}", "{count} results. {name}", count).format(
				count=count,
				name=self.label(self.shown[0]),
			),
		)

	def enterResults(self, step: int) -> None:
		"""Moves from the search field into the results list."""
		if not self.shown:
			self.reportResults()
			return
		if self.searchTimer.IsRunning():
			# The first result has not been spoken yet, so stop there instead of skipping it.
			self.searchTimer.Stop()
			step = 0
		index = min(max(self.itemList.GetSelection() + step, 0), len(self.shown) - 1)
		self.itemList.SetSelection(index)
		self.itemList.SetFocus()  # NVDA speaks the selected item

	def onListChar(self, event):
		"""Typing in the list continues in the search field."""
		key = event.GetUnicodeKey()
		text = self.search.GetValue()
		if event.GetKeyCode() == wx.WXK_BACK:
			text = text[:-1]
		elif key > wx.WXK_SPACE and key != wx.WXK_DELETE and not event.HasModifiers():
			text += chr(key)
		elif key == wx.WXK_SPACE and text:
			text += " "
		else:
			event.Skip()
			return
		self.search.SetFocus()
		self.search.SetValue(text)
		self.search.SetInsertionPointEnd()

	# Actions

	def insertCurrent(self):
		item = self.current()
		items = self.queue + ([item] if item else [])
		if items:
			self.insertItems(items)
		else:
			self.reportNothing()

	def insertItems(self, items: list[Item]) -> None:
		# Hand the foreground back while this window still owns it; Windows always allows that.
		insert.activate(self.target)
		self.Close()
		self.controller.insert(self.target, items)

	def reportNothing(self):
		# Translators: spoken when a command needs an item but none is selected.
		ui.message(_("Nothing selected"))

	def queueCurrent(self):
		item = self.current()
		if not item:
			self.reportNothing()
			return
		self.queue.append(item)
		# Translators: spoken after adding an item to those that Enter will insert together.
		ui.message(_("Added {name}, {count} waiting").format(name=item.name, count=len(self.queue)))

	def copyCurrent(self):
		item = self.current()
		if not item:
			self.reportNothing()
		elif api.copyToClip(item.char):
			self.state.used([item], self.library)
			# Translators: spoken after copying an item.
			ui.message(_("Copied {name}").format(name=item.name))
		else:
			# Translators: spoken when copying fails.
			ui.message(_("Could not copy"))

	def toggleFavorite(self):
		item = self.current()
		if not item:
			self.reportNothing()
			return
		if self.state.toggleFavorite(item):
			# Translators: spoken after adding a favorite.
			message = _("Added {name} to favorites")
		else:
			# Translators: spoken after removing a favorite.
			message = _("Removed {name} from favorites")
		ui.message(message.format(name=item.name))
		if self.category == FAVORITES and not self.search.GetValue() and self.beforeVariants is None:
			index = self.itemList.GetSelection()
			items = self.state.resolve(self.state.favorites, self.section, self.library)
			self.show(items, min(index, len(items) - 1))
			self.speakSameRow()

	def insertFavorite(self, number: int) -> None:
		favorites = self.state.resolve(self.state.favorites, self.section, self.library)
		if number <= len(favorites):
			self.insertItems(self.queue + [favorites[number - 1]])
		else:
			# Translators: spoken when Alt and a number is pressed without that many favorites.
			ui.message(_("No favorite {number}").format(number=number))

	def openVariants(self):
		item = self.current()
		if self.beforeVariants is not None or not item:
			return
		if len(item.family) == 1:
			# Translators: spoken when an emoji has no other skin tones.
			ui.message(_("No variants"))
			return
		self.beforeVariants = (self.shown, self.itemList.GetSelection())
		# Translators: spoken when listing the skin tones of an emoji.
		ui.message(_("{count} variants").format(count=len(item.family)))
		self.show(item.family, item.family.index(item))
		self.speakSameRow()

	def closeVariants(self):
		if self.beforeVariants is None:
			return
		items, index = self.beforeVariants
		self.beforeVariants = None
		self.show(items, index)
		self.speakSameRow()

	def describeCurrent(self):
		item = self.current()
		if not item:
			self.reportNothing()
			return
		previous, when = self.lastDescribed
		now = time.monotonic()
		self.lastDescribed = (item, now)
		if previous is item and now - when < DOUBLE_PRESS_SECONDS and item.section == "emoji":
			os.startfile(descriptions.pageUrl((item.base or item).char))
		else:
			self.controller.describe(item)

	# Events

	def onKey(self, event):
		if not self.handleKey(event):
			event.Skip()

	def handleKey(self, event: wx.KeyEvent) -> bool:
		"""Returns True if the key was used."""
		key = event.GetKeyCode()
		modifiers = event.GetModifiers()
		focus = self.FindFocus()
		inList = focus is self.itemList
		inSearch = focus is self.search
		if key == wx.WXK_ESCAPE and not modifiers:
			if self.beforeVariants is not None:
				self.closeVariants()
			else:
				self.Close()
		elif key == wx.WXK_F1 and not modifiers:
			self.describeCurrent()
		elif key in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER) and not isinstance(focus, wx.Button):
			if modifiers == wx.MOD_SHIFT:
				self.queueCurrent()
			elif not modifiers:
				self.insertCurrent()
			else:
				return False
		elif key == wx.WXK_TAB and modifiers in (wx.MOD_CONTROL, wx.MOD_CONTROL | wx.MOD_SHIFT):
			step = -1 if event.ShiftDown() else 1
			index = (self.categories.index(self.category) + step) % len(self.categories)
			self.loadCategory(self.categories[index])
			self.reportCategory()
			self.speakSameRow()
			self.itemList.SetFocus()
		elif modifiers == wx.MOD_CONTROL and ord("1") <= key < ord("1") + len(SECTIONS):
			self.loadSection(SECTIONS[key - ord("1")])
			ui.message(SECTION_NAMES[self.section])
			self.reportCategory()
			self.speakSameRow()
			self.itemList.SetFocus()
		elif modifiers == wx.MOD_ALT and ord("1") <= key <= ord("9"):
			self.insertFavorite(key - ord("0"))
		elif modifiers == wx.MOD_CONTROL and key == ord("D"):
			self.toggleFavorite()
		elif modifiers == wx.MOD_CONTROL and key == ord("C"):
			if inSearch and self.search.GetStringSelection():
				return False
			self.copyCurrent()
		elif inSearch and not modifiers and key in (wx.WXK_DOWN, wx.WXK_UP):
			self.enterResults(1 if key == wx.WXK_DOWN else -1)
		elif inList and not modifiers and key == wx.WXK_RIGHT:
			self.openVariants()
		elif inList and not modifiers and key == wx.WXK_LEFT:
			if self.beforeVariants is not None:
				self.closeVariants()
		else:
			return False
		return True

	def onCategory(self, event):
		self.loadCategory(self.categories[self.categoryList.GetSelection()])

	def onSettings(self, event):
		self.Close()
		assert gui.mainFrame  # NVDA creates it before loading add-ons
		wx.CallAfter(gui.mainFrame.popupSettingsDialog, NVDASettingsDialog, EmojiPickerPanel)

	def onClose(self, event):
		self.searchTimer.Stop()
		self.controller.window = None
		self.Destroy()


class EmojiPickerPanel(SettingsPanel):
	# Translators: the name of this add-on's category in NVDA's settings.
	title = _("Emoji Picker")
	controller: Controller  # set by the global plugin

	def makeSettings(self, sizer):
		# NVDA's own panels pass themselves too, but its type notes say only a dialog.
		helper = guiHelper.BoxSizerHelper(self, sizer=sizer)  # ty: ignore[invalid-argument-type]
		self.tone = helper.addLabeledControl(
			# Translators: label of a setting.
			_("Default skin &tone:"),
			wx.Choice,
			# Translators: the default skin tone setting that uses plain yellow emoji.
			choices=[_("standard yellow")] + list(TONES),
		)
		tone = self.controller.state.tone
		self.tone.SetSelection(0 if tone is None else tone + 1)
		# Translators: a button in the settings.
		clear = helper.addItem(wx.Button(self, label=_("&Clear recent items")))
		clear.Bind(wx.EVT_BUTTON, self.onClear)

	def onClear(self, event):
		self.controller.state.recent.clear()
		self.controller.state.save()
		# Translators: spoken after clearing recent items.
		ui.message(_("Recent items cleared"))

	def onSave(self):
		index = self.tone.GetSelection()
		self.controller.state.tone = index - 1 if index else None
		self.controller.state.save()
