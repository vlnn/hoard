# Writing a kind

A kind is a small Python package in its own repository that tells hoard what a collection is: where
its things live, how to read one, and what the keys do. hoard does the rest: the index, search,
the Alfred rows, the journal and undo, plans, the background update and the bundle. This guide
follows the order in which Books needed things; every example is from `hoard-books`.

A kind imports only the public surface: `hoard.contract`, `hoard.api`, `hoard.testing` and
`hoard.build`. Anything with a leading underscore is private, and the conformance suite fails a kind
that imports it.

## 1. Start a repository

```
python3 -m hoard.new books --keyword bk --title Books --bundle-prefix com.you --into ~/src
cd ~/src/hoard-books && uv sync && make test
```

The template writes a package with an empty `KIND`, a conformance test that already passes, the
workflow description in `workflow/plist.toml`, an icon, and a Makefile:

| Target | Does |
| --- | --- |
| `make test` | the shipped conformance suite plus your own tests |
| `make test-system` | the same on `/usr/bin/python3`, the interpreter the workflow runs on |
| `make check` | builds `dist/<kind>.alfredworkflow` and answers an empty query from it |
| `make link` | installs a workflow whose code is symlinked to your checkout and the library's |
| `make doctor` | runs doctor inside that installed workflow, with Alfred's folders and your settings |
| `make ci` | clones the repository afresh, installs, tests and checks the bundle |

While the library and the kind change together, the kind depends on a hoard checkout by path. Once
hoard is tagged, pin it instead: `--hoard-git <url> --hoard-tag v1.0.0` for a new kind, or edit
`[tool.uv.sources]` in an existing one. `make ci` only passes once the dependency no longer needs a
sibling checkout.

## 2. Declare the kind

A kind is one object built at import time, so a mistake fails at `doctor` or in the tests, never on
a keystroke:

```python
from hoard.contract import Kind, Storage, Verb, lazy, roots_from

from books.entity import FIELDS, default_verb, evidence, format_icon

READ = lazy("books.readers", "read")

KIND = Kind(
    name="books",
    keyword="bk",
    storages=(
        Storage("device", roots_from("device"), READ),
        Storage("library", roots_from("library"), READ),
    ),
    fields=FIELDS,
    evidence=evidence,
    icon=format_icon,
    default_verb=default_verb,
    verbs={"copy_in": Verb("Copy to the device", lazy("books.verbs", "copy_in"), lazy("books.verbs", "remove_copies"))},
    lint=lazy("books.lint", "lint"),
    labels={"one": "book", "many": "books"},
)
```

Only `name`, `keyword`, `storages`, `fields` and `evidence` are required. With just those, a kind
already has search, newest-first listing, ⇧↩ open, ⌥↩ reveal, `update`, `rnd` and `stats`.

**Keep the module light.** Alfred starts a fresh Python on every keystroke, and the kind's
`__init__` is imported each time. Anything that pulls in `zipfile`, `xml`, `urllib`, `shutil` or
other heavy modules goes behind `lazy(module, name)`, which imports on first call. The conformance
suite imports your package in a clean interpreter and fails if a slow module is loaded.

## 3. Read things into entities

A storage's `reader(path)` returns an `Entity`, or `None` for files that are not yours:

```python
Entity(id, title, fields=(authors, series, year, fmt, path), text=excerpt, cover=jpeg_bytes)
```

- **`id`** is the identity hoard folds by. Books uses a content fingerprint (blake2b over the bytes),
  so the same book in two places, or twice in one place, is one entity with several sightings.
- **`fields`** is one string per label in `KIND.fields`, in order; empty strings are fine. They make
  the row's subtitle and are searchable.
- **`text`** is an excerpt for `evidence` (Books keeps the first 2 000 characters).
- **`cover`** is image bytes, or `b""`. hoard caches it by id; without a cover, `Kind.icon(entity)`
  may return a path relative to the bundle, such as `icons/epub.png` from `workflow/icons/`.
  Set `Kind(pictured_first=True)` to list entities with a picture (cover or icon) before those
  without, newest first within each.

A reader should never raise on a bad file. Books falls back to the file name as the title, so a
broken book is still found and can be fixed by hand. If a reader does raise, hoard skips the file,
logs it to `worker.log`, and tries again on the next update.

## 4. Storages and settings

`roots_from("device")` reads the workflow setting `device`, one folder per line. Declare each setting
in `workflow/plist.toml`; the build turns it into Alfred's configuration screen:

