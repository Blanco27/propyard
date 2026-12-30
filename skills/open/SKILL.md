---
name: open
description: Opens the Propyard review page for this project and works through what the user decides there. Use when the user types /propyard:open, wants to see or review their 3D assets, or wants to go on with an asset list that was started earlier.
---

# Open Propyard

`P` stands for `python "${CLAUDE_PLUGIN_ROOT}/core/propyard.py"` (use `python3` if there is no `python`). Run it in the user's project folder.

1. `P doctor`. If it reports a problem with Blender, tell the user in one sentence and go on. The page explains it too, and the list can be planned without Blender.
2. Start `P serve --open` as a **background command**. It keeps running and prints the address. If Propyard runs already, it only prints the address and ends. It opens a browser tab only if none shows the page yet. If it says that the page is already open, tell the user to look for the tab Propyard.
3. Tell the user the address in one short sentence. Everything else happens on the page.
4. Load the skill `propyard:assets` and follow it from "Wait for the user". Use `P wait --again` the first time, so that nothing from an earlier session is missed.
