<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/readme/logo-dark.svg">
    <img src=".github/readme/logo-light.svg" alt="Propyard" width="300">
  </picture>
</h1>

<p align="center"><b>Whole sets of 3D assets that belong together.</b><br>
Claude builds them in Blender. You decide in your browser what stays.</p>

<p align="center"><a href="#why-propyard">Why</a> · <a href="#install">Install</a> · <a href="#your-first-set">First steps</a> · <a href="#two-examples">Examples</a> · <a href="#questions">Questions</a></p>

<p align="center"><img src=".github/readme/title.webp" alt="Three round islands full of 3D models: a farm, a fantasy village and a space station"></p>

Propyard is a plugin for Claude Code. You describe what you need, Claude writes the list, and several agents build the models side by side.

## Why Propyard

- **One style for all.** Colours, shapes, materials and things to avoid stand in one style guide. Every agent reads it before building, and it learns from your feedback.
- **Claude looks first.** It checks every model from all sides and next to its neighbours before you see it, and sends it back if something doesn't fit.
- **For new and existing projects.** Start from nothing, or open a project you already have. Propyard learns the style from your models, so the new ones fit in seamlessly.
- **Your own models, too.** Open any model of your project on the page and say what should change. Your file stays as it is until you decide to replace it, and you can put the original back.
- **You can add more later.** New assets follow the same style guide and fit in with the finished ones.
- **Any style you like.** Low-poly, smooth, painted, with or without comic lines. You describe it or show images.

## Install

In Claude Code:

```
/plugin marketplace add Blanco27/propyard
/plugin install propyard@propyard
```

Or from the terminal, with a check for Blender and Python:

```bash
npx propyard
```

Then restart Claude Code.

