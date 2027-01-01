# Emoji Picker: an add-on for NVDA
# Copyright (C) 2026-2027 pawin35
# Released under the GNU General Public License, version 2. See COPYING.txt.

"""Emojipedia descriptions, saved on this computer. Must not import NVDA modules (see tests/test_data.py).

The add-on file contains none of this text. It is fetched only when the user asks for it.
"""

import html
import http.client
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

from .data import readJson, writeJson

SITE = "https://emojipedia.org/"
USER_AGENT = "NVDA-EmojiPicker/1.0"
NETWORK_ERRORS = (OSError, http.client.HTTPException)


def pageUrl(char: str) -> str:
	return SITE + urllib.parse.quote(char)


def parse(page: str) -> str:
	"""The opening paragraph of an emoji page, or "" if there is none."""
	match = re.search(r'<div class="HtmlContent_html-content-container[^>]*>\s*<p>(.*?)</p>', page, re.S)
	if not match:
		return ""
	text = html.unescape(re.sub(r"<[^>]+>", "", match[1]))
	return " ".join(text.split())


def fetch(char: str) -> str:
	"""The description, or "" if the site has none."""
	request = urllib.request.Request(pageUrl(char), headers={"User-Agent": USER_AGENT})
	try:
		with urllib.request.urlopen(request, timeout=15) as response:
			return parse(response.read().decode("utf-8", "replace"))
	except urllib.error.HTTPError as e:
		if e.code == 404:
			return ""
		raise


class Store:
	def __init__(self, path: str):
		self.path = path
		self._lock = threading.Lock()
		self._texts: dict[str, str] = readJson(path)

	def get(self, char: str) -> str | None:
		"""The saved text, or None."""
		return self._texts.get(char)

	def put(self, char: str, text: str) -> None:
		with self._lock:
			self._texts[char] = text
			writeJson(self.path, self._texts)
