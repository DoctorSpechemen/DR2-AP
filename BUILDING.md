# Building DR2AP

For developers. Players only need the release zip and the [README](README.md).

## Layout

| Path | What it is |
|---|---|
| `Core.cpp`, `Ap.inc`, `Tables.h`, `Loader.cpp` | The game plugin (`DR2AP.asi` + `DR2AP_core.dll`) |
| `apworld/dr2/` | The Archipelago world, its client, and the code that sets the game up (`Patch.py`) |
| `release/` | The sample YAML that ships in the release zip |
| `tools/` | Generators: `Tables.h` from the world's data, the message box logo, the tracker's map data |
| `check/` | An offline test of the plugin against a pretend game |
| `third_party/` | Our fixes to ClownDR2Fix, as a patch |
| `assets/` | The message chime |
| `NOTES.md` | What is known about the game's internals |

## Building the plugin

Needs Windows and Visual Studio 2022 with "Desktop development with C++".

1. Put the ClownDR2Fix source (Clownacy's fork, with its submodules) in a folder named `DR2Fix-source` **next to**
   this folder. The plugin uses the hooking library bundled there.
2. Close the game, then run `build.bat`. It builds both files and copies them to the game if it is in the usual
   Steam folder.

`Tables.h` is generated: after changing `apworld/dr2/Data.py`, run
`python tools/gen_tables.py apworld/dr2/Data.py Tables.h`.

## The game data

The client sets the game up by itself (`apworld/dr2/Patch.py`): it adds the hidden `AP_Bridge` mission
(`BridgeMission.py`), turns the pawnshops into gift basket shops, and writes the mod's texts. It keeps the game's
originals as `<name>.original` and always builds from them, and it re-patches when a new version changes what it
writes. `/unpatch` in the client puts the originals back.

**Never change the shape of one of the game's own missions**: saves made before the change stop loading.
Changing values is safe, and so is changing `AP_Bridge`. See "Rules learned the hard way" in `NOTES.md`.

## Making a release

1. Package the world with Archipelago's **Build APWorlds** launcher component (from source:
   `python Launcher.py "Build APWorlds" -- "Dead Rising 2"`), with `apworld/dr2` copied to `worlds/dr2` and the game's
   logo added as `icon.png`. Don't zip it by hand: the builder adds the `version` fields Archipelago needs to load it.
2. The release zip holds `game/` (`dinput8.dll`, `DR2Fix.asi`, `DR2AP.asi`, `DR2AP_core.dll`, `dr2_ap_chime.wav`,
   and `data/shaders/deadrising-ps-base.big`), `dr2.apworld`, `Dead Rising 2.yaml` from `release/`, and `licenses/`.
   **`DR2Fix.asi` and the shader archive must come from the same ClownDR2Fix commit**: `DR2Fix.asi` makes the game load
   that archive, and without it characters render as flat colours.

## Tests

- Plugin: on Linux or WSL, `cd check && ./run.sh`. It should end with `ALL CHECKS PASSED`.
- World: copy `apworld/dr2` into an Archipelago 0.6.8 source tree as `worlds/dr2` and run
  `python -m pytest worlds/dr2/test`.
