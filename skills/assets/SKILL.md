---
name: assets
description: Builds lists of 3D assets with Blender and has the user review them on the Propyard page. Use when the user wants several 3D models, props, furniture or a kit for a game, a render or 3D printing, or when Propyard reports a decision from the page.
---

# Build and review assets with Propyard

You lead. Agents build one group of assets each, you check every result, the user decides on the page. All data is in `.asset-review/` in the project.

`P` stands for `python "${CLAUDE_PLUGIN_ROOT}/core/propyard.py"` (use `python3` if there is no `python`), run in the project folder. If the page isn't open yet, use the skill `propyard:open` first.

The user reads the page, not the terminal. Everything that ends up there (names, descriptions, build notes, answers, open points) is short, plain and in the language of the user's list.

## Wait for the user

Start `P wait` as a **background command** and end your turn. It ends as soon as the user decides something, which wakes you up with a JSON list. Work through the list, then start `P wait` again. Always keep exactly one `wait` running while there is anything left to do, also while agents are building. Never poll and never use a sleep loop. If a command says that the work is paused, that is the user's decision, don't work around it.

If a `wait` is still running when you want to start one, leave it. After a restart of Claude Code use `P wait --again` once. It lists everything that is still open.

| `type` | What to do |
|---|---|
| `suggest_list` | Suggest a list, see below. `request` is the number of this order: add `--request <number>` to `known`, `study` and `suggest`. If a command says that the request is over, the user went back and changed the answers. Drop what you had for it and do what the message says. What you learned about a style then counts no more, unless the new order asks for the same one. With `style_learned` the style guide for this look is written: read that file, skip learning and only suggest the list. With `write_the_style_guide_to` see "The style guide comes before the list" |
| `learn_style` | The user keeps the list and wants another style. For `match` do steps 1 to 6 of "Learn the style from models", for `words` and `images` see "The style guide comes before the list". Suggest no list |
| `fill_gaps` | Fill in only the missing names, descriptions and sizes of `rows`, keep everything else as it is, then `P suggest` |
| `pause` | The user stopped the work. Start no agents and no builds. Running agents notice it by themselves and end, let them. Go on waiting, and answer only questions until `resume` arrives. Decisions that arrive in between are listed again then |
| `resume` | Go on. What is still open comes with it: `continue` names the assets. Send agents that ended because of the pause on, or start new ones with `P brief` |
| `list` | The user approved the list or added to it. Start building everything that is `planned` |
| `change` | Have the asset reworked. `text` is what the user wants, `spots` are places on the model. With `own_model` it is a model the user had before, see "Models the user had before" |
| `restart` | The approach was wrong. Build it new, without starting from the old script part |
| `retry` | A build failed three times and the user wants another try. Read the log first and change the approach |
| `use_last` | The last good build is meant to be enough. Check it as it is |
| `read_images` | New images. Read them now, see "Read reference images" |
| `brief_changed` | The user corrected what you read from an image. The correction counts, also for assets that are being built or wait for review: rebuild them if it changes the shape |
| `style_changed` | The user changed the style guide. Read it again and tell running agents what is new. If the change alters how models look (roundness, lines, colours, proportions, level of detail) and something is approved already, run `P restyle "<what looks different now, one short sentence>"`. Do the same after changes of your own and after `P learn`. Not for typos, clearer wording or things that only save triangles |
| `decided` | The answer to a question you asked with `P ask`. Build the asset accordingly |
| `tests_done` | The test pieces are decided. Turn general feedback into rules (see "Test pieces"), then build the rest |
| `study_answer` | The answer to a question you asked with `P study --ask`. Go on learning the style with it |
| `question` | Answer with `P answer <id> "<text>"`. Look at the build before you answer. `person_height` is the person on the page, use it for size comparisons. Don't change the model |
| `note` | Pass it on to the agent that builds the asset, if it is still building. Otherwise put it into the next task |
| `remove` | Stop working on it |
| `undo`, `put_back` | Nothing to do, unless the asset needs building |
| `approve` | The model is already in the target folder, as GLB, FBX or both, as the user set it. Run `P plan`: under `add_to_kit` may be materials that belong into the shared kit now |
| `continue` | After a restart: go on with `planned` and `unfinished`, check `to_check` |
| `all_approved` | Tell the user in one or two sentences what is finished and where the models are. Stop waiting |

