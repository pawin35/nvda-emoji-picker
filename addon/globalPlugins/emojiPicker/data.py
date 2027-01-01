# Emoji Picker: an add-on for NVDA
# Copyright (C) 2026-2027 pawin35
# Released under the GNU General Public License, version 2. See COPYING.txt.

"""Items, search and saved state. Must not import NVDA modules, so tests/test_data.py can run it alone."""

import json
import logging
import os
import re
import unicodedata
from typing import Any

SECTIONS = ("emoji", "kaomoji", "symbols")
TONES = (
	"light skin tone",
	"medium-light skin tone",
	"medium skin tone",
	"medium-dark skin tone",
	"dark skin tone",
)
MAX_RECENT = 50
log = logging.getLogger("nvda")  # NVDA's own log, without importing NVDA


def words(text: str) -> list[str]:
	"""Lower-case words without accents, so "pinata" finds "piñata"."""
	text = unicodedata.normalize("NFKD", text.lower())
	text = "".join(c for c in text if not unicodedata.combining(c))
	found: list[str] = re.findall(r"[^\W_]+", text)
	return found


class Item:
	__slots__ = ("char", "name", "keywords", "category", "section", "base", "variants", "_name", "_keys")

	def __init__(
		self,
		char: str,
		name: str,
		keywords: list[str],
		category: str,
		section: str,
		base: "Item | None" = None,
	):
		self.char = char
		self.name = name
		self.keywords = keywords
		self.category = category
		self.section = section
		self.base = base
		self.variants: list[Item] = []
		self._name = words(name)
		self._keys = [w for k in keywords for w in words(k)]

	@property
	def family(self) -> "list[Item]":
		"""The item itself followed by its variants, whichever member this is."""
		base = self.base or self
		return [base] + base.variants

	def toned(self, tone: int | None) -> "Item":
		"""This item in the default skin tone (an index into TONES, or None)."""
		if tone is None:
			return self
		for v in self.variants:
			# Exactly one tone in the name; mixed-tone couples have two.
			if v.name.count("skin tone") == 1 and TONES[tone] in re.split("[:,] ", v.name):
				return v
		return self

	def rank(self, query: list[str], queryText: str) -> int | None:
		"""0 exact name, 1 name starts with it, 2 words in the name, 3 keywords, None no match."""
		name = " ".join(self._name)
		if name == queryText:
			return 0
		if name.startswith(queryText):
			return 1
		if all(any(w.startswith(q) for w in self._name) for q in query):
			return 2
		if all(any(w.startswith(q) for w in self._name + self._keys) for q in query):
			return 3
		return None


class Library:
	def __init__(self, folder: str | None = None):
		folder = folder or os.path.join(os.path.dirname(__file__), "data")
		self.items: dict[str, list[Item]] = {}
		self.byChar: dict[str, Item] = {}
		for section in SECTIONS:
			with open(os.path.join(folder, section + ".json"), encoding="utf-8") as f:
				rows = json.load(f)
			self.items[section] = []
			for char, name, keywords, category, *variants in rows:
				item = Item(char, name, keywords, category, section)
				self.items[section].append(item)
				self.byChar.setdefault(char, item)
				for vChar, vName in variants[0] if variants else ():
					variant = Item(vChar, vName, keywords, category, section, base=item)
					item.variants.append(variant)
					self.byChar.setdefault(vChar, variant)

	def categories(self, section: str) -> list[str]:
		return list(dict.fromkeys(i.category for i in self.items[section]))

	def inCategory(self, section: str, category: str) -> list[Item]:
		return [i for i in self.items[section] if i.category == category]

	def search(self, section: str, text: str) -> list[Item]:
		literal = [i for i in self.items[section] if i.char == text.strip()]
		query = words(text)
		if not query:
			return literal
		queryText = " ".join(query)
		found: list[tuple[int, Item]] = []
		for item in self.items[section]:
			rank = item.rank(query, queryText)
			if rank is not None and item not in literal:
				found.append((rank, item))
		found.sort(key=lambda pair: pair[0])  # stable, so ties keep Unicode order
		return literal + [item for _rank, item in found]


def writeJson(path: str, value: dict[str, Any]) -> None:
	"""Write to a temporary file and swap it in, so a crash cannot truncate the old one.

	A failure (full disk, locked file) is logged, so that it cannot stop an emoji from being inserted.
	"""
	temp = path + ".tmp"
	try:
		os.makedirs(os.path.dirname(path), exist_ok=True)
		with open(temp, "w", encoding="utf-8") as f:
			json.dump(value, f, ensure_ascii=False)
		os.replace(temp, path)
	except OSError:
		log.error(f"Emoji Picker could not save {path}", exc_info=True)


def readJson(path: str) -> dict[str, Any]:
	"""The saved dictionary, or an empty one. A damaged file is kept aside, not overwritten."""
	try:
		with open(path, encoding="utf-8") as f:
			value = json.load(f)
		if isinstance(value, dict):
			return value
	except FileNotFoundError:
		return {}
	except ValueError:
		pass
	os.replace(path, path + ".damaged")
	return {}


class State:
	"""Recent items, favorites and the default skin tone."""

	def __init__(self, path: str):
		self.path = path
		saved = readJson(path)
		self.recent: list[str] = [c for c in saved.get("recent", []) if isinstance(c, str)]
		self.favorites: list[str] = [c for c in saved.get("favorites", []) if isinstance(c, str)]
		tone = saved.get("tone")
		self.tone: int | None = tone if tone in range(len(TONES)) else None

	def save(self) -> None:
		writeJson(self.path, {"recent": self.recent, "favorites": self.favorites, "tone": self.tone})

	def used(self, items: list[Item], library: Library) -> None:
		for item in items:
			if item.char in self.recent:
				self.recent.remove(item.char)
			self.recent.insert(0, item.char)
		# The limit applies per section, so emoji cannot push out recent symbols.
		counts = dict.fromkeys(SECTIONS, 0)
		kept = []
		for char in self.recent:
			known = library.byChar.get(char)
			if known and counts[known.section] < MAX_RECENT:
				counts[known.section] += 1
				kept.append(char)
		self.recent = kept
		self.save()

	def toggleFavorite(self, item: Item) -> bool:
		"""Returns True if the item is now a favorite."""
		added = item.char not in self.favorites
		if added:
			self.favorites.append(item.char)
		else:
			self.favorites.remove(item.char)
		self.save()
		return added

	def resolve(self, chars: list[str], section: str, library: Library) -> list[Item]:
		found = (library.byChar.get(c) for c in chars)
		return [i for i in found if i and i.section == section]
