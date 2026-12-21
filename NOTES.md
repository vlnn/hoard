# NOTES

Three things the implementation plan asks this file to hold: every place the kernel still
assumes files and folders, where the code departs from the plan, and what can only be checked on
the Mac. Phases 3–5 of the plan (music files, Spotify, a second API kind) were replaced by one
Phase 3, Pictures; see the end of this file.

## Where the kernel still assumes a path, a file or a folder

The kernel's own files (database, cache, lock, log, icons) are not on this list; storages are.

1. **Storages are folders.** `_index.walk` lists files under each root and calls the reader with a
   path; `Storage.mounted` defaults to `os.path.isdir`; `roots_from` reads one folder per line.
   An API storage needs a second walker behind `update_storage`; none is planned for 1.0.
2. **Change detection is `(locator, mtime, size)`** from `os.stat`; an API storage needs its own cursor.
3. **Newest first is file mtime.** `entities.mtime` is the newest sighting's mtime; an API kind
   would need a kind-supplied sort key.
4. **Reachability is "under a mounted root"** (`_fold`); a sighting without a locator counts as
   reachable, which an API kind would revisit with the last worker run's result.
5. **`open` and `reveal` hand the locator to macOS `open`** (`_system`).
6. **Plan steps are file-system moves** (`_plan`): `move` within a root, `trash` into
   `<root>/.hoard-trash/`. A kind whose storage is not a folder has no steps to offer yet.
7. **Covers arrive as bytes and are cached as files**; `Kind.icon` returns a path, bundle-relative
   or absolute (Pictures returns the picture itself).
8. **Derived producers receive a `Found`** and, so far, every producer reads `found.nearest.locator`.
9. **`hoard.testing` ships `make_epub` and `make_fb2`**, as the plan asks. Picture builders
   (`make_jpeg`, `make_png`, `make_svg`, an EXIF/TIFF encoder) live in hoard-pictures' own tests:
   they serve one kind, so the library does not carry them.

## Departures from the plan

**Contract**
- Records are `typing.NamedTuple`, not dataclasses: importing `dataclasses` pulls in `inspect` and
  cost more than starting the interpreter. `test_imports` bans both on the keystroke path.
- Kinds receive `Found(entity, sightings, tags)`: verbs, `default_verb`, `Command.keep`, `lint` and
  derived producers all get it. Sightings come in the kind's storage order and say whether they are
  reachable; `nearest`, `on()` and `locator_in()` are conveniences over that.