```toml
[[configuration]]
variable = "device"
label = "E-reader folder"
type = "lines"
description = "Where the e-reader is mounted, e.g. /Volumes/KOBOeReader"
```

`type` is one of `lines` (a text area), `text`, `folder` (a picker) or `checkbox`. `make doctor`
lists every declared setting and says which are empty.

**Order matters.** When an entity is in several storages its row shows the first reachable copy in
the order of `storages`, and the subtitle names the others: `device +library`. A storage whose root
is not mounted keeps its entities in the index; their rows fall back to the next reachable copy.

**What a row says is the kind's call.** By default the subtitle is the places, then every non-empty
field: `device +library · Frank Herbert · 1965`. A kind that wants more, or a different order, gives
`Kind` a `subtitle(found, ctx)` and hoard uses it for every row it lists: searches, commands, `like`,
`tag` and `retag` alike. `found.places` is the places string, so a kind only adds what it knows:

```python
def subtitle(found: Found, ctx: Context) -> str:
    return " · ".join(part for part in (*found.tags, found.places, *found.entity.fields) if part)
```

hoard itself never puts tags in a subtitle; the kind that has them decides where they go.

**A storage on a drive that sleeps.** Every keystroke asks each storage where it is, `roots(ctx)`,
and whether it is there, `mounted(root)`. A card or a disk that has gone to sleep answers once it
is awake, seconds later, and the rows wait for it. `Storage(..., sleeps=True)` leaves such a
storage alone while typing: as long as the last update reached every one of its folders, rows take
the folders and their reachability from that update and neither callable is asked. Verbs and
updates always look. So an unplugged drive is noticed by the next update, which a keystroke starts
on its own once the index is ten minutes old, while a storage the last update did *not* wholly
reach is looked at on every keystroke as before, and plugging it in shows at once.

With `sleeps=True` nothing else a keystroke runs may read the storage either: not `subtitle`,
`tags`, `last_opened`, `default_verb` or a command's `keep`. What those need from it, the kind
notes down in `updated` (section 8) and reads back while `ctx.asleep` names the storage:

```python
def reading(found: Found, ctx: Context) -> str:
    path = found.locator_in("nook")
    return noted_progress(path, ctx) if "nook" in ctx.asleep else read_progress(path)
```

`ctx.asleep` maps each storage left asleep on this keystroke to its folders; for a verb or an
update it is empty, so the same function looks when looking is wanted. The conformance suite
updates, takes the sleeping storages' folders away, and expects the empty query and every command
to list the same rows.

## 5. What ↩ does: `default_verb` and verbs

Everything hoard hands a kind about an entity arrives as a `Found`: the entity plus every
`Sighting(storage, locator, mtime, size, reachable)`, in storage order. `found.tags` holds its tags,
sorted, set by hand or accepted from the model, so verbs and `lint` can act on them.

```python
def default_verb(found: Found) -> str:
    return "open" if found.on("device") else "copy_in"
```

A verb is `Verb(label, run, undo)`. `run(founds, ctx)` does the work and returns one
`Change(id, kind_of_change, before, after)` per thing it changed, with plain JSON-able values.
`undo(changes, ctx)` receives the same records back. `ctx.roots_of("device")` gives that storage's
folders.

A verb that moves, copies or trashes files does not touch the disk itself: it describes each
change as a `Step(verb, id, before, after, reason)` and hands the steps to `api.carry_out`, which
carries them out the way `fix` does (section 7) and returns the changes to record; `api.restore`
undoes them.

```python
from hoard import api
from hoard.contract import Step


def copy_in(founds, ctx):
    roots = ctx.roots_of("device")
    steps = [Step("copy", found.entity.id, *copy_target(found, roots[0]), "copied in") for found in founds if roots]
    return api.carry_out(KIND, steps, ctx)


def remove_copies(changes, ctx):
    api.restore(KIND, changes, ctx)
```

hoard writes the changes to the journal as one batch, re-indexes, and shows `Copy to the device: Dune`
as the notification. `bk undo` reverses the newest batch. A verb with `undo=None` is marked
*cannot be undone* and is skipped by undo. A verb that returns no changes records nothing. A verb
that changes something other than files, a tag written into the file say, returns its own
`Change`s next to the ones `carry_out` returned and undoes those itself before calling `restore`.

A verb that wants Alfred back afterwards returns `Outcome(changes, then="bk tag #<id> ")` instead of
the bare changes: the kernel records the changes, posts the notification, and reopens Alfred at the
`then` query. The tag picker, `std` and `like` use the same follow-up.

