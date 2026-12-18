"""
Every document class of the contract survives being written and read back: an example
built from its type hints is written as JSON text, read strictly and compared.
"""

from __future__ import annotations

import inspect
import json

import pytest

from cramtract.document import JsonDocument
from cramtract.examples import (
    FACTORIES,
    ExampleBuilder,
    NoDocumentExample,
    document_classes,
    example_factory,
    example_of,
    missing_examples,
)
from cramtract.geometry import Pose
from cramtract.resolutions import PerceptionReasoning, Reasoning
from cramtract.testing import (
    assert_round_trip,
    golden_documents,
    read_strictly,
    reading_class,
)

DOCUMENT_CLASSES = document_classes()
"""
Every document class the package declares.
"""


def class_name(document_class: type) -> str:
    """
    :return: The qualified name of a document class, the id of its test.
    """
    return f"{document_class.__module__}.{document_class.__qualname__}"


def test_the_package_declares_documents_of_every_module_that_crosses_the_boundary():
    modules = {document_class.__module__ for document_class in DOCUMENT_CLASSES}
    assert {
        "cramtract.bundle.scene",
        "cramtract.live_messages",
        "cramtract.plan_builder",
        "cramtract.questions",
        "cramtract.site",
    } <= modules
    assert len(DOCUMENT_CLASSES) >= 200


def test_every_document_class_has_an_example():
    assert missing_examples() == []


@pytest.mark.parametrize("document_class", DOCUMENT_CLASSES, ids=class_name)
def test_an_example_of_the_document_is_written_and_read_back_identically(
    document_class: type[JsonDocument],
):
    document = example_of(document_class)
    written = document.to_json()
    text = json.dumps(written, allow_nan=False)
    read = document_class.from_json(json.loads(text))
    assert read == document
    assert json.loads(json.dumps(read.to_json())) == json.loads(text)
    assert_round_trip(document)


@pytest.mark.parametrize("document_class", DOCUMENT_CLASSES, ids=class_name)
def test_an_example_of_the_document_is_read_strictly(
    document_class: type[JsonDocument],
):
    document = example_of(document_class)
    reader = reading_class(type(document))
    assert read_strictly(reader, json.loads(json.dumps(document.to_json()))) == document


def test_examples_fill_optional_fields_so_their_conversion_is_tested_too():
    written = example_of(PerceptionReasoning).to_json()
    assert written
    assert all(value is not None for value in written.values())


def test_an_example_is_built_the_same_every_time_and_belongs_to_the_caller():
    first = example_of(PerceptionReasoning)
    assert first == example_of(PerceptionReasoning)
    assert first is not example_of(PerceptionReasoning)


def test_the_example_of_an_abstract_document_is_one_of_a_concrete_class():
    assert inspect.isabstract(Reasoning)
    example = example_of(Reasoning)
    assert isinstance(example, Reasoning) and not inspect.isabstract(type(example))
    assert Reasoning.from_json(example.to_json(), strict=True) == example


def test_a_document_refusing_generated_values_takes_its_golden_document():
    golden = {
        name: (document_class, data)
        for name, document_class, data in golden_documents()
    }
    document_class, data = golden["live/marker_topic_request"]
    assert example_of(document_class) == document_class.from_json(data)


def test_a_value_class_without_an_example_is_named():
    class Unknown:
        pass

    with pytest.raises(NoDocumentExample, match="example_factory"):
        ExampleBuilder().value(Unknown, "unknown")


def test_a_registered_example_replaces_the_generated_one():
    pose = Pose(1.0, 2.0, 3.0, 0.0, 0.0, 0.0, 1.0)
    example_factory(Pose)(lambda: pose)
    try:
        assert ExampleBuilder().value(Pose, "pose") == pose
    finally:
        del FACTORIES[Pose]
