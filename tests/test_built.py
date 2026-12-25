from __future__ import annotations

import json
import os

import pytest

from hoard import _built


def written(tmp_path, content: str):
    path = tmp_path / "version.json"
    path.write_text(content, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "content, expected, why",
    [
        (json.dumps({"hoard": "1.14.0", "shelf": "0.3.0"}), "0.3.0", "the workflow's version is the one that is not hoard's"),
        (json.dumps({"hoard": "1.14.0", "shelf": "0.3.0+pr7.abc1234"}), "0.3.0+pr7.abc1234", "a test build's label is kept"),
        (json.dumps({"hoard": "1.14.0"}), "", "a file that names hoard alone tells no workflow version"),
        (json.dumps(["0.3.0"]), "", "a file of another shape tells nothing"),
        ("not json", "", "a broken file tells nothing"),
    ],
)
def test_the_workflow_version_a_build_wrote(tmp_path, content, expected, why):
    assert _built.workflow_version(written(tmp_path, content)) == expected, why


def test_a_checkout_has_no_built_version(tmp_path):
    assert _built.workflow_version(tmp_path / "version.json") == "", "without a build there should be no version to tell"


def test_the_build_writes_its_versions_beside_the_package():
    folder, name = os.path.split(_built.beside_the_package())
    assert name == "version.json", "the kernel should read the file hoard.build writes"
    assert folder == os.path.dirname(_built.package()), "which lies beside the hoard package in the bundle"
