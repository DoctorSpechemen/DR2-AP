# Third-party work

This repository contains none of the code below except where stated. Each is used under its own licence.

| Work | Authors | Licence | How it is used |
|---|---|---|---|
| ClownDR2Fix | Copyright (c) 2025 Tervel1337; fork by Clownacy | MIT | Loaded beside this plugin. The release zip includes `DR2Fix.asi`, built from its source (commit `ee04b56`) with the patch below; its licences are in `licenses/`. `third_party/ClownDR2Fix-review-fixes.patch` is a patch against its source; the patch contains lines of its code and stays under its MIT licence. |
| safetyhook | cursey | Boost Software License 1.0 | Compiled into `DR2AP_core.dll` from the copy in the ClownDR2Fix source tree. |
| Zydis | Florian Bernd, Joel Höner | MIT | Compiled into `DR2AP_core.dll`, same source. |
| Ultimate ASI Loader | ThirteenAG | MIT | `dinput8.dll`, which loads `.asi` plugins. Included in the release zip unchanged, as ClownDR2Fix's own releases bundle it; its licence is in `licenses/Ultimate-ASI-Loader-LICENSE.txt`. |
| ClownDR2Fix shaders | Tervel1337, Clownacy; shader help by miru97 | MIT (as part of ClownDR2Fix) | `data/shaders/deadrising-ps-base.big` in the release zip, unchanged from ClownDR2Fix's repository (commit `ee04b56`). `DR2Fix.asi` makes the game load it. It is a modified version of Dead Rising 2's own shaders, which belong to Capcom. |
| Archipelago | Archipelago contributors | MIT | The world and client in `apworld/` run inside it. `ApLogo.h` holds its logo, shrunk from its `data/icon.png`, which the plugin shows in its message box. |

Dead Rising 2 is the property of Capcom. No game code, data, text or audio is included here; the client
(`apworld/dr2/Patch.py`) works on files from your own copy of the game. Two pictures used by the tracker page are Capcom's artwork:
`apworld/dr2/tracker/map.jpg` (the Fortune City map) and `apworld/dr2/tracker/chuck.png` (Chuck Greene's head).
The release's `dr2.apworld` also holds `icon.png`, the Dead Rising 2 logo, used as the client's icon in the
Archipelago Launcher. It is not kept in this repository; the client works without it. The tracker page reads the
logo from your own Steam installation.

If you redistribute a build, include the licence texts of the works compiled into it.
