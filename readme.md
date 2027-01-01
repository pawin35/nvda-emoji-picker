# Emoji Picker

An NVDA add-on that replaces the Windows emoji panel with an accessible window for emoji, kaomoji (faces made of text) and symbols.

It needs NVDA 2026.3 or later.

## Installing

1. Download the `.nvda-addon` file from the [latest release](https://github.com/pawin35/nvda-emoji-picker/releases/latest).
2. Open the file. NVDA asks whether to install it, then restarts.

## Getting started

1. In any text field, press Windows+period.
2. Type part of a name in English, such as "smi".
3. Press Down or Up arrow to move through the results.
4. Press Enter to insert the one you want.

Windows+semicolon still opens the Windows panel. To use another key for the picker, go to NVDA's Input Gestures dialog and look under Emoji Picker.

## Finding something

- Before you search, the list starts with your recent items, followed by all the others.
- Each word you type must match the start of a word in an item's name or keywords. Name matches come first.
- A search covers the whole section you are in: emoji, kaomoji or symbols. The selected category makes no difference.
- To change the search from the results list, keep typing or press Backspace.

## Keys in the picker

### Choosing

- Enter: insert the item and close.
- Shift+Enter: set the item aside and stay open. The next Enter inserts everything you set aside, then the current item.
- Control+C: copy the item.
- Right arrow: show the emoji's skin tones. Left arrow goes back.
- F1: hear a description. Press F1 twice quickly to open the emoji's web page.
- Escape: leave the skin tones, or close the picker. Closing forgets the items you set aside.

### Moving around

- Control+1: emoji.
- Control+2: kaomoji.
- Control+3: symbols.
- Control+Tab: next category. Add Shift for the previous one.

### Favorites

- Control+D: add the item to your favorites, or remove it.
- Alt+1 to Alt+9: insert one of the first nine favorites of the current section.

## Settings

In NVDA's settings, the Emoji Picker category lets you choose a default skin tone and clear your recent items.

## Descriptions and privacy

Emoji descriptions come from the Emojipedia website. They are not included in the add-on.

- The first time you press F1 on an emoji, the add-on asks emojipedia.org for that emoji's page. It saves the description on your computer for next time.
- If there is no description, or you are offline, you hear the emoji's name, keywords and category.
- Pressing F1 twice opens the page in your web browser.
- The add-on does not go online at any other time.

Recent items, favorites, settings and saved descriptions stay on your computer, in the `emojiPicker` folder of your NVDA configuration.

## Good to know

- Names and search are in English only.
- Some apps cannot show very new emoji yet.
- If the picker cannot return to the window you were in, it copies the text and tells you.

## Help and feedback

Report problems or suggest ideas on the [issues page](https://github.com/pawin35/nvda-emoji-picker/issues).

## For developers

The project uses the [NV Access add-on template](https://github.com/nvaccess/AddonTemplate) and [uv](https://docs.astral.sh/uv/).

- `uv run scons` builds the add-on.
- `uv run ty check` checks the types. It needs the [NVDA source](https://github.com/nvaccess/nvda) in a folder named `nvda` next to this one.
- `uv run python tests/test_data.py` runs the checks on Windows, without NVDA.
- `uv run python updateData.py` updates the emoji and symbol lists from Unicode data.

## License

Emoji Picker is released under the [GNU General Public License, version 2](https://github.com/pawin35/nvda-emoji-picker/blob/main/COPYING.txt).

Emoji names and keywords come from Unicode data, used under the Unicode License. A copy is in the add-on's data folder.