A front end that is not Alfred's search bar, a window that stays open say, passes
`api.act(kind, verb, ids, ctx, follow_up=show)`: hoard hands the `then` query to `show` and leaves
Alfred where it is.

`gather="pack"` names a verb that every asked-for update runs by itself, before it reads the
storages: the background update and `update` from a terminal, not the one that follows a verb, an
undo or `fix`. The verb gets everything the index holds as of the last update and returns its
changes as it would after ↩; they are one batch in the journal, and `undo` takes it back. It is for
what should arrive without being asked, files moved out of an inbox folder say. Since the storages
have not been read yet, the verb looks at the folders itself for what is new. If it raises, the
update goes on and the error goes to the worker log.

## 6. Commands

A command is a first word that lists a subset with its own ↩:

```python
Command("Copy", "copy_in", off=("device",))
```

`on` and `off` name storages and are answered in SQL, so they stay fast on large collections. For
anything else, `keep(found) -> bool` sees every row in Python; it works, but it costs about 200 ms
at 10 000 entities. The rows come under a "Copy all N" row that runs the verb on all of them.

`update`, `undo`, `rnd`, `stats` and `fix` belong to hoard. `update` also starts itself: when a
keystroke finds the index older than ten minutes (`_worker.STALE_AFTER`) and no worker running, the
background update is spawned and the rows show *Updating the index…* as they do after `bk update`.
An empty index is never read unasked; it keeps offering ↩ to update.

Two or more letters of a command, with nothing after them, put a row per matching command first
(`bk up` → *bk update*); ↩ or ⇥ on it completes the word, and the search for the letters follows.

## 7. Plans: `fix`

`lint(founds, ctx)` returns a `Plan` of `Step(verb, id, before, after, reason)`. A kind proposes; hoard
carries out. There are three step verbs:

- `move`: rename or move a file or folder; `after` is where it goes;
- `copy`: copy a file; `after` is the copy;
- `trash`: move it into `.hoard-trash/` at its root, keeping its relative path.

A step starts inside a storage root and lands inside one; a step that would leave the storages is
skipped. A kind whose storages share one tree, an e-reader with a reading folder and a shelf of
genre folders say, names that tree as `Kind.ground(ctx) -> folders`, and its steps may start and
land anywhere under it as well, in a `_trash/` of its own for instance.

hoard carries a step out carefully: it finds the source by its spelling on disk even when the step
spells it in another Unicode form or case; it creates the target's folders and respells existing
ones to the step's case; a move whose target already holds the same bytes (or an empty folder where
one exists) removes the source instead and records a `delete`, which undo brings back from the
kept copy; a move onto a different file, a copy onto any file, and anything else that would
overwrite is skipped and counted. Every step is one `Change` in the journal, and `undo` restores
every byte, name and folder.

Things that travel with a file, KOReader's `.sdr` folder beside a book say, are the kind's to
move: `Kind.escort(before, after, ctx)` is called right after each move or trash, while the rest
of the folder is as it was, and again on undo with the way back.

Books proposes canonical names on the device, escorts a book's `.sdr` folder, and trashes
byte-identical duplicates and junk such as `._*` files. `bk fix` lists the steps under "Apply N";
`python3 -m hoard books plan` prints them without touching anything. While `.hoard-trash/` holds
anything, `bk fix` ends with an *Empty the trash* row: what it holds, its size, and that this one
cannot be undone.

Compare file names after `unicodedata.normalize("NFC", …)`: macOS lists names decomposed, and a
name that differs only in that form would otherwise be renamed on every run.

## 8. Derived values

`derive={"text": producer}` asks hoard to call `producer(found, ctx)` once per entity and store the
returned text, which becomes searchable. Update only asks for what is missing, a full rebuild keeps
what was made, and a producer that raises is asked again next time. Put slow producers behind
`lazy`; they run in the background worker.

Update makes a kind's `LocalVectors` first and derived values after, so one analysis can serve
both: Pictures asks Vision once per picture for the feature print, labels and text while making
the vector, and its `labels` and `text` producers pick up what that pass kept.

`updated(founds, ctx)` is for what changes without the file changing, a reader's progress kept
beside a book say. Every update calls it once with everything found, after the storages are read
and before `suggest`: the background one, and the one that follows a verb, an undo or `fix`. The
kind keeps what it notes wherever it likes, `ctx.cache` for something the next update makes again,
and its `subtitle` reads that instead of the storage. If it raises, the update finishes and the
error goes to the worker log.

## 9. Models: `name`, `tag` and `like`

