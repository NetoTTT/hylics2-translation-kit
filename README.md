# Hylics 2 Translation Kit

Everything you need to translate **Hylics 2** (Mason Lindroth) into your own language: a string extractor, a build script, a BepInEx plugin that applies the translation at runtime, and a tool that redraws the game's handwritten textures using the game's own handwriting.

No game files are modified. The plugin swaps texts while the game runs.

This kit was built while making the [Brazilian Portuguese translation](https://github.com/NetoTTT/hylics2-ptbr), which you can use as a complete, working example.

## What it covers

| Area | How |
|---|---|
| Dialogue, quests, item / gesture / garb descriptions, battle messages, menus | ORK Framework text, intercepted before ORK wraps the lines, so longer translations reflow correctly |
| Texts with variables (`#combatant.name12#`, `%n`, ...) | Converted automatically into regex rules, names are resolved by the game |
| Controls screen (Rewired) | Translated through uGUI |
| Loading screen and other static UI texts | Translated when each scene loads |
| Handwritten textures (starting house controls, tutorials) | Replaced by PNGs at runtime |
| Menu boxes, selection hand cursor | Widened / moved so longer words fit |

## Requirements

- Hylics 2 for Windows
- [BepInEx 5.4.x **x86**](https://github.com/BepInEx/BepInEx/releases) installed in the game folder (the game is 32-bit)
- Python 3.9+ with the packages in `tools/requirements.txt`:
  ```
  pip install -r tools/requirements.txt
  ```
- .NET SDK (only to build the plugin yourself)

## Workflow

### 1. Extract the strings

```
python tools/extract.py "C:\path\to\Hylics 2" work
```

This creates:

- `work/strings.xlsx`: every string in the game, one per row
- `work/textures_original/`: the 11 handwritten textures

The `translate` column is pre-filled:

| Value | Meaning |
|---|---|
| `yes` | Text shown to the player: translate it |
| `review` | Single words or messages that may or may not be visible (menu words, proper nouns) |
| `no` | Internal data: identifiers, controller database, developer notes |

The `category` column explains each decision. Filter by `yes` and `review` to see what needs work (around 1,350 rows, roughly 8,000 words).

### 2. Translate

Fill the `translation` column. Leave it empty to keep the original.

Rules:

- **Keep every placeholder exactly as it is:** `%n`, `%un`, `%v`, `%`, `#combatant.name12#`, `#text.color3#`, `{0}`. You may move them inside the sentence.
- `\n` line breaks may be kept or moved.
- All-caps menu words (THINGS, SAVE, OPTIONS) are matched case-insensitively, so translating `Save` also covers `SAVE`.
- Then edit `tools/extra.tsv`: a few HUD texts are built at runtime (`POWER 13`, `0 Bones`) and need a manual rule. Fill the text after the TAB, using `$1`, `$2` for the captured parts.

Tip: many item, gesture and garb names are proper nouns players search for online. The Portuguese translation kept them in English on purpose.

### 3. Build

```
python tools/build.py work/strings.xlsx mod
```

Creates `mod/translation.txt` (read by the plugin) and `mod/templates.txt` (used by the variables test). It warns about placeholders in a translation that do not exist in the original.

### 4. Handwritten textures (optional)

Copy `tools/handwriting/targets.template.json`, replace the English text with yours, then:

```
python tools/handwriting/compose.py work/textures_original my_targets.json mod/textures
```

The script cuts the letters out of the original textures and composes your sentences with them, with slight random variation so it still looks handwritten. Accented letters (á à â ã ä ç é ê ñ ...) are built from the base letter plus a drawn mark. Letters that never appear in the originals (for example `B`, `P`, `j`) fall back to the other case; if a character is impossible it tells you to rephrase.

Check the results: each image keeps the original size, and white / pink are the two ink colors used in the game. You can also draw the PNGs by hand: keep the same file name and size, with a transparent background.

### 5. Install and test

Build the plugin (or use a prebuilt DLL from the releases):

```
cd plugin
dotnet build -c Release -p:GameDir="C:\path\to\Hylics 2"
```

Copy into `Hylics 2/BepInEx/plugins/Hylics2Translation/`:

```
Hylics2Translation.dll
translation.txt
templates.txt
textures/        (optional)
```

Start the game. Any text that appears untranslated is logged to `untranslated.txt` in the plugin folder.

### 6. Automatic tests

The plugin has two unattended tests. Create an empty file with the trigger name in the plugin folder and start the game; it waits 20 seconds on the title screen, runs, and closes the game.

| Trigger file | What it does | Output |
|---|---|---|
| `run_layout_test` | Shows every exact translation and its original in the real dialogue box and compares the number of lines | `test_layout/report.tsv` + screenshots of boxes that overflow |
| `run_variables_test` | Shows every text that has an ORK variable, lets the game resolve the names, then checks the translation was applied | `test_variables/report.tsv` + one screenshot per text |

The layout test can also be started in game with **Ctrl+F9**.

## Releasing your translation

Ship BepInEx x86 together with the `BepInEx/plugins/Hylics2Translation/` folder, so players only have to extract one zip into the game folder. Feel free to change the plugin GUID and name in `Plugin.cs` if you publish it as your own mod.

## Repository layout

| Path | Content |
|---|---|
| `plugin/` | BepInEx plugin (C#, .NET 3.5) |
| `tools/extract.py` | Game folder to `strings.xlsx` + original textures |
| `tools/build.py` | `strings.xlsx` to `translation.txt` / `templates.txt` |
| `tools/extra.tsv` | Manual rules for runtime-built HUD texts |
| `tools/handwriting/` | Handwritten texture composer, a template and the Portuguese example |

## License

Code and tools: [MIT](LICENSE). Hylics 2 and its content belong to Mason Lindroth; see [NOTICE](NOTICE).

## Credits

- **Hylics 2** © Mason Lindroth
- Kit: **NetoTTT** ([github.com/NetoTTT](https://github.com/NetoTTT))
- [BepInEx](https://github.com/BepInEx/BepInEx), [HarmonyX](https://github.com/BepInEx/HarmonyX), [UnityPy](https://github.com/K0lb3/UnityPy)
