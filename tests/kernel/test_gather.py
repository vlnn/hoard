from __future__ import annotations

import pytest

from hoard import api
from hoard.contract import Verb
from hoard.testing import FakeKind
from hoard.testing.fake import pack, unpack, write_note

GATHERING = FakeKind._replace(gather="pack")


def places(ctx, kind=GATHERING) -> list:
    return sorted(row.title + " | " + row.subtitle.split(" · ")[0] for row in api.filter(kind, "", ctx).rows)


@pytest.fixture
def two_notes(ctx, shelf):
    write_note(shelf, "dune", "Dune", "Frank Herbert", "1965")
    write_note(shelf, "ubik", "Ubik", "Philip K. Dick", "1969")
    api.update(FakeKind, ctx)
    return ctx


def test_an_update_runs_the_gathering_verb_before_it_reads_the_storages(two_notes):
    api.update(GATHERING, two_notes)
    assert places(two_notes) == ["Dune | shelf +satchel", "Ubik | shelf +satchel"], "what the verb moved should be in the same update's index"


def test_the_gathering_verb_gets_everything_the_index_holds(two_notes):
    seen = []
    watching = {**FakeKind.verbs, "pack": Verb("Pack", lambda founds, ctx: seen.append(sorted(f.entity.title for f in founds)) or [])}
    api.update(GATHERING._replace(verbs=watching), two_notes)
    assert seen == [["Dune", "Ubik"]], "the verb should be handed every entity of the last update"


def test_what_an_update_gathered_is_one_batch_that_undo_takes_back(two_notes):
    api.update(GATHERING, two_notes)
    assert api.act(FakeKind, "undo", [], two_notes) == "Undid Pack into the satchel", "undo should name the gathering verb"
    assert places(two_notes, FakeKind) == ["Dune | shelf", "Ubik | shelf"], "undo should put back what the update gathered"


def test_an_update_that_gathers_nothing_leaves_no_batch(two_notes):
    api.update(GATHERING, two_notes)
    api.update(GATHERING, two_notes)
    api.act(FakeKind, "undo", [], two_notes)
    assert api.act(FakeKind, "undo", [], two_notes) == "Nothing to undo", "only the update that moved something should be in the journal"


def test_the_update_after_a_verb_does_not_gather(two_notes, shelf):
    write_note(shelf, "eyre", "Jane Eyre")
    api.act(GATHERING, "toss", ["batch:"], two_notes)
    assert "Jane Eyre | shelf +satchel" not in places(two_notes), "gathering belongs to an update that was asked for"


def test_a_kind_that_fails_to_gather_does_not_stop_the_update(two_notes, capsys):
    def broken(founds, ctx):
        raise OSError("disk full")

    kind = GATHERING._replace(verbs={**FakeKind.verbs, "pack": Verb("Pack", broken)})
    assert api.update(kind, two_notes) == 2, "the update should finish whatever the gathering verb does"
    assert "gather: OSError('disk full')" in capsys.readouterr().err, "the failure should be logged for worker.log"


def test_the_fake_kind_packs_and_unpacks_as_its_verbs_say():
    assert (FakeKind.verbs["pack"].run, FakeKind.verbs["pack"].undo) == (pack, unpack), "the tests above lean on the fake's pack verb"
