"""Usage: python build.py data     regenerate emoji.json and symbols.json from Unicode data
          python build.py package  create the .nvda-addon file"""

import json
import os
import re
import sys
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(ROOT, ".cache")
DATA = os.path.join(ROOT, "addon", "globalPlugins", "emojiPicker", "data")
CLDR = "https://raw.githubusercontent.com/unicode-org/cldr/main/common/"
SOURCES = {
	"emoji-test.txt": "https://unicode.org/Public/emoji/latest/emoji-test.txt",
	"en.xml": CLDR + "annotations/en.xml",
	"enD.xml": CLDR + "annotationsDerived/en.xml",
	"LICENSE.txt": "https://www.unicode.org/license.txt",
}
# Category: inclusive code point ranges.
SYMBOLS = {
	"Punctuation": ["00A1-00A1", "00A7-00A7", "00AB-00AB", "00B6-00B7", "00BB-00BB", "00BF-00BF", "2010-2027", "2030-205E", "3001-3003", "3008-3011"],
	"Currency": ["0024-0024", "00A2-00A5", "0E3F-0E3F", "20A0-20C1"],
	"Math": ["002B-002B", "003C-003E", "00AC-00AC", "00B0-00B1", "00D7-00D7", "00F7-00F7", "2200-22FF", "27C0-27EF", "2A00-2A3F"],
	"Arrows": ["2190-21FF", "27F0-27FF", "2900-297F"],
	"Fractions, superscripts and subscripts": ["00B2-00B3", "00B9-00B9", "00BC-00BE", "2070-209C", "2150-218B"],
	"Letter-like": ["00A9-00AA", "00AE-00AE", "00B5-00B5", "00BA-00BA", "2100-214F"],
	"Accented letters": ["00C0-00D6", "00D8-00F6", "00F8-017F", "0218-021B", "1E00-1EFF"],
	"Greek letters": ["0370-03FF"],
	"Shapes and stars": ["25A0-25FF", "2600-26FF", "2700-27BF", "2B00-2BFF"],
	"Lines and blocks": ["2500-259F"],
	"Circled numbers and letters": ["2460-24FF"],
	"Technical and keys": ["2300-23FF", "2400-2426"],
}


def sources():
	os.makedirs(CACHE, exist_ok=True)
	for name, url in SOURCES.items():
		path = os.path.join(CACHE, name)
		if not os.path.exists(path):
			urllib.request.urlretrieve(url, path)


def annotations():
	names, keywords = {}, {}
	for file in ("en.xml", "enD.xml"):
		for a in ET.parse(os.path.join(CACHE, file)).iter("annotation"):
			char = a.get("cp").replace("\ufe0f", "")
			if a.get("type") == "tts":
				names[char] = a.text
			else:
				keywords[char] = [k.strip() for k in a.text.split("|")]
	return names, keywords


def writeRows(name, rows):
	with open(os.path.join(DATA, name), "w", encoding="utf-8", newline="\n") as f:
		f.write("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n")
	print(name, len(rows))


def buildEmoji(keywords):
	bases, toned, group = {}, [], None
	with open(os.path.join(CACHE, "emoji-test.txt"), encoding="utf-8") as f:
		for line in f:
			if line.startswith("# group:"):
				group = line.split(":", 1)[1].strip()
			match = re.match(r"([0-9A-F ]+?)\s*; fully-qualified\s*# \S+ E[\d.]+ (.+)", line)
			if not match:
				continue
			char = "".join(chr(int(c, 16)) for c in match[1].split())
			name = match[2].strip()
			if re.search("[\U0001f3fb-\U0001f3ff]", char):
				# "woman: dark skin tone, red hair" belongs to "woman: red hair".
				head, _colon, tail = name.partition(": ")
				rest = [p for p in tail.split(", ") if not p.endswith("skin tone")]
				if rest == ["person", "person"]:  # toned neutral couples; the base is just "kiss"
					rest = []
				toned.append((head + (": " + ", ".join(rest) if rest else ""), char, name))
			else:
				bases[name] = [char, name, keywords.get(char.replace("\ufe0f", ""), []), group, []]
	orphans = [t for t in toned if t[0] not in bases]
	assert not orphans, orphans[:5]
	for base, char, name in toned:
		bases[base][4].append([char, name])
	writeRows("emoji.json", bases.values())
	print("variants", len(toned))
	return {row[0].replace("\ufe0f", "") for row in bases.values()}


def buildSymbols(names, keywords, emoji):
	rows = []
	for category, ranges in SYMBOLS.items():
		for r in ranges:
			start, end = (int(x, 16) for x in r.split("-"))
			for char in map(chr, range(start, end + 1)):
				official = unicodedata.name(char, "").lower()
				if not official or char in emoji or unicodedata.category(char)[0] in "CZM":
					continue
				name = names.get(char, official)
				extra = keywords.get(char, []) + ([official] if official != name else [])
				rows.append([char, name, extra, category])
	assert len({r[0] for r in rows}) == len(rows), "duplicate symbol"
	writeRows("symbols.json", rows)


def package():
	addon = os.path.join(ROOT, "addon")
	with open(os.path.join(addon, "manifest.ini"), encoding="utf-8") as f:
		version = re.search(r"^version = (\S+)", f.read(), re.M)[1]
	target = os.path.join(ROOT, f"emojiPicker-{version}.nvda-addon")
	with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
		for folder, dirs, files in os.walk(addon):
			dirs[:] = [d for d in dirs if d != "__pycache__"]
			for name in files:
				path = os.path.join(folder, name)
				z.write(path, os.path.relpath(path, addon))
	print(target)


if __name__ == "__main__":
	if sys.argv[1:] == ["data"]:
		sources()
		cldrNames, cldrKeywords = annotations()
		buildSymbols(cldrNames, cldrKeywords, buildEmoji(cldrKeywords))
		with open(os.path.join(CACHE, "LICENSE.txt"), encoding="utf-8") as src:
			with open(os.path.join(DATA, "UNICODE-LICENSE.txt"), "w", encoding="utf-8") as dst:
				dst.write(src.read())
	elif sys.argv[1:] == ["package"]:
		package()
	else:
		sys.exit(__doc__)
