"""
Sorting the differences between two schemas into breaking and additive changes, and the
version step each needs.
"""

from __future__ import annotations

import copy
import json

import pytest
from typing_extensions import Any, Dict, List, Optional

from cramtract.compatibility import (
    ChangeKind,
    CompatibilityReport,
    SchemaChange,
    SchemaComparison,
    VersionStep,
    main,
    required_step,
    step_is_sufficient,
)
from cramtract.schema import contract_schema, render_schema
from cramtract.version import ProtocolVersion

DOCUMENT = "sample.Robot"
"""
The name of the document of the synthetic schemas.
"""

ENUMERATION = "sample.Arm"
"""
The name of the enumeration of the synthetic schemas.
"""


def field(
    kind: str = "str", required: bool = True, legacy_keys: List[str] = ()
) -> Dict[str, Any]:
    """
    :return: The description of a field of a primitive type.
    """
    return {
        "legacy_keys": sorted(legacy_keys),
        "required": required,
        "type": {"kind": kind},
    }


def schema(
    fields: Optional[Dict[str, Any]] = None,
    members: List[str] = ("left", "right"),
    extension: bool = False,
    version: str = "1.0",
) -> Dict[str, Any]:
    """
    :return: A schema of one document with the given fields and one enumeration with the
        given members.
    """
    if fields is None:
        fields = {"name": field(), "speed": field("float", required=False)}
    return {
        "format": 1,
        "contract_version": version,
        "fingerprint": "",
        "documents": {
            DOCUMENT: {
                "abstract": False,
                "extension": extension,
                "fields": fields,
                "fingerprint": "",
            }
        },
        "enumerations": {ENUMERATION: {"members": list(members)}},
        "values": {"sample.Pose": {"abstract": False, "length": 7}},
    }


def value_shape(shape: Any) -> Dict[str, Any]:
    """
    :return: The base schema with a value class written in the given shape.
    """
    base = schema()
    base["values"]["sample.Version"] = {"abstract": False, "shape": shape}
    return base


def format_version(version: str) -> Dict[str, Any]:
    """
    :return: The base schema with a document family of the given format version.
    """
    return {**schema(), "format_versions": {"sample.ROBOT_FORMAT": version}}


changed = schema
"""
The base schema with some arguments of :func:`schema` changed, for readability.
"""


def kinds_of(old: Dict[str, Any], new: Dict[str, Any]) -> List[ChangeKind]:
    """
    :return: The kinds of the changes from ``old`` to ``new``.
    """
    return [change.kind for change in SchemaComparison(old=old, new=new).changes()]


# %% classification


def test_identical_schemas_have_no_changes():
    assert SchemaComparison(old=schema(), new=schema()).changes() == []


def test_the_contract_schema_compared_with_itself_has_no_changes():
    current = contract_schema()
    assert SchemaComparison(old=current, new=copy.deepcopy(current)).changes() == []


BREAKING_CASES = {
    "document removed": (schema(), {**schema(), "documents": {}}, "removed"),
    "enumeration removed": (schema(), {**schema(), "enumerations": {}}, "removed"),
    "value removed": (schema(), {**schema(), "values": {}}, "removed"),
    "enumeration member removed": (schema(), changed(members=["left"]), '"right"'),
    "key removed": (schema(), changed(fields={"name": field()}), "removed"),
    "type changed": (
        schema(),
        changed(fields={"name": field("int"), "speed": field("float", False)}),
        "type changed from str to int",
    ),
    "required made optional": (
        schema(),
        changed(fields={"name": field(required=False), "speed": field("float", False)}),
        "required made optional",
    ),
    "key renamed with its old key as legacy key": (
        schema(),
        changed(
            fields={
                "title": field(legacy_keys=["name"]),
                "speed": field("float", False),
            }
        ),
        "renamed from 'name'",
    ),
    "optional made required": (
        schema(),
        changed(fields={"name": field(), "speed": field("float")}),
        "optional made required",
    ),
    "required key added": (
        schema(),
        changed(
            fields={
                "name": field(),
                "speed": field("float", False),
                "arm": field(),
            }
        ),
        "added as required",
    ),
    "key renamed without its old key": (
        schema(),
        changed(fields={"title": field(), "speed": field("float", False)}),
        "removed",
    ),
    "legacy key removed": (
        changed(fields={"name": field(legacy_keys=["label"])}),
        changed(fields={"name": field()}),
        "legacy key 'label' removed",
    ),
    "default changed": (
        changed(
            fields={"name": field(), "speed": dict(field("float", False), default=1.0)}
        ),
        changed(
            fields={"name": field(), "speed": dict(field("float", False), default=2.0)}
        ),
        "default changed from 1.0 to 2.0",
    ),
    "JSON form of a value changed": (
        value_shape("string"),
        value_shape({"major": "number", "minor": "number"}),
        "JSON form changed",
    ),
    "format version given a new major": (
        format_version("1.3"),
        format_version("2.0"),
        "1.3 -> 2.0",
    ),
    "format version removed": (format_version("1.3"), schema(), "removed"),
    "undeclared keys no longer kept": (
        changed(extension=True),
        schema(),
        "keeps undeclared keys",
    ),
}


