"""Run: python tests/test_data.py   (no NVDA, network or typing involved)"""

import ctypes
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Load the submodules without running the package's __init__, which needs NVDA.
package = types.ModuleType("emojiPicker")
package.__path__ = [os.path.join(ROOT, "addon", "globalPlugins", "emojiPicker")]
sys.modules["emojiPicker"] = package
from emojiPicker import data, descriptions, insert  # noqa: E402

lib = data.Library()

# Search
found = lib.search("emoji", "smi")
assert found[0].name.startswith("smiling face")
assert all(any(w.startswith("smi") for w in i._name + i._keys) for i in found)
inName = [any(w.startswith("smi") for w in i._name) for i in found]
assert inName == sorted(inName, reverse=True), "keyword matches must come after name matches"
assert lib.search("emoji", "smiling face")[0].name == "smiling face"
assert lib.search("emoji", "SMILING  Sunglasses")[0].name == "smiling face with sunglasses"
assert lib.search("emoji", "pinata")[0].name == "piñata"
assert lib.search("symbols", "€")[0].name == "euro"
assert lib.search("emoji", "zzzz") == lib.search("emoji", "  ") == []

# Variants
wave = lib.byChar["👋"]
assert len(wave.family) == 6 and wave.variants[0].family[0] is wave
assert wave.toned(4).name == "waving hand: dark skin tone" and wave.toned(None) is wave
assert all(i.toned(t) is not i for i in lib.items["emoji"] if i.variants for t in range(5))

# Saved state
with tempfile.TemporaryDirectory() as folder:
	path = os.path.join(folder, "sub", "state.json")
	state = data.State(path)
	family = lib.byChar["👨‍👩‍👧"]
	state.used([wave, family, wave], lib)
	assert state.toggleFavorite(wave) and state.toggleFavorite(family)
	state.used(lib.items["symbols"][:80], lib)
	state = data.State(path)
	assert state.resolve(state.recent, "emoji", lib) == [wave, family]
	assert len(state.resolve(state.recent, "symbols", lib)) == data.MAX_RECENT
	assert not state.toggleFavorite(wave) and state.favorites == [family.char]
	with open(path, "w") as f:
		f.write("{broken")
	assert data.State(path).recent == [] and os.path.exists(path + ".damaged")

	# A failed save is logged, not raised: here a file stands where the folder should be
	data.log.disabled = True
	blocked = data.State(os.path.join(folder, "other.json"))
	blocked.path = os.path.join(path, "state.json")
	blocked.used([wave], lib)
	assert blocked.recent == [wave.char]

	# Saved descriptions
	store = descriptions.Store(os.path.join(folder, "d.json"))
	assert store.get(wave.char) is None
	store.put(wave.char, "A hand.")
	assert descriptions.Store(store.path).get(wave.char) == "A hand."

# Page parsing
page = '<div class="HtmlContent_html-content-container__x" data-size="default"><p>A <a href="/">big</a>&nbsp;smile.</p>\n<p>More</p>'
assert descriptions.parse(page) == "A big smile." and descriptions.parse("<p>other</p>") == ""

# Typing: every UTF-16 unit pressed and released, in order
assert ctypes.sizeof(insert.INPUT) == (40 if sys.maxsize > 2**32 else 28)
for text in ("é", "👋🏿", "👨‍👩‍👧", "¯\\_(ツ)_/¯"):
	events = insert.buildInputs(text)
	units = b"".join(e.u.ki.wScan.to_bytes(2, "little") for e in events[::2])
	assert units.decode("utf-16-le") == text
	assert [e.u.ki.dwFlags for e in events[:2]] == [4, 6]

print("all checks passed")
