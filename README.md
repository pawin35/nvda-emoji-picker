# Emoji Picker for NVDA

Press Windows+period for an accessible window of emoji, kaomoji and symbols, with predictable search, favorites, skin tones and spoken descriptions. It replaces the Windows emoji panel. Needs NVDA 2026.3 or later.

All keys and settings are in the [user guide](addon/doc/en/readme.html).

## Development

- `python test_data.py` runs the checks. They need neither NVDA nor a network.
- `python build.py package` creates the `.nvda-addon` file.
- `python build.py data` rebuilds the emoji and symbol lists from Unicode data.

## Licence

GNU General Public License, version 2: see [COPYING.txt](COPYING.txt). Emoji names and keywords come from Unicode data, under the [Unicode License](addon/globalPlugins/emojiPicker/data/UNICODE-LICENSE.txt). Emojipedia descriptions are not included; they are looked up one at a time when asked for.
