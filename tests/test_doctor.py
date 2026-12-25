from __future__ import annotations

import urllib.error

import pytest

from hoard import _doctor, api
from hoard.testing import FakeKind


def statuses(report):
    return {check.name: check.status for check in report.checks}


def test_doctor_passes_on_this_machine(ctx):
    report = api.doctor(FakeKind, ctx)
    assert report.ok, f"doctor should pass where FTS5 exists: {report.lines()}"
    assert statuses(report)["fts5"] == "ok", "FTS5 should be found"


@pytest.mark.parametrize(
    "missing, check, status, ok",
    [
        ("fts5_available", "fts5", "fail", False),
        ("trigram_available", "trigram", "warn", True),
    ],
)
def test_doctor_grades_missing_sqlite_features(ctx, mocker, missing, check, status, ok):
    mocker.patch(f"hoard._doctor.{missing}", return_value=False)
    report = api.doctor(FakeKind, ctx)
    assert statuses(report)[check] == status, f"a missing {check} should be a {status}"
    assert report.ok is ok, f"a missing {check} should {'not ' if ok else ''}fail doctor"


def values(report):
    return {check.name: check.value for check in report.checks}


def test_doctor_names_the_workflow_version_a_build_wrote(ctx, mocker):
    mocker.patch("hoard._built.workflow_version", return_value="0.3.0")
    assert values(api.doctor(FakeKind, ctx))[FakeKind.name] == "0.3.0", "an installed workflow should say which build of the kind it is"


def test_doctor_in_a_checkout_names_no_workflow_version(ctx):
    assert FakeKind.name not in values(api.doctor(FakeKind, ctx)), "without a build there is no workflow version to report"


def test_doctor_reports_each_storage_root(ctx, satchel):
    satchel.rmdir()
    report = statuses(api.doctor(FakeKind, ctx))
    assert report["storage shelf"] == "ok", "a mounted root should be fine"
    assert report["storage satchel"] == "warn", "an unmounted root should be a warning, not a failure"


def test_doctor_warns_about_an_unconfigured_storage(context_with):
    report = api.doctor(FakeKind, context_with())
    shelf = next(c for c in report.checks if c.name == "storage shelf")
    assert (shelf.status, shelf.value) == ("warn", "no folder configured (fake_shelf)"), (
        "a storage without roots should name the setting to fill in"
    )


def test_doctor_lines_align_status_name_and_value():
    report = _doctor.Report(
        (
            _doctor.Check("python", "3.9.6", "ok"),
            _doctor.Check("fts5", "missing", "fail"),
            _doctor.Check("embeddings server", "http://e:8081", "ok"),
        )
    )
    assert report.lines() == [
        "ok    python           3.9.6",
        "FAIL  fts5             missing",
        "ok    embeddings server http://e:8081",
    ], "lines should be readable in a terminal, with a space after even the longest name"


def test_doctor_never_prints_an_api_key(ctx):
    report = api.doctor(FakeKind, ctx._replace(config={**ctx.config, "hoard_chat_key": "secret"}), settings=[("hoard_chat_key", "Chat server API key")])
    assert "secret" not in "\n".join(report.lines()), "a key should be reported as set, never shown"


@pytest.mark.parametrize(
    "reply, status, value",
    [
        ({"data": [{"id": "qwen"}]}, "ok", "http://m:8080 · qwen"),
        (urllib.error.URLError("refused"), "warn", "http://m:8080 not reachable: refused"),
    ],
)
def test_doctor_checks_each_configured_model_server(ctx, replies, reply, status, value):
    replies(reply)
    report = api.doctor(FakeKind, ctx._replace(config={**ctx.config, "hoard_chat_url": "http://m:8080"}))
    (check,) = [c for c in report.checks if c.name == "chat server"]
    assert (check.status, check.value) == (status, value), "doctor should say whether the model server answers"