Everything here stays invisible until a model server is set in the workflow configuration.
The build adds only the server settings a kind has work for: `hoard_chat_url` and its key when the
kind is `nameable` or has `tags`, `hoard_embeddings_url` and its key when `like` is
`TextEmbedding()`, and `hoard_ask_on_update` with either. A kind with none of these, such as
Pictures, is never asked for a server. `bk model` lists what each llama-server offers and ↩ picks one.
Models are only ever called from the background worker, never on a keystroke.

```python
KIND = Kind(
    ...,
    nameable=("authors", "series", "year"),
    tags=lines_from("tags"),
)
```

- **`nameable`** lists the fields the chat model may correct. Its answer comes with a confidence; a
  confident answer overlays the title and those fields in the index, never the file, and survives
  re-reads, so `fix` already names files from the corrected metadata. Unsure answers wait in
  `bk name` under "Accept N".
- **`tags(ctx)`** returns the allowed tags (Books reads them from a setting). `bk tag` lists untagged
  rows with the model's guess as `scifi?`; ↩ or ⌘↩ opens a picker; "Accept N suggested" applies the
  guesses in one batch. A hand tag always wins and drops the model's guess. Tags are searchable.
  `bk retag <words>` lists every match, tagged or not, with its current tag; "Retag all N" picks
  one tag for all of them as one undoable batch. It needs words, so a whole index is never retagged
  by accident.
- **`like`** defaults to `TextEmbedding()`: the embeddings model reads your `evidence`, trimmed to
  1 500 characters. `bk like <words>`, `bk like #<id>` or ⌃↩ on any row lists the nearest entities with
  a percentage. With no words, `like` starts from `last_opened(ctx)` if the kind supplies it, else from
  the newest entity. Set `like=None` to turn it off.

### Like without a model server: `LocalVectors`

When the kind can compute similarity itself, hand hoard the numbers:

```python
KIND = Kind(
    ...,
    like=LocalVectors(f"vision-darwin{DARWIN}", lazy("pictures.vision", "vector")),
)
```

`vector(found, ctx)` returns a sequence of floats, the same length for every entity. Update calls
it once per entity that has no vector yet, in the background, and stores it scaled to unit
length, so `like` works with no server set and never offers to embed. If it raises, that entity
is left out and the error goes to the worker log. `ctx` is there for whatever the kind needs:
`ctx.cache` for something built once, `ctx.setting(...)` for its own settings.

The name says what the numbers mean. Change it when that changes and the old vectors are ignored;
the next update makes new ones. Hoard Pictures puts the macOS major release in the name, because a
new macOS may bring a new Vision feature print that cannot be compared with the old one.

Hoard Pictures is the worked example: a small Swift program, shipped as source and compiled into
`ctx.cache` with the Command Line Tools on first use, stays running for the whole update and
answers one picture path per line with Apple Vision's image feature print. Nothing leaves the Mac.

`like` shortlists by a 128-bit signature of each vector and scores the shortlist exactly, so it
stays a keystroke over tens of thousands of entities, whether vectors have a few hundred numbers
or two thousand.

`evidence(entity)` is what every model sees, so make it the title and fields a person would use to
recognise the thing, plus a short excerpt. `python3 -m hoard books ask name --dry-run` prints exactly
what would be sent.

### Suggesting tags without a model

A kind that can guess a tag from what it already read declares `suggest` and, if it wants to learn
from what people pick, `tagged`:

```python
KIND = Kind(
    …,
    suggest=lazy("books.rules", "suggest"),
    tagged=lazy("books.rules", "tagged"),
)
```

`suggest(founds, ctx)` runs in the background worker at the end of every update over every entity
and returns `Suggestion(id, tag, confidence, source)` records; the kernel stores them as the
answer to the tag question with the entity's evidence hash, so `bk tag` shows `scifi? 80%`, offers
**Accept N suggested**, and the picker puts the guess first, exactly as for the model. A kind
suggestion never replaces a fresh answer from the model, the model's pass still asks about the
entity, and its answer replaces the kind's. `found.suggested` carries the fresh guess, standardized,
to `subtitle`, `lint` and verbs.

`tagged(found, change, ctx)` is called after a tag is set by hand or accepted (`change.after` holds
`[tag, set_by]`), and again when that is undone, with the change reversed. Where a kind keeps what
it learns is its own business; `ctx.data` is the folder that survives updates and cache clears.

## 10. Standard spellings: `std`

Collections spell the same thing several ways: one writer as `Samuel R. Delany`, `Delany, Samuel R.`
and `S. R. Delany`, one genre as `sci-fi` and `scifi`. A kind that knows how to recognise its own
variants declares them, and hoard keeps the result:

