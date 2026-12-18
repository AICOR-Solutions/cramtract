"""
The conformance kit other repositories test their documents with: golden documents that
conform, and assertions that refuse a document not of the contract with a message a
person can act on.
"""

from __future__ import annotations

import copy
from dataclasses import replace

import pytest

from cramtract.bundle.scene import SceneDescription
from cramtract.examples import document_classes, example_of
from cramtract.live_messages import JointRequest
from cramtract.plan_builder import PlanDocument
from cramtract.questions import QueryAnswer
from cramtract.resolutions import RuleReasoning
from cramtract.robot_task import RobotTask
from cramtract.version import UNVERSIONED
from cramtract.testing import (
    GOLDEN_DOCUMENTS,
    assert_conforms,
    assert_round_trip,
    differences,
    golden_documents,
    read_strictly,
)

GOLDEN = list(golden_documents())
"""
Every golden document with its class and JSON.
"""


@pytest.mark.parametrize(
    "name, document_class, data", GOLDEN, ids=[name for name, _, _ in GOLDEN]
)
def test_every_golden_document_conforms_and_survives_a_round_trip(
    name, document_class, data
):
    document = assert_conforms(data, document_class)
    assert isinstance(document, document_class)
    assert_round_trip(document)


def test_golden_documents_have_unique_names_and_classes_of_the_contract():
    names = [golden.name for golden in GOLDEN_DOCUMENTS]
    assert len(names) == len(set(names))
    assert {golden.document_class for golden in GOLDEN_DOCUMENTS} <= set(
        document_classes()
    )


def test_every_document_family_has_a_golden_document():
    families = {name.split("/")[0] for name, _, _ in GOLDEN}
    assert {
        "scene",
        "index",
        "live",
        "plan_builder",
        "questions",
        "resolutions",
        "query_steps",
        "stored_runs",
        "statecharts",
        "collision_checks",
        "robot_profile",
        "site",
        "laboratory",
    } <= families


def test_golden_documents_are_fresh_on_every_call():
    first = next(golden_documents())[2]
    first["changed"] = True
    assert "changed" not in next(golden_documents())[2]


def test_a_document_with_an_undeclared_key_is_refused_by_name():
    data = {**RobotTask(robot="pr2", task="pick_milk").to_json(), "speed": 2}
    with pytest.raises(AssertionError, match="no RobotTask.*speed"):
        assert_conforms(data, RobotTask)


def test_a_document_without_a_required_key_is_refused_by_name():
    with pytest.raises(AssertionError, match="no JointRequest.*position"):
        assert_conforms({"joint": "torso_lift_joint"}, JointRequest)


def test_a_document_with_a_value_of_the_wrong_type_is_refused_with_its_path():
    data = {"joint": "torso_lift_joint", "position": "high"}
    with pytest.raises(AssertionError, match="position"):
        assert_conforms(data, JointRequest)


def test_a_document_another_class_reads_is_refused():
    with pytest.raises(AssertionError, match="no SceneDescription"):
        assert_conforms(RobotTask(robot="pr2", task="pick").to_json(), SceneDescription)


def test_a_document_in_an_earlier_form_names_each_key_written_otherwise():
    golden = dict((name, data) for name, _, data in GOLDEN)["scene/recorded_cell"]
    earlier = {
        ("fps" if key == "framesPerSecond" else key): value
        for key, value in golden.items()
    }
    with pytest.raises(AssertionError) as raised:
        assert_conforms(earlier, SceneDescription)
    message = str(raised.value)
    assert "fps: given, not written back" in message
    assert "framesPerSecond: written, not given" in message


def test_null_values_conform_as_the_keys_a_writer_leaves_out():
    data = {"robot": "pr2", "task": "pick_milk", "environment": None}
    assert assert_conforms(data, RobotTask) == RobotTask(robot="pr2", task="pick_milk")


def test_null_values_inside_free_form_values_conform():
    data = next(data for name, _, data in GOLDEN if name == "questions/query_answer")
    data = copy.deepcopy(data)
    row = data["rows"][0]
    row[next(iter(row))] = None
    assert_conforms(data, QueryAnswer)


def test_a_kind_of_an_abstract_document_conforms_as_written():
    reasoning = RuleReasoning(case="cylinder_1", case_kind="Cylinder")
    assert assert_conforms(reasoning.to_json(), RuleReasoning) == reasoning


def test_defaults_left_out_of_a_document_are_reported_as_written_back():
    data = {"joint": "torso_lift_joint", "position": 0.1}
    with pytest.raises(AssertionError, match="final: written, not given"):
        assert_conforms(data, JointRequest)


def test_a_document_holding_infinity_is_no_json():
    request = JointRequest(joint="torso_lift_joint", position=0.1)
    request.position = float("inf")
    with pytest.raises(AssertionError, match="no JSON"):
        assert_round_trip(request)


def test_a_document_changed_on_reading_does_not_survive_a_round_trip():
    plan = replace(example_of(PlanDocument), format_version=UNVERSIONED)
    with pytest.raises(AssertionError, match="read back writes other JSON"):
        assert_round_trip(plan)


def test_differences_name_the_path_of_each_change():
    given = {"a": [1, {"b": True}], "c": "x"}
    written = copy.deepcopy(given)
    written["a"][1]["b"] = 1
    written["d"] = 2
    assert differences(given, written) == [
        "a[1].b: True given, 1 written",
        "d: written, not given",
    ]


def test_reading_strictly_refuses_what_a_tolerant_reader_drops():
    data = {"robot": "pr2", "task": "pick_milk", "speed": 2}
    assert RobotTask.from_json(data) == RobotTask(robot="pr2", task="pick_milk")
    with pytest.raises(Exception, match="speed"):
        read_strictly(RobotTask, data)