@pytest.mark.parametrize(
    "old, new, fragment", BREAKING_CASES.values(), ids=BREAKING_CASES.keys()
)
def test_a_breaking_change_is_classified_as_breaking(old, new, fragment):
    changes = SchemaComparison(old=old, new=new).changes()
    breaking = [change for change in changes if change.kind == ChangeKind.BREAKING]
    assert breaking, changes
    assert any(fragment in change.describe() for change in breaking), changes


ADDITIVE_CASES = {
    "document added": (
        schema(),
        {
            **schema(),
            "documents": {**schema()["documents"], "sample.Gripper": {"fields": {}}},
        },
        "added",
    ),
    "enumeration added": (
        schema(),
        {
            **schema(),
            "enumerations": {**schema()["enumerations"], "sample.Hand": {}},
        },
        "added",
    ),
    "enumeration member added": (
        schema(),
        changed(members=["left", "right", "both"]),
        '"both" added',
    ),
    "optional key added": (
        schema(),
        changed(
            fields={
                "name": field(),
                "speed": field("float", False),
                "arm": field(required=False),
            }
        ),
        "added as optional",
    ),
    "legacy key added": (
        schema(),
        changed(
            fields={
                "name": field(legacy_keys=["label"]),
                "speed": field("float", False),
            }
        ),
        "legacy key 'label' added",
    ),
    "undeclared keys kept": (schema(), changed(extension=True), "keeps undeclared"),
    "format version given a new minor": (
        format_version("1.3"),
        format_version("1.4"),
        "1.3 -> 1.4",
    ),
    "format version added": (schema(), format_version("1.0"), "added"),
}


@pytest.mark.parametrize(
    "old, new, fragment", ADDITIVE_CASES.values(), ids=ADDITIVE_CASES.keys()
)
def test_an_additive_change_is_classified_as_additive(old, new, fragment):
    changes = SchemaComparison(old=old, new=new).changes()
    assert changes
    assert all(change.kind == ChangeKind.ADDITIVE for change in changes), changes
    assert any(fragment in change.describe() for change in changes), changes


def test_renaming_a_key_is_reported_once_as_a_change_of_its_field():
    old = schema()
    old["enumerations"]["sample.RobotKey"] = {"members": ["name", "speed"]}
    new = changed(
        fields={"title": field(legacy_keys=["name"]), "speed": field("float", False)}
    )
    new["enumerations"]["sample.RobotKey"] = {"members": ["speed", "title"]}
    changes = SchemaComparison(old=old, new=new).changes()
    assert [change.kind for change in changes] == [ChangeKind.BREAKING], changes
    assert "renamed from 'name'" in changes[0].description


def test_a_removed_member_of_an_enumeration_a_field_holds_is_breaking():
    old = changed(
        fields={
            "name": field(),
            "arm": {**field(), "type": {"kind": "enum", "name": "sample.ArmKey"}},
        }
    )
    old["enumerations"]["sample.ArmKey"] = {"members": ["left", "right"]}
    new = copy.deepcopy(old)
    new["enumerations"]["sample.ArmKey"] = {"members": ["left"]}
    assert kinds_of(old, new) == [ChangeKind.BREAKING]


def test_a_renamed_key_whose_type_changed_is_still_breaking():
    new = changed(
        fields={
            "title": field("int", legacy_keys=["name"]),
            "speed": field("float", False),
        }
    )
    changes = SchemaComparison(old=schema(), new=new).changes()
    assert [change.kind for change in changes] == [
        ChangeKind.BREAKING,
        ChangeKind.BREAKING,
    ]
    assert any("type changed" in change.description for change in changes)


def test_a_nested_type_change_is_breaking():
    old = changed(fields={"poses": {**field(), "type": {"kind": "list", "item": {}}}})
    old["documents"][DOCUMENT]["fields"]["poses"]["type"]["item"] = {
        "kind": "value",
        "name": "sample.Pose",
    }
    new = copy.deepcopy(old)
    new["documents"][DOCUMENT]["fields"]["poses"]["type"]["item"] = {
        "kind": "optional",
        "item": {"kind": "value", "name": "sample.Pose"},
    }
    changes = SchemaComparison(old=old, new=new).changes()
    assert [change.kind for change in changes] == [ChangeKind.BREAKING]
    assert "list[value sample.Pose] to list[optional[value sample.Pose]]" in (
        changes[0].description
    )