```python
from hoard.contract import TAGS, Standardize, lazy

KIND = Kind(
    ...,
    standards={
        "authors": Standardize(lazy("books.spellings", "authors"), separator="; "),
        TAGS: Standardize(lazy("books.spellings", "genres")),
    },
)
```

A key is one of `fields`, or `TAGS` for the kind's tags (which then needs `tags`). `separator` splits
a multi-valued field, so `"A; B"` is two spellings. After every update hoard collects each subject's
distinct spellings, each with the number of entities using it (for `TAGS`, the tags in use plus
`kind.tags(ctx)` at zero), and calls `propose(spellings, ctx)` in the background worker. It returns
`Standard(standard, variants, trivial, search_only)` records:

- **`trivial=True`** proposals are applied by the update itself, as one undoable `standardize` batch.
  Mark only what cannot be wrong: case, punctuation, word order. Undoing that batch keeps the
  spellings apart for good, so an update does not apply them again.
- the rest wait in `bk std`: ↩ accepts one, **Accept N** all of them, ⌘↩ opens a picker to choose
  another spelling as the standard or **Keep apart**.

Spellings already settled (standardized or kept apart) are filtered out before the list is shown,
and a proposal needs at least one variant that is in use. A `propose` that raises proposes nothing
and goes to the worker log.

An accepted standard is a row in the `standards` table, variant → standard. hoard applies it to every
entity's fields after each read (after a confident `name` answer), so search and rows show the
standard; it rewrites tags, folds variants out of the tag picker and the model's tag list, and
stores a hand tag or a model guess under its standard. Kind code sees the same map:
`ctx.standard(subject, value)` returns the standard, or the value itself. Books uses it to file a book
from a variant genre folder into the standard one.

### Links: found by either spelling, filed under each

Some spellings are the same thing without being interchangeable: `Zelazny, Roger` and
`Желязни, Роджер` are one writer, but each book should keep the name in its own language, in its
own author folder. For those a kind proposes a **link**:

```python
Standard("Zelazny, Roger", ("Желязни, Роджер",), search_only=True)
```

A link is symmetric and changes no field, tag or file: every entity carrying either spelling is also
found by the other, in a plain search and in the words after any command, and `ctx.standard` still
returns each spelling itself. It waits in `bk std` as `A ↔ B · author · link · N books`; ↩ links,
**Accept N** takes it with the standards, the picker offers **Link** or **Keep apart**, and `undo`
unlinks. A link is never trivial: `Standard(..., trivial=True, search_only=True)` raises at
construction, because a wrong link is invisible in one half of the search results.

Links bind standards, not raw spellings: a link proposed for a variant is offered for its standard,
and when a later merge swallows one side the link follows the new standard. A spelling takes one
link; proposals for a spelling already linked, kept apart, or absent from the index are dropped.
`ctx.linked(subject, value)` returns a spelling's partner, or `None`; a kind that wants `like` to
see a link emits the partner into both entities' vectors itself; linking and unlinking drop the
vectors of the entities concerned, and the next update remakes them.

## 11. Tests

`tests/test_conformance.py` is three lines from the template; give it samples:

```python
class TestConformance(Conformance):
    kind = KIND

    def make_samples(self, storage, root):
        if storage == "device":
            make_epub(root / "ubik.epub", title="Ubik", authors=("Philip K. Dick",), date="1969")
            (root / "._ubik.epub").write_bytes(b"\x00\x05\x16\x07")
            return
        make_epub(root / "Dune.epub", title="Dune", authors=("Frank Herbert",), date="1965")
        (root / "Broken.epub").write_bytes(b"PK not a zip")
```

The suite then checks, over your samples, that every entity has one string per field, evidence is
text, rows render, every command lists, every undoable verb undoes to the byte, the whole plan
applies and undoes to the byte, and that the package imports nothing private and nothing slow.

`hoard.testing` also gives the fixtures `temp_tree` and `context_with`, and builders such as
`make_epub` and `make_fb2` that write real files in a test, so no binary fixtures are checked in.
For your own tests, drive the kind through `hoard.api` and the text renderer:

```python
ctx = make_context(tmp_path / "workflow", library=str(library), device=str(device))
api.update(KIND, ctx)
assert text.render(api.filter(KIND, "dune", ctx)) == ["Dune | library · Frank Herbert · 1965 · epub · …"]
```

Write tests that hold on macOS as well as Linux: file names are compared without case there, and
listed in decomposed Unicode.