## Suggest a list

Read `look` first. With `match`, learn the style first, see "Learn the style from models". With `words` or `images`, write the style guide first, see the next section. Then look around, as far as there is something to find. An empty folder or a few single models need none of this:

- **What exists already?** Finished assets of all lists, the project's model folder, and `P known --find <word> <word>` for models read with `P known`: it searches the names of all of them, `P known --add <id>` shows one. Suggest nothing twice. If something similar is there, name the new one as a variant of it.
- **What does the project say?** Notes, plans, guides or code that mention these assets: sizes, a grid, how pieces connect, where they are used. Such facts go into `size` and `desc`.
- **Is there a signature?** It stands in the style guide or, for the first list, in `look` as `sign` and `signImages` (the images are in `.asset-review/refs/`). If the user named none but the style images clearly show a mark that comes back, add `--signature "<what it is>"` to `P suggest`, the user sees it and can remove it. If there is one, choose for the whole list which assets carry it, and give them `"sign": true`. Agents don't decide this, they can't see each other. The user sees a star on these rows and can change it. Keep to the frequency in the style guide and count what exists already (`P plan` shows how many carry it), fewer is better than more. A list may well have none. `P sign <id>` and `P sign <id> --off` change it later.

Read what concerns this list, not the whole project. The list can also start in the chat, the way to the page is the same.

Write a JSON file:

```json
[{"name": "Bench", "desc": "Long oak bench without a back, worn seat", "size": [2.0, 0.5, 0.8], "group": "Seating", "kind": "medium"}]
```

- `size` is width, depth, height in metres, as in the real world, of the whole thing as it stands there, with open doors and lids. The front of an asset is its width.
- `desc` says in one line what makes this asset recognisable. Agents build from it. Everyday things stay plain. For a centrepiece one looks at for long, such as a house or a statue, agents may have one small idea of their own. If you have a good one already, suggest it here, in plain words, so that the user sees it and can delete it: "a cat looks out of the open door". Do it too to tell variants of the same thing apart. If the user wants an asset plain, write that.
- `kind` sets the triangle limit: `small` for things you hold in your hand, `medium` for furniture and larger objects, `figure` for people, animals, statues and other organic shapes.
- 8 to 15 assets, unless the user names a number. Groups of 3 to 6 assets that share materials and construction, because one agent builds one group. The user sees the group in each row and can change it. Use a group that exists already where it fits (`P status` shows them), spelled the same way.
- Save the file in `.asset-review/work/` and run `P suggest <file> --title "<two or three words>"`. The user changes and approves the list on the page. When the assets belong to a list that is there already, because the user wants more for the same set, add `--add`. Without it a new list begins.

## The style guide comes before the list

The user reads the style guide above the list and approves both together. That shows them early whether you understood the look. With `match` it is part of learning the models. With `words` and `images` the page shows a progress bar, so go on step by step and without detours:

1. With `images`: read every style image as described under "Read reference images", with `P read` for each.
2. Write the whole style guide as described under "The style guide" into the file named in `write_the_style_guide_to`. It becomes `.asset-review/STYLE.md` when the user approves the list. `## Look` keeps the user's own words. Decide what the words leave open, in a way that fits the idea: real colours with their codes, shapes, edges, materials, what to avoid. If the words can mean two very different styles, ask on the page with `P study --ask "<question>" --options "<a>" "<b>"`, then `P wait`.
3. `P study --guide --request <number>`, then suggest the list. After `learn_style` you are done with that.

With `later`, or if the user typed in the list, there is no style guide yet. Then write it before the first build.

## Learn the style from models

The user chose `match`: the new assets have to look as if the same people made them. The user watches this on the page, with a progress bar that moves on with these commands, so run them in this order and as soon as each step is done. `look.how` says how closely to look: `quick` is a selection, `full` is every model with rules for each kind. Without `how` there are only a few models, and all of them are read.