You need [Blender](https://www.blender.org/download/) 5.2 or newer and Python 3.9 or newer. Propyard finds Blender by itself and runs it in the background. You don't need a Blender MCP server or an add-on.

<details>
<summary><b>Update or remove</b></summary>
<br>

In Claude Code, type `/plugin` and choose Propyard under the installed plugins. Or from the terminal:

```bash
npx propyard update
npx propyard remove
```

Your lists and models stay in your project when you remove Propyard.

</details>

## Your first set

Open your project in Claude Code and type `/propyard:open`. The page opens in your browser.

1. **Say what you want.** An idea, a look and what the models are for. Images help, but you don't need any.
2. **Check the list.** Claude suggests names, descriptions and real sizes. Change what you like, then let it build.
3. **Turn every model, mark what is off.** Put a mark on the spot, write a few words and click **Request changes**. The agent changes that and leaves the rest alone.
4. **Approve, and it is yours.** The finished model lands in your project as GLB, FBX or both.

<p align="center"><img src=".github/readme/review.webp" alt="The review page: a hover cart in 3D with two marked spots, notes for each and the buttons Approve and Request changes. On the left, other models are being built and checked"></p>

You can also just tell Claude what you need, and the list appears on the page:

```
Build five low-poly props for a cosy farm game
Make a set of furniture for a small space station, smooth and clean
Add a lantern and two barrels to my list, in the same style
```

## Two examples

<p align="center">
  <a href="https://blanco27.github.io/propyard-examples/space/"><img width="49%" src=".github/readme/example-space.webp" alt="A bright space station with a control desk, a robot and freight crates"></a>
  <a href="https://blanco27.github.io/propyard-examples/farm/"><img width="49%" src=".github/readme/example-farm.webp" alt="A red barn on a green meadow with a fence, a chicken coop and a wheelbarrow"></a>
</p>

- **[Halden Station](https://blanco27.github.io/propyard-examples/space/):** 16 smooth, clean models for a small space station
- **[Cosy farm](https://blanco27.github.io/propyard-examples/farm/):** 8 low-poly models for a small farm game

On both pages you can turn the models, download them and watch how the set was made.

## How it works

Your Claude Code session leads. It writes the list, the style guide and the shared materials, starts the agents and checks what they hand in. Each round looks the same:

1. **Script.** An agent writes one Python script for a group of assets that share materials. The materials come from a kit that the whole project uses.
2. **Build.** Propyard runs the script in its own Blender in the background. A Blender you have open is not touched.
3. **Photos and checks.** Every build gets eight photos and a mesh check: size, triangles, loose parts, flickering faces.
4. **Claude's check.** Claude compares the photos with your description, your images and the finished models. If something is off, the agent gets it back.
5. **Your review.** You approve, or you ask for changes and it goes back to step 1.
6. **Export.** Approved models are written to your target folder as GLB, FBX or both.

Up to three agents work at the same time. With eight or more assets, three test pieces come first, so you can correct the style before the rest is built.

### Files in your project

```
assets/                 approved models, the folder can be changed
.asset-review/
  STYLE.md              the style guide, plain text
  config.json           settings
  lists/                your asset lists
  refs/                 your reference images
  kit/                  materials and parts that all assets share
  scripts/              the Blender scripts that build the models
  originals/            copies of your own files that you replaced, so you can put them back
  work/                 builds, photos and decisions, ignored by Git
```

Everything except `work/` is meant to be committed. The scripts make every model reproducible. Approvals and history are in `work/`, so don't delete it while a list is in progress.

<details>
<summary><b>Commands and skills</b></summary>
<br>

You only need the first one. Claude uses the others by itself.

- `/propyard:open` is the skill that opens the page and goes on with the current list.
- `propyard:assets` is the skill for planning, building and checking. It starts when you ask for several 3D assets.
- `propyard:asset-builder` is the agent that builds one group of assets.
- `core/propyard.py` is the command line tool behind all of them. `doctor` checks Blender and Python, `serve` starts the page, `status` shows where everything stands, `--help` lists the rest.

</details>

<details>
<summary><b>Requirements and formats</b></summary>
<br>

- **Needed:** Claude Code, Blender 5.2 or newer, Python 3.9 or newer, a current browser with WebGL.
- **Only for `npx`:** Node 18 or newer.
- **Not needed:** a Blender MCP server, Blender add-ons, Python packages, an API key for other services.
- **Reads:** FBX, GLB, glTF, OBJ and .blend files as models to match, and images as references.
- **Writes:** GLB, FBX or both. Sizes are in metres. Textures are 2048 pixels by default, 512 to 8192 are possible.
- **For games:** triangle limits for each kind of asset, your own size classes, and simpler versions of each model for the distance.

</details>

## Good to know

- **Things work better than living beings.** Furniture, props, buildings and machines turn out well. People, faces and animals are much harder.
- **Many assets use many tokens.** Every model is built, photographed and checked, often more than once. You can pause at any time.
- **Models come without animations.** There are no skeletons either.

## Questions

<details>
<summary><b>What runs on my computer, and what leaves it?</b></summary>
<br>

- **The page** runs on a small web server that only your own computer can reach. It listens on `127.0.0.1`, on a port from 47810 up, and loads nothing from the internet.
- **Blender** runs in the background, only while something is being built or photographed.
- **The build scripts** are written by Claude and run in Blender with your user rights, like any other code Claude Code runs for you. You find all of them in `.asset-review/scripts`.
- **Anthropic** gets your descriptions, reference images and photos of the models, as with everything else you do in Claude Code. Propyard has no server of its own.

</details>

<details>
<summary><b>Can I use models I already have?</b></summary>
<br>
Yes, in two ways:

- **New assets that fit next to them.** Choose "Match my assets" at the start. Claude looks at your FBX, GLB, OBJ or .blend files and learns their style.
- **Changes to a model you have.** Open it in the asset list and say what should be different. Claude works on a copy.

Your files stay as they are until you click **Replace original**, and you can put the original back at any time. If a model has a skeleton or animations, the page warns you first, because the new version comes without them.
</details>

<details>
<summary><b>Do I have to know Blender?</b></summary>
<br>
No. It only has to be installed. Blender works in the background, you never see it.
</details>

<details>
<summary><b>Windows, macOS or Linux?</b></summary>
<br>
Propyard was built and tested on Windows. It should run on macOS and Linux too, but nobody has tested that yet. If something doesn't work, please open an issue.
</details>

## License

[MIT](LICENSE). The models you build are yours. Parts by others are listed in [THIRD_PARTY.md](THIRD_PARTY.md).