- `Context` carries `cache` and `roots` (every storage's folders) besides `data`, `config` and
  `journal`, so verbs find where to write without knowing how the kind is configured.
- `Entity.cover: bytes`; the kernel caches it and `Kind.icon(entity)` is only the fallback.
- No `Kind.identity`: the kernel never calls it; readers fingerprint on their own.
- `Command(label, verb, keep=everything, on=(), off=())` replaces `Command(label, rows, verb, heads)`.
  The kernel lists rows and adds the batch row; `on`/`off` are answered in SQL, `keep` in Python over
  every match (about 200 ms at 10 000 entities).
- `Kind.lint(founds, ctx) -> Plan`, not `lint(storage, ctx)`: the kind proposes `move` and `trash`
  steps and the kernel carries them out. There is no separate `remove` command; duplicates and junk
  are steps in the same `fix` plan.
- `Kind.derive = {key: producer(found)}` is the hook that fills `derived`; values are searchable.
- `Kind.labels` holds `one` and `many`, the nouns the kernel counts in.
- Reserved names: verbs `open`, `reveal`, `update`, `undo`, `apply`; commands `update`, `undo`,
  `rnd`, `stats`, `fix`. `Kind` refuses to build if a kind reuses them.
- Helpers `roots_from(setting)` and `lazy(module, name)` live in the contract.

**Kernel**
- Fold order is the kind's storage order; a row shows the first reachable copy.
- Batch rows carry a query, not ids: `batch:<command words>` and `plan:<words>`; `act` re-runs it.
- FTS rows share `entities.rowid`: deleting by the unindexed `id` made a 10 000-file update take 17.7 s.
- Schema v2 adds `journal.kind_of_change`; v3 keys `sightings` by `(storage, locator)` so identical
  copies in one storage are visible and not re-read.
- `update` runs through the detached worker from Slice A on.

**Tooling**
- `hoard.testing` exports lazily and its fixtures live in `hoard.testing.plugin`, so importing
  `hoard.testing.fake` stays off pytest; `pytest_plugins = ["hoard.testing"]` still works.
- `hoard.new` is `src/hoard/new.py` with its files in `src/hoard/template/`; it can pin hoard by path
  (`--hoard`) or by tag (`--hoard-git URL --hoard-tag v0.1.0`).
- `hoard.build` needs Python ≥ 3.11 for `tomllib`; it is dev-time only, the bundle still runs on 3.9.
- `make doctor` runs doctor inside the linked workflow, which reads Alfred's folders from `info.plist`
  and the settings from `prefs.plist`; `make ci` builds and checks a clean clone.

## Phase 2 departures

- **Model settings belong to hoard.** The build appends the server settings the kind has work for
  (chat for `nameable` or `tags`, embeddings for a `TextEmbedding` like, `hoard_ask_on_update`
  with either); doctor checks each server answers.
- **Pickers reopen Alfred with `osascript`** (`tell application id "com.runningwithcrayons.Alfred" to
  search …`) instead of an external trigger: ↩ on a tag row and ⌘↩ reopen at `tag #<id>`, ⌃↩ at
  `like #<id>`.
- **Evidence is computed once, at index time** (schema v4 adds `entities.evidence` and its hash;
  the migration makes every file look changed so the next update fills it).
- **The ask job asks and embeds**; it runs on ↩ over an "Ask N" or "Embed N new" row, or after an
  update when `hoard_ask_on_update` is on. A dead server stops the job and leaves what was stored.
- **Name overlays** are re-applied after every re-read from the stored answer, so they need no table
  of their own; accepting and undoing go through the journal like any other batch.
- **Reserved:** commands `model`, `name`, `tag`, `like`; verbs `use_model`, `ask`, `accept`, `pick`,
  `set_tag`, `accept_tags`, `like`, `embed`. `model`, `name` and `like` are ordinary search words
  until their server is set, and `tag` until the kind has tags.
- **Neighbours are ranked when asked** (since 1.0, schema v5). Ranking on store was quadratic:
  17.7 s for 1 000 local vectors. Each vector now carries a 128-bit signature from sparse random
  planes, read through a covering index; `like` shortlists the 200 closest signatures and scores
  those exactly, about 15 ms among 10 000 × 1 024 here. Vectors stored before v5 are made again.

## Standard spellings (1.5.0)

- **Kinds propose, the kernel keeps.** `Kind.standards = {field or TAGS: Standardize(propose, separator)}`;
  the matching rules stay in the kind, the alias map (`standards`, a store table) and the pending
  list (`proposals`, a cache table) in the kernel. Schema v7.
- **Proposals are made by `api.update` only**, not by the re-index after an action, so an action
  never adds a second journal batch on top of its own and `undo` stays the user's.
- **The overlay runs after the name overlay**, so a confident name answer that brings back a variant
  is mapped again; `name` hides an unsure answer that would only restore a variant.
- **Undoing an automatic standard keeps its spellings apart** (a `standards` row mapping the variant to
  itself); undoing an accepted one restores the proposal.
- **Reserved:** command `std`; verbs `standardize`, `keep_apart`, `pick_standard`.

## Links (1.10.0)

- **A link is a `standards` row with `set_by = "link"`**, one per direction, so `mapping`, `standard_of`
  and the field overlay skip it and `chained` carries it along when its standard is merged away.
  `settled` ignores link rows so a linked spelling can still be merged; `linked` is checked only for
  new link proposals. Schema v8 adds `proposals.link`.
- **The search body carries linked spellings** (`_text.linked_spellings`): a word-bounded match of each
  link's variant against the entity's own fields and tags, no kind needed, so every `refresh_text`
  caller keeps the alias. `refresh_holders` re-indexes the holders of a spelling after a link is set
  or undone and drops their vectors, so a kind whose `like` reads `ctx.linked` sees the link on the
  next update; `instr` over `fields_json` over-matches harmlessly.
- **Reserved:** verb `link`. `standardize` on a link proposal works too, so **Accept N** is one head.

## To verify on the Mac

- **Keystroke budget in Alfred's debugger** (the Phase 0 gate). Here, on Python 3.9: bare
  interpreter 17 ms, a full `bk amber` from the bundle over 1 002 books 45 ms; in-process, the worst
  search over 10 000 entities is about 10 ms warm, `fix` about 190 ms.
- **`prefs.plist` holds Alfred's user configuration.** If `make doctor` reports settings as
  "not set" although Alfred has them, the file lives elsewhere.
- **`filtermode = 1` means folders** in a `filepicker` setting; unconfirmed. Books uses text areas.
- **The canvas wires filter → action → notification**, and ⇧↩ / ⌥↩ open and reveal.
- **`osascript` may ask once for permission** to control Alfred; the picker and ⌃↩ need it.
- **Pictures in Alfred:** a jpg or png path as the row icon shows the picture; whether Alfred draws
  an svg icon is unconfirmed.
- **Vision on the Mac:** the first `pi update` compiles the helper with `xcrun swiftc` (Command Line
  Tools); `make test` there runs the one real-Vision test. Time per picture is still to measure.
- **Phase 2 exit on a real library:** `like` gives sensible neighbours with your embeddings model,
  tag suggestions are accepted in a batch and undone, and `bk` is as fast as before.

## Phase 1 status

| Slice | Item | State |
| --- | --- | --- |
| A | text renderer, `api.filter`, empty-index row | done |
| A | `hoard.testing` (FakeKind, conformance plugin), `hoard.build`, `hoard.new`, `test_imports` | done |
| A | schema, index diff on `(locator, mtime, size)`, search with folded diacritics | done |
| A | Books readers (epub, fb2), fingerprints, covers | done |
| A | Alfred timing workflow | replaced by `hoard.build --check`; Alfred numbers pending |
| B | fold, reachability, ⇧↩ / ⌥↩, "not reachable" rows, `rnd`, `stats` | done |
| B | journal, `undo`, kind verbs and commands with batch rows | done |
| B | Books: device storage and `copy_in` | done; the rest of the reading loop is the kind's business |
| C | plans: `fix`, Apply N, dry run, undo to the byte | done |
| C | Books lint on the device: names, duplicates, junk, KOReader sidecars | done |
| D | settings declared in `plist.toml`, reported by doctor | done |
| D | `derived` table and its hook, no producer in Books | done |
| D | `docs/writing-a-kind.md` | done |
| D | `hoard 0.1.0` tagged, Books on the tag, CI from a clean clone | tag and `make ci` ready; Books switches once the library has a URL |

## Phase 3: Pictures

The plan's Phases 3–5 were replaced by one kind, `hoard-pictures` (keyword `pi`): every jpg, jpeg,
png and svg under the folders in its "Picture folders" setting, and similar pictures by what they
look like.

| Item | State |
| --- | --- |
| 3a `LocalVectors(name, vector)`: like without a model server, vectors made by update | done |
| 3a like ranked when asked from vector signatures, update linear | done |
| 3a `vector(found, ctx)` receives the context (1.1.0) | done |
| 3a derived producers receive `(found, ctx)`; local vectors are made before derived values (1.2.0) | done |
| 3b readers on the standard library: JPEG EXIF (both byte orders, orientation, GPS), PNG `IHDR`, `eXIf`, `tEXt`, `iTXt`, SVG size, `viewBox`, `title`, `desc`; all searchable | done |
| 3b like from Apple Vision feature prints, through a Swift helper compiled on first use | done; first compile and timing on the Mac |
| 3b labels and text in each picture from Vision, in the same pass as the feature print, searchable | done; tuning on the Mac |
| 3b each picture is its own row icon | done; Alfred to confirm |
| 3c `docs/writing-a-kind.md` on `LocalVectors`, this file, `hoard 1.0.0` | done |

**Departures and limits**
- Vision cannot read SVG, so SVGs are searchable but have no vector and never show in `like`.
- The Swift source cannot be compiled or run on Linux. The tests there drive a stand-in helper that
  speaks the same line protocol; one test, skipped off macOS, runs the real one.
- `LocalVectors.vector` took `found` alone in 1.0; 1.1.0 passes `(found, ctx)`, and 1.2.0 does the
  same for derived producers. Pictures is the only user of either, so these are minor versions
  rather than 2.0.

## 1.3.0: what kobold needed

Kobold, the first kind outside this repository, is the reason for every change in this release:

- `Found.tags`: kinds read an entity's tags, so a tag can decide where a file belongs.
- Plan steps resolve paths before checking them against the root, so `..` and symlinks cannot
  move files outside it; a failing step is skipped and counted; undo never overwrites a file that
  took the old name, except the same file after a case-only rename on a case-insensitive disk.
- Update forgets what it saw under a root no longer configured, and asks for a storage's setting
  only when the setting is empty.
- The running-update row reads "N of M checked", the total counted before the first file is read.

## 1.7.0: the toolkit floor

Two workflows outside this repository turned out to want the same bottom layer and nothing of the
kernel: rows and their JSON, folding, settings, the macOS calls, a model client. `hoard.alfred` is
that layer, moved out from under the kernel rather than written again:

- `_http` is now `hoard.alfred.chat`, which also streams a chat completion (`stream`, `respond`)
  and strips a thinking model's `<think>` block; `_oracle` and `_models` keep using `request`.
- `hoard.alfred.apple` runs Apple Intelligence through a Swift helper compiled into the data folder
  on first use; its `AppleError` is a `ModelError`, so one `except` covers both backends.
- `_system` opens and reveals through `hoard.alfred.macos`; `_context` and `cli` read settings
  through `hoard.alfred.settings`.
- `hoard.build` bundles a workflow whose canvas is hand-made (`plist`, `source`, `assets` in
  `plist.toml`); no kind is probed, no entry script written, and `--check` imports the package.
- `test_imports` bans `hoard.alfred.chat`, `apple` and `macos` from the keystroke path like the
  private modules they replaced, and `import hoard.alfred` is tested to load none of them.

1.7.1: assets keep their mode in the bundle (a Text View's script file must be executable), and
`py.typed` ships so a workflow's mypy reads the toolkit's annotations.

## 1.8.0: one executor for every step

Kobold had written its own file mover beside the kernel's, 324 lines with a journal of its own,
because the kernel's would not do what an e-reader needs: a book moves between a nook and a vault
that are different storages, duplicates it meets are deleted rather than skipped, folders keep the
case the plan spells, and a `.sdr` sidecar travels with its book. The kernel's executor now does all
of that, in `_steps`, and kinds reach it through `api.carry_out(kind, steps, ctx)` and
`api.restore(kind, changes, ctx)`, so a verb that moves files plans `Step`s and lets hoard act:

- `copy` is a third step verb: a file copied into a root, undone by removing the copy.
- A step lands under any storage root, or under the kind's `ground(ctx)` as well when it names
  one — the device root for kobold, whose `_trash/` and new genre folders are no storage.
- The source is found by its on-disk spelling (NFC or NFD, either case); the target's existing
  parents are respelled to the step's case, and undo respells them back.
- A move onto identical bytes, or of an empty folder onto an existing one, removes the source and
  records a `delete`; undo copies it back from what was kept.
- `Kind.escort(before, after, ctx)` runs right after each move and each undone move, while the
  other files are where they were, so a kind moves what belongs beside a file and decides, with a
  sidecar two books share say, what stays.
- `_plan` keeps only what a keystroke needs (encoding and describing steps); `_steps` and its
  `shutil` and `filecmp` load on an action.

1.8.1: `fix` ends with an *Empty the trash* row while `.hoard-trash/` under any ground folder holds
something; the `empty_trash` verb (reserved) removes those folders and records no batch. Trash
stays hidden from the device, which keeps a reader's library clean, and this row is how it is
emptied without showing hidden files in Finder. `TRASH` is exported from the contract.

## 1.9.0: follow-ups, a self-refreshing index, suggestions from the kind

Three things kobold wanted that every kind can use:

- **`Outcome(changes, then)`.** A verb may return it in place of the bare changes; the kernel
  records the changes, prints the notification and reopens Alfred at the `then` query. The
  kernel's own `pick`, `pick_standard` and `like` return the same `Reply(message, then)` instead of
  calling `osascript` from `dispatch`, so `api.act` reopens Alfred in one place, and does so after
  the database is closed. A missing `osascript` (the conformance suite on Linux) is noted on
  stderr, not raised.
- **The keystroke refreshes a stale index.** `filter` spawns `worker update` when the newest
  `storage_state.last_update_at` is older than `_worker.STALE_AFTER` (ten minutes) and no worker
  holds the lock; the CLI passes the kind module it already has. An empty index still only offers
  ↩ to update. The pass is stat-only for unchanged files, about a second per thousand books.
- **`Kind.suggest(founds, ctx)` and `Kind.tagged(found, change, ctx)`.** The worker calls
  `suggest` at the end of every update over every entity and stores the `Suggestion` records as
  the tag answer under `model = "kind:<source>"`, with the entity's evidence hash, so `tag`, the
  `?` marker, **Accept N suggested** and the picker need no new code. `_answers.stale` leaves
  `kind:` rows out of its join, so the model's pass still asks about those entities, and
  `store_suggestion` refuses to overwrite a fresh answer that is not a kind's. `tagged` fires
  after `set_tag` and `accept_tags` and after their undo, with the `Change` reversed, so a kind can
  learn from hand picks in its own store; `Found.suggested` carries the fresh guess, standardized,
  to `subtitle`, `lint` and verbs (one join over the shown rows, under a millisecond at 40).
- `make_epub(subjects=…)` and `make_fb2(genres=…)` in the fixtures; the conformance suite checks
  that suggestions name indexed entities with a fractional confidence.

Where the kind's own data lives is the kind's business: kobold keeps its genre rules in a second
SQLite file under `ctx.data`, which the kernel never reads. The kernel offers storage for what it
displays (the `answers` row) and a notification for what it changes (the tag); the policy — seeds,
counts, confidence — stays where it can change without a hoard release.

## 1.11.0: storages that sleep

Kobold's device root is on an SD card, and the first `kb` after a day took four and a half seconds
where the next ones are instant. A keystroke read the card before printing a row: `roots` listed
the device root for the nook and again for the vault, `mounted` stat-ed the root and every vault
folder, and kobold's subtitle read KOReader's progress for each nook row. Fourteen calls on a
device with three vault folders and three nook books, and every one waits for a card that has gone
to sleep. None of them is needed to list what the index already holds.

- **`Storage(sleeps=True)`.** `update` records each storage's folders and the ones it reached
  (schema v9: `storage_state.roots_json`, `reach_json`). `filter` builds its context in `_asleep`:
  a sleeping storage whose two lists are equal gets its roots from the index and is named in
  `Context.asleep`, which `_fold.mounted_roots` and the empty-index rows take in place of calling
  `mounted`. Everything else — `act`, `update`, `plan`, a storage not wholly reached, a database
  from before v9 — resolves as it always did, so a storage is never trusted further than the last
  update saw it, and one that was missing is found the moment it is plugged in.
- **`Kind.updated(founds, ctx)`.** What a row shows from a sleeping storage has to come from
  somewhere. The update calls `updated` after the storages are read, shares one fold of every
  entity with `suggest`, and runs it first, so a kind's notes are fresh when it suggests. Kobold
  notes progress, the vault's genre folders and KOReader's last book in `ctx.cache`.
- **The keystroke that starts the worker says so.** `filter` asked `_worker.running` right after
  spawning, before the child could write its lock, so the ten-minute refresh never showed
  *Updating the index…* and never asked Alfred to rerun; the rows stayed as they were until the
  next key. `refresh_if_stale` already says whether it spawned: `filter` now puts
  `_rows.starting()` first (*counting files*, not the last run's numbers) with `rerun=1`. With
  sleeping storages that rerun is what brings an unplugged drive's rows up to date.
- The conformance suite gains `test_a_keystroke_leaves_sleeping_storages_alone`.

What is not covered: a keystroke that is itself a look at the storage, `fix` above all, whose plan
is made from the files as they are.

## 1.12.0: a follow-up the caller may take

Kobold grew a window (an Alfred 6 UI bundle) that stays open after a verb. A follow-up that
reopens Alfred's search bar is wrong there: ↩ on a library book should show the genre picker in
the window, not behind it. `api.act` knew the `then` query and offered no way to have it, so the
window swapped `_requery.reopen` out for the call, the one private import in kobold.

- **`api.act(..., follow_up=callable)`.** When the verb's reply carries a `then` query, hoard
  calls `follow_up(query)` and does not run `osascript`. Without it nothing changes: Alfred is
  reopened as before, so `hoard.py act` and every existing kind behave the same.

## 1.13.0: a verb every update runs first

Kobold keeps one library folder and lets other folders, Downloads say, bring books into it. The
files have to be moved before the storages are read, so that the same update lists them where they
now are, and the move has to be a batch that undo takes back. `updated` runs too late for the
first and has no journal for the second.

- **`Kind.gather="verb name"`.** `api.update` runs that verb of the kind before it reads the
  storages, with everything the index holds as of the last update, and records the changes it
  returns as one batch under the verb's own name, so `undo` names it and reverses it as it would
  after ↩. An update that follows a verb, an undo or `fix` does not gather. A verb that raises is
  logged as `gather: …` and the update goes on.