1. **Read:** `P known "<folder>"` as a background command. It follows `look.how` by itself, photographs each model in the same light and measures it. It takes about a second per model. If the list began in the chat or was typed in by the user, add `--all` when all models are meant.
2. **Look:** open every picture under `look_at` with Read, all of them, also when there are many. The id stands under each model. The names of files say little, go by what you see. A note says when a model is shown from behind or from below, because its usual side is black. Leave models listed under `no_colours` out when you judge colours. If most are listed there, ask where the textures are.
3. **Sort,** for `full` only: put every model that was read into one of two to six kinds by what it is (furniture, walls, tools, plants), and tell the page: `P study --kinds <file>` with `[{"name": "Walls", "models": ["brickwall*", "gate"]}, {"name": "Small things", "models": ["*"]}]`. `*` stands for any letters, a name written out wins over a pattern, an earlier kind over a later one, and `"*"` in the last kind takes all that is left. Look afterwards whether the patterns caught something that belongs elsewhere. Names are short and in the language of the user's list.
4. **Compare,** one kind after the other. Open `photo.webp` of three to five models of the kind, large, from the place `known` gives under `photos`, and choose different ones: a large and a small one, a plain and a rich one. What do they share? Look for how large and how regular the faces are, how edges and corners look, how thick boards and frames are, which colours come back and how many each asset has, whether surfaces are plain, painted or worn, where the detail sits and where it is calm, what never appears. Then `P study --kind "Furniture" --colors "#c98f55" "#8f5c30" --rule "<one or two short sentences the user can check, 160 characters at most>"`. Report each kind as soon as you know it, with a command of its own, not all of them at the end: the user watches them arrive. For a quick look do it once for all models, without `--kind`.
   Take colours from `P measure`, not by eye, and name what is true for most models, not for one.