def test_breaking_changes_are_listed_first():
    new = changed(
        fields={"name": field(), "arm": field(required=False)}, members=["left"]
    )
    kinds = kinds_of(schema(), new)
    assert kinds == sorted(kinds, key=lambda kind: kind != ChangeKind.BREAKING)
    assert set(kinds) == {ChangeKind.BREAKING, ChangeKind.ADDITIVE}


# %% versions


@pytest.mark.parametrize(
    "kinds, step",
    [
        ([], VersionStep.NONE),
        ([ChangeKind.ADDITIVE], VersionStep.MINOR),
        ([ChangeKind.ADDITIVE, ChangeKind.BREAKING], VersionStep.MAJOR),
    ],
)
def test_the_most_severe_change_decides_the_version_step(kinds, step):
    report = CompatibilityReport(
        changes=[SchemaChange(kind, "subject", "what") for kind in kinds],
        old_version=ProtocolVersion(major=1, minor=0),
        new_version=ProtocolVersion(major=1, minor=0),
    )
    assert required_step(report.changes) == step == report.step()


@pytest.mark.parametrize(
    "step, old, new, sufficient",
    [
        (VersionStep.NONE, "1.0", "1.0", True),
        (VersionStep.NONE, "1.3", "1.2", True),
        (VersionStep.MINOR, "1.0", "1.0", False),
        (VersionStep.MINOR, "1.0", "1.1", True),
        (VersionStep.MINOR, "1.4", "2.0", True),
        (VersionStep.MINOR, "1.4", "1.3", False),
        (VersionStep.MAJOR, "1.0", "1.1", False),
        (VersionStep.MAJOR, "1.0", "1.9", False),
        (VersionStep.MAJOR, "1.3", "2.0", True),
        (VersionStep.MAJOR, "2.0", "1.9", False),
    ],
)
def test_the_version_step_must_cover_the_changes(step, old, new, sufficient):
    assert (
        step_is_sufficient(
            step, ProtocolVersion.from_json(old), ProtocolVersion.from_json(new)
        )
        is sufficient
    )


def test_the_report_takes_the_versions_the_schemas_record():
    report = CompatibilityReport.of(
        schema(), changed(members=["left", "right", "both"], version="1.1")
    )
    assert report.old_version == ProtocolVersion(major=1, minor=0)
    assert report.new_version == ProtocolVersion(major=1, minor=1)
    assert report.sufficient()


def test_versions_given_explicitly_win_over_the_recorded_ones():
    report = CompatibilityReport.of(
        schema(),
        changed(members=["left"], version="2.0"),
        new_version=ProtocolVersion(major=1, minor=1),
    )
    assert report.step() == VersionStep.MAJOR
    assert not report.sufficient()


def test_the_report_says_which_version_step_is_missing():
    report = CompatibilityReport.of(schema(), changed(members=["left"]))
    lines = report.lines()
    assert "Breaking changes: 1" in lines
    assert any('member "right" removed' in line for line in lines)
    assert "need a new major version" in lines[-1]
    assert "is not one" in lines[-1]


# %% command line


def write(path, content: Dict[str, Any]):
    """
    :return: The path, after writing ``content`` to it as a schema file.
    """
    path.write_text(render_schema(content), encoding="utf-8")
    return str(path)


def test_the_command_fails_when_a_breaking_change_keeps_the_major_version(
    tmp_path, capsys
):
    old = write(tmp_path / "old.json", schema())
    new = write(tmp_path / "new.json", changed(fields={"name": field()}))
    assert main([old, new, "--version-old", "1.0", "--version-new", "1.1"]) == 1
    assert "removed" in capsys.readouterr().out


def test_the_command_passes_when_a_breaking_change_bumps_the_major_version(tmp_path):
    old = write(tmp_path / "old.json", schema())
    new = write(tmp_path / "new.json", changed(fields={"name": field()}))
    assert main([old, new, "--version-old", "1.0", "--version-new", "2.0"]) == 0


def test_the_command_fails_when_an_addition_keeps_the_version(tmp_path):
    old = write(tmp_path / "old.json", schema())
    new = write(tmp_path / "new.json", changed(members=["left", "right", "both"]))
    assert main([old, new]) == 1
    assert main([old, new, "--version-new", "1.1"]) == 0


def test_the_command_passes_without_changes(tmp_path, capsys):
    old = write(tmp_path / "old.json", schema())
    assert main([old, old]) == 0
    assert "No change" in capsys.readouterr().out


def test_the_command_refuses_a_malformed_version(tmp_path):
    old = write(tmp_path / "old.json", schema())
    with pytest.raises(SystemExit):
        main([old, old, "--version-new", "two"])


def test_the_command_reads_the_committed_schema(tmp_path):
    current = write(tmp_path / "current.json", contract_schema())
    assert json.loads((tmp_path / "current.json").read_text(encoding="utf-8"))
    assert main([current, current]) == 0
