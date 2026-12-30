# Propyard

A Claude Code plugin: Claude plans a list of 3D assets, agents build them as Blender scripts, the user reviews every build on a local 3D page. `README.md` describes it for users.

## Where things are

- `skills/`, `agents/`: what Claude reads while it works for a user. This is product text, not documentation.
- `core/`: the command line tool (`propyard.py`), the local server and the state of a project. Python standard library only.
- `core/in_blender/`: runs inside Blender. `kit.py` holds the helpers that build scripts may use.
- `page/src/`, `page/static/`: the review page. `page/dist/` is the built page. It is committed, because users install the plugin without a build step.
- `installer/`: the npm package behind `npx propyard`.
- `vendor/`: code by others, see `THIRD_PARTY.md`.

## Build the page

In `page/`: `npm install` once, then `npm run build`. Commit `page/dist` together with the change. Never edit `page/dist` by hand.

## Test

- Python, in the root folder: `python -W ignore -m unittest discover -s tests -p "test_work.py"`, or `-p "test_*.py"` for all of them. Files ending in `_real.py` start Blender. Run at most three of these at the same time.
- Page, in `page/`: `node tests/<name>.mjs` for one test, `npm test` for all. They need Chrome (or its path in `CHROME`), and `flow`, `kit` and `own` also need Blender.
- Installer, in `installer/`: `npm test`.

## Rules

- **The plugin stays general.** No special case for one project, engine or art style. Ask of every feature: would a low-poly farm and a realistic castle both profit? If not, it belongs in the user's project: its style guide, its shared kit, its settings.
- The user's files are never changed without a click. Propyard writes to `.asset-review/` and to the target folder of the project.
- The page loads nothing from the internet, and the server answers only the user's own computer.
- `core/` needs no Python packages, and nothing needs a Blender add-on.
- Everything in this repository is in English. Some tests use other letters on purpose, for example folders called "Café ä", because paths with spaces and accents have to work.