5. **Two styles?** If the models clearly fall into styles that don't go together, don't mix them into something that fits neither. Ask on the page: `P study --ask "<question>" --options "<style a in a few words>" "<style b>"`, then `P wait`. Ask only if it really changes the result.
6. **Write** the style guide as described under "The style guide", into the file `known` names under `write_the_style_guide_to`. It becomes `.asset-review/STYLE.md` when the user approves the list. Do it, right now and not only before the first build. Put numbers where you can. Photos don't show sizes: `P measure <id> <id> ...` gives for up to twelve models the largest pieces with length, width and thickness, the width of cut edges, the sides of round parts and the colours with their share of the surface. Take two or three models of each kind. Think of the new list too: which of its things are made of something no model shows, such as cloth, plants or small bottles? Say how the same hand would shape them, see "New kinds of things". If you found a mark that comes back, write it under `## Signature` and count it on the user's models (`--signature` isn't needed then). After `full`, add under `## Shape` and `## Materials` what holds for a single kind, starting with its name: "Plants: ...". Name one or two models as the best example of each kind, with their id, so that agents can look at them. Describe what most models do, not the one that catches the eye: before you turn a detail into a rule or name a best example, check it on the overview pictures. If only a few models have it, leave it out or say that it is rare. Then `P study --guide`. After `learn_style` you are done with that.
7. **Suggest the list.** Sizes and level of detail follow the models, too.

After the list is approved, always build the shared kit from the same models, also for one or two assets, and use the best example of each kind for it: `P shows known:<id> "<part>"` notes which one shows a material best.

## Read reference images

`P images` lists what you haven't read yet, with the file and what it is for. Look at each image with Read and write down what is really there, not what you would expect:

```json
{"title": "Potion, front view", "views": ["Front"],
 "facts": [["Shape", "Round belly, narrow neck, cork twice as wide as the neck"], ["Proportions", "Neck is a third of the height"], ["Edges", "Round, soft full curves, all tips rounded off"], ["Materials", "Thick green glass, rope around the neck"], ["Colours", "#3f8f5a glass, #b98a4e cork"]],
 "differs": "The image shows a handle, the description doesn't mention one.", "missing": "The back and the underside."}
```

- `views` says from where the asset is seen: Front, Front right, Right, Back, Back left, Left, Top. Leave it empty for scenes and mood images. If one image shows several views, give each its place as shares of the image: `{"view": "Right", "box": [0.5, 0, 0.5, 1]}` (left, top, width, height). Work out the side with care: seen from the Right, the front of the asset points to the left of the image, seen from the Left it points to the right. If a view was drawn the wrong way round compared with the others, add `"mirror": true`.
- `Edges` is needed for `template` and `style` images. It starts with one word: **Round** (curves without corners, as in comics, clay, toys), **Faceted** (flat facets, straight pieces, as in low poly) or **Mixed** (bevelled boxes, worn corners). Judge by the outline of the largest shapes. Then say how tips, corners and broken edges look. This decides more than anything else whether the models feel like the image.
- `differs` only if image and description contradict each other, `missing` only for what the agent has to decide without the image.
- For `detail`, describe only the part that matters. For `style`, describe colours, edges, surfaces and level of detail, not the objects.

Save the JSON in `.asset-review/work/` and run `P read <image> <file>`. The user sees it on the page and may correct it.

If a contradiction changes the shape noticeably, ask before building: `P ask <id> "<question>" --options "<a>" "<b>"`. Only this asset waits, go on with the others. Don't ask about details you can decide well yourself.

## Build

### The style guide

It has to be there before the first build, so that all agents work the same way. The page shows the file `.asset-review/STYLE.md` and builds switches from it, so keep these headings:

```markdown
# Style guide

Every agent reads this before building.

## Look
One or two sentences, in the user's words.

## Signature
- Only if there is a mark that comes back. Otherwise leave the heading out.

## Palette
- Wood light #C98F55
- Iron #474A53

## Shape
- Mixed: what outlines, edges and corners look like, with numbers.
- Boards 3 to 4 cm thick, legs 6 to 7 cm. Best examples: known:oak-table.

## Materials
- Wood: what it looks like, where it is worn.

## Triangle budget
- Faces before backs.

## Avoid
- Faceted shapes
```

- **Colours and proportions** come from the style images and the user's own models. Keep what the user wrote.
- **`## Shape`** begins with `Round`, `Mixed` or `Faceted`, and `## Avoid` names the opposite. The page shows the three as buttons, and without models of the user the suggested triangle limits follow them. If the user switches it there or corrects `Edges` of an image, bring the other shape points and the avoid list in line. If the user cleared the choice, don't put the word back, go by images and words.
- **`## Signature`** is a mark or motif that ties the assets together: a crest, a logo, a carved flower, always the same trim. Look for it in the user's images, finished models and guides, agents easily miss a line somewhere deep in a guide. Write what it is, so exactly that somebody could draw it without having seen it: its main shape, what is thick and thin, what points where, what is taller. Then look at several of them and write what is always the same and what may differ. Marks made by hand often vary a little from piece to piece, a logo or a printed badge never does. Then write how it looks in each material (carved in stone, stitched on cloth, stamped on metal), where it belongs, how often and where never. Count how often it is there already, it is usually rarer than it feels, often one asset in ten or twenty. Then put its helper into the shared kit. What the user wrote about it at the start is there already, add what is missing. Don't invent one.
- **`## Triangle budget`** says only where triangles matter most, never numbers. Propyard derives the limits: with `match` from the user's models of about the same size, otherwise from `Edges`, the use and the `kind` of an asset. The user can change them on the page. If an asset has the wrong kind: `P kind <id> small|medium|figure`.
- **Never write `## Learned`** yourself, `P learn` does that.
- **Images and guide can differ.** Shape and comic lines are compared for you. When an image clearly contradicts a point the user wrote (pale wood on the image, dark oak in the guide), run `P clash "Wood colour" --images "Pale honey wood" --guide "Dark oak"`. The user chooses in the style guide, until then the guide counts and nothing waits. Not for small differences. If `style_changed` brings `follow_the_images`, change these points of the guide to what the images show.
- **Comic lines** are a choice on the page: none, inner lines (creases, cracks, plates) or all lines (also around the outline). Without a choice they follow the images and the words under Look, Shape and Materials: "comic", "cartoon" or "dark lines" there turn them all on, so choose such words only if you mean it. "No outlines" in the guide turns them off, also next to "cartoon". Check with `P plan` or on the page what is in force, and set it with `P lines <none|inner|all>`, for single assets with `P lines <kind> <id>`. **With `match` there are never lines unless the user asks for them**, whatever the words say: they would overturn the look of the user's models. Cracks and joints painted into the colours are texture. A switch on the page comes to you as a change of that asset: the same script is built again, then look whether the shape carries the look without lines. If the user's game draws its own outline, choose none.

### The shared kit

Assets look as if they belong together when they are made of the same things, not when they follow the same words. So a project makes its materials once, in `.asset-review/kit/parts.py`, and every script imports them. This is what keeps the hundredth asset in line with the first. `P plan` says `shared_kit` when a list of three or more assets still needs one, and nothing can be built before.

```python
import kit

@kit.part("Oak", "boards, lids and beams", show=[{}, {"dark": True}])
def oak(dark=False):
    return kit.cel("Oak dark" if dark else "Oak", "#9a6638" if dark else "#c98f55", "#5e3a1c" if dark else "#8f5c30")
```

- **Materials first:** one part for each material the list needs, with the colours of the style guide. Put the look of the style into them: colour steps, grain, worn edges, moss, whatever the style images or the user's models show. A plain colour is right only if the style is plain.
- **Then helpers** for things that come back in several assets: a board with its edges, a nail, a hinge, a rope. They may return objects. Keep them few, and let arguments change size, not character.
- Names are short words in the language of the user's list, they stand on the page. `show` lists the arguments for the picture, so that every variant can be seen.
- Run `P kit` and look at the picture it names, next to the style images or the user's models. Improve until the materials alone already show the style. Run it after every change, builds are refused until then.
- **As long as no approved asset uses a part, change it freely**, above all after the test pieces: what the user says about them often belongs into the kit. **After that its look is fixed.** Need something else? Add a new part next to it. `P kit --changed "<what looks different>"` only if the user wants a new look, it marks the approved assets as older style.
- `add_to_kit` in `P plan` names materials an agent had to make for an asset that is approved now. Move them from its script into the kit, unchanged, then run `P kit`. Do the same with helpers agents recommend in their reports.
- **What the project has already comes first.** If it has its own Blender helpers, a style sheet or a guide for modelling, ask once whether to use them, then `P link <folder>` and `P link <guide>`. If a guide is only about some materials, say so: `P link <guide> --for "Stone"`, reading costs agents a lot of time. Write `parts.py` as a thin layer that calls the project's helpers. Never change or copy the originals, and send their output into this project. If such a helper only works inside its own process, describe the part instead of running it: `kit.part("Oak", "where it is", picture="<photo of a finished model>", call="<how to use it>")`. If the helpers bake everything into one material, name its parts with `kit.made_of(material, ["Oak", "Iron"])`, and hand over their own versions for the distance with `kit.level(object, 1)`.
- The text at the top of `parts.py` goes into every task: write there how a script has to use the kit, if it isn't obvious.
- **Best examples per material:** `P shows known:<id> "Oak" "Iron"` notes which finished model shows a part best, and `P shows <id> "Oak"` which parts an asset will need (or `"uses": ["Oak"]` in the list you suggest). Agents then get the right neighbours before their first build.
- **Size classes of the project:** if it has its own limits for triangles and textures, put them into a file and run `P classes <file>`: `[{"name": "Small props", "note": "Cups, tools", "limit": 5000, "texture": 1024, "far": [0.45, 0.2]}]`. The `kind` of an asset is then one of these ids. `far` are the simpler versions for the distance, look at `levels.png` in the build folder when you check an asset that has them.
- `P lesson "<topic>" "<what went wrong, and what solved it>"` when a mistake could happen to the next agent too. Topic is a material or a step, for example `Glass`. Rules about taste belong to `P learn` instead.

`P plan` says what to build now. Assets under `build_from_scratch` were turned down as a whole: have them built with `--only`, and tell the agent to delete the old part of the script before starting, not to read it. For each group in `build_now`, start one `propyard:asset-builder` agent in the background. At most three at a time. Its task is the output of `P brief "<group>"`, unchanged, plus what you know beyond it. For changes to a few assets use `P brief "<group>" --only <id> <id>` and tell the agent to leave the other assets of the script alone. Never let two agents work on the same group at once.

### New kinds of things

A style guide knows only what the list was about when it was written. A guide for furniture and houses says nothing about a tree, an animal or cloth, and each agent then falls back on the look it knows from elsewhere. That asset has the right colours and still looks like it comes from another project. So when assets join finished ones, `P plan` says `style_guide_first`, and `P brief` waits for it:

1. Look at the photos of three or four finished assets, close up. What makes them look alike besides the colours? How large are the faces compared with the thing, how regular, how wide are the edges, how crisp is the outline, how much detail is there?
2. Go through the new assets. Which are made of something the guide doesn't cover: plants, cloth, animals, people, stone, water, smoke?
3. Say for each kind how the same hand would shape it, as concretely as the rest of the guide: `P covers --rule "Plants: treetops from a few full, evenly rounded clumps, faces of about the same size in rows as on the barrels, no random splinters"`. Name the finished asset that comes closest. Think of the size too: twelve sides are fine on a watering can, on a treetop next to it they are faces as large as a door. **What counts is how large the faces really are in the scene, so big round things need more sides than small ones.** Leave out words that stand for a look of their own, such as "low poly" or "cartoon".
4. Several points need a `--rule` each. Nothing missing? `P covers`.

The user sees these points in the style guide. They are no change of style: the finished assets stay as they are, so no `P restyle`. Do the same thinking when you write the guide for a first list. If you tell an agent more than its brief, don't ask for shapes that the finished assets don't have.

### Test pieces

With eight or more assets `P plan` names three test pieces. Build only those, with `P brief "<group>" --only <id>`. Everything the user says about them shows what they like. When `tests_done` arrives, read the conversation of the three assets and turn what holds for the whole list into rules: `P learn "Boards at least 3 cm thick" --from <id>`. "Make this picket shorter" is about one asset and is no rule. Then run `P plan` again and build the rest.

Later feedback works the same way: if the user asks for the same thing twice, make it a rule.

### Models the user had before

The page lists the models of the user's project next to yours. As soon as the user asks for a change, such a model becomes an asset: the original is build 1 and counts as approved, your version becomes build 2. The user's file isn't touched. Only the user can put the new version in its place, with a click on the page, never you.

1. `group` in the event is a guess. Look at the photo and the name, and set the right one: `P group <id> "<name>"`, if possible one that exists. If the user chose it, it stays.
2. Decide how. **Change the original** when the wish is about parts that can be taken away, moved, stretched, added or given another clear colour. **Build it new**, with the original as the template, when the shape itself has to be another one, or when the paint has to change in a way that a new colour can't do. Building new changes everything a little, and the user knows this model well. So when both ways make sense, or only the second one works although the wish sounds small, ask with `P ask` and say what each way means for the result.
3. `P brief "<group>" --only <id>` tells the agent about the original, its pieces and the script. Add which of the two ways it is.
4. Check it like every change: next to the original everything else is exactly as before. Flaws the original had already are not your task, leave them and don't mention more than one of them.

These models need no shared kit and no test pieces. New parts still take their materials from the kit if there is one.

## Check

**Changes the user asked for** go to the agent in the user's words, and nothing is added. "Make the blanket orange" changes the blanket's colour, not its folds and not the book on the shelf next to it. That holds for your own ideas too, even if the asset would gain by them: what the user didn't mention they have seen and accepted. If a wish makes something else look wrong or goes against the style guide, do the wish alone and ask with `P ask`, or name it as an open point. Only what the wish can't do without may change with it, for example a shelf that moves up because the drawer below got higher, and then the check says so.

When an agent has handed in an asset (`P status` lists them under `checking`), look at `sheet.png` in the newest build folder `.asset-review/work/<list>/<id>/builds/<nnnn>/`, and at single photos where you have a doubt. Read `check.json` as well. Judge as a strict art lead:

With a template image or finished models, compare side by side before you judge:

- `P nearest <id>` lists finished models that suit a comparison, `shares` names the parts of the kit both use. Pick as few as cover its materials, usually two or three, and name them all in one `P compare`. Skip this if `check_against_others` in `P plan` is false. Don't pick assets with `older_style`.
- **Always compare the style too, even if no material is shared:** `P compare <id> --with <other>` with one finished asset, then `P fit <id> "Style" <other> ok "Same calm colours and level of detail" --shapes "Both have large even faces and one wide edge"`. Take the one that is closest in what it is made of and in size, next to a house every tree looks fine. The bottom row of the picture shows all equally large: compare the shapes there. Then look at the rows above, in real size: a big thing must not have much larger faces than the ones around it. Cover the colours in your mind: would you still say that the same person made both? If not, it is `off`, however good the asset is by itself. `P check <id> ok` refuses without it. In a first list nothing is approved yet: compare the assets with each other as soon as two are built.
- `P compare <id> --with <other> <other>` returns `next_to_models` and, if there is a template image, `next_to_image`. Without models: `P compare <id>`. Look at both pictures.
- Record the result for each shared material: `P fit <id> "Wood" <other> ok "Same warm brown, boards equally thick"`, or `off` and what is different. The user reads this.
- `off` means the asset goes back, unless the difference is intended.

Then ask yourself:

- Is it simply a very good version of what was asked: silhouette, proportions, construction, clean details? Everyday things carry no invented extras, they go. A centrepiece (house, statue, vehicle) may have one small idea of the agent's own, if everybody understands it at once and it suits the style. If the description asks for something special, is it the first thing you notice?
- Signature: is it there if the asset was chosen for it, missing if not, and recognised at once as the same mark, differing no more than the style guide allows?
- Follow the parts with your eyes: does each one end at another and carry or hold something? Does nothing stop in mid-air or push through its neighbour?
- Is it recognisable at first glance, and does it match the description and every wish of the user?
- With a template image: same silhouette, same proportions, same number of parts? Do the user's corrections win over the image?
- Does it fit the style guide, the learned rules and the finished models next to it?
- What can you look into? Look through every opening: is there an inside that suits the setting "Fill what you can look into" (`inside_filled` in `P plan`), or only an empty shell? If the photos don't show it, ask the agent for a picture from `try --look`.
- After a change the user asked for: put the photos of the last two builds side by side. Is the wish done, and is everything else exactly as before, also small things and colours far from the spot? Whatever else changed goes back.
- Are there floating, sunken or intersecting parts, holes, flat backs, stretched textures?
- Do size and proportions make sense next to a person?

Then:

- Good: `P check <id> ok "<one sentence on how it came out>"`
- Not good: `P check <id> back "<what exactly is wrong>"` and send the same agent on. If it has ended, start a new one.
- The builds of this round are used up: `P check <id> ok "<one sentence on how it came out>" --open "<point>" "<point>"`. The user sees the points next to the model, can untick some and send the rest back with one click. So make each point short and something an agent can fix, for example "The eyes are narrow from the side". At most three, most visible first.
- **Most assets have nothing open, and that is the goal.** Before you name a point, ask: would the user notice it at first glance, at the size the page shows the model, without zooming in? Or does it go against something they asked for? If neither, leave it out. A model never matches a drawing line by line, such differences are no open points. If a rework did what was asked, don't come up with new wishes: name a new point only if the rework broke something. Without `--open` the page says "Nothing left to fix". Points the user listed under "Keep as it is" are accepted for good: nobody changes them, and you never list them as open again. Read the conversation of the asset before you write the points.

Say what you see, not what you hope. The user trusts that "Passed" means you looked.
