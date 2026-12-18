"""
The schema lock: the description of every document and its fingerprints.
"""

from __future__ import annotations

import copy
import json
import tomllib
from pathlib import Path

import cramtract
from cramtract.document import JsonDocument, JsonValue
from cramtract.geometry import Bounds, NumberArray
from cramtract.plan_builder import PLAN_FORMAT_VERSION
from cramtract.resolutions import Reasoning
from cramtract.schema import (
    SCHEMA_FILE,
    DocumentSchemaKey,
    FieldSchemaKey,
    SchemaBuilder,
    SchemaKey,
    TypeKind,
    TypeSchemaKey,
    ValueSchemaKey,
    check,
    classes_below,
    contract_schema,
    document_fingerprint,
    fingerprint_of,
    main,
    qualified_name,
    render_schema,
)
from cramtract.version import CONTRACT_VERSION, CURRENT_VERSION, ProtocolVersion

from .dataset.documents import ColorName, NestingDocument, OpenDocument, SampleDocument

COMMITTED_SCHEMA = Path(__file__).parents[1] / SCHEMA_FILE
"""
The schema lock committed with the code.
"""

PYPROJECT = Path(__file__).parents[1] / "pyproject.toml"
"""
The project file declaring the package version.
"""


def sample_schema() -> dict:
    """
    :return: The schema of the sample documents of the dataset.
    """
    return SchemaBuilder.of_classes([NestingDocument]).build()


def content_of(schema: dict) -> dict:
    """
    :param schema: A schema.
    :return: Its documents, enumerations, values and format versions without
        fingerprints.
    """
    content = {
        section: copy.deepcopy(schema[section])
        for section in (
            SchemaKey.DOCUMENTS,
            SchemaKey.ENUMERATIONS,
            SchemaKey.VALUES,
            SchemaKey.FORMAT_VERSIONS,
        )
    }
    for description in content[SchemaKey.DOCUMENTS].values():
        description.pop(DocumentSchemaKey.FINGERPRINT)
    return content


# %% the lock


def test_the_committed_schema_matches_the_code():
    committed = COMMITTED_SCHEMA.read_text(encoding="utf-8")
    assert committed == render_schema(
        contract_schema()
    ), "Regenerate the schema lock with: python -m cramtract.schema --write"


def test_the_schema_records_the_contract_version():
    schema = contract_schema()
    assert ProtocolVersion.from_json(schema[SchemaKey.CONTRACT_VERSION]) == (
        CONTRACT_VERSION
    )


def test_the_package_version_is_the_contract_version_with_a_patch_number():
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]
    major, minor, patch = project["version"].split(".")
    assert ProtocolVersion(major=int(major), minor=int(minor)) == CONTRACT_VERSION
    assert patch.isdigit()


def test_documents_declare_the_major_version_of_the_contract():
    assert CURRENT_VERSION.major == CONTRACT_VERSION.major


def test_the_format_versions_of_the_document_families_are_described():
    format_versions = contract_schema()[SchemaKey.FORMAT_VERSIONS]
    assert format_versions["cramtract.version.CURRENT_VERSION"] == (
        CURRENT_VERSION.to_json()
    )
    assert format_versions["cramtract.plan_builder.PLAN_FORMAT_VERSION"] == (
        PLAN_FORMAT_VERSION.to_json()
    )
    assert "cramtract.version.CONTRACT_VERSION" not in format_versions


def test_a_value_class_is_described_by_the_shape_of_its_json_form():
    values = contract_schema()[SchemaKey.VALUES]
    assert values[qualified_name(Bounds)][ValueSchemaKey.SHAPE] == [
        ["number"] * 3,
        ["number"] * 3,
    ]
    assert values[qualified_name(ProtocolVersion)][ValueSchemaKey.SHAPE] == "string"
    assert ValueSchemaKey.SHAPE not in values[qualified_name(NumberArray)]


def test_every_document_and_value_class_of_the_package_is_described():
    schema = contract_schema()
    documents = {
        qualified_name(document_class)
        for document_class in classes_below(JsonDocument)
        if document_class.__module__.startswith("cramtract.")
    }
    values = {
        qualified_name(value_class)
        for value_class in classes_below(JsonValue)
        if value_class.__module__.startswith("cramtract.")
        and not issubclass(value_class, JsonDocument)
    }
    assert set(schema[SchemaKey.DOCUMENTS]) == documents
    assert set(schema[SchemaKey.VALUES]) == values
    assert "cramtract.document.JsonDocument" not in schema[SchemaKey.DOCUMENTS]


def test_the_schema_of_the_package_does_not_change_between_builds():
    assert render_schema(contract_schema()) == render_schema(
        SchemaBuilder.of_package(cramtract).build()
    )


def test_the_enumerations_of_the_tooling_modules_are_not_described():
    enumerations = contract_schema()[SchemaKey.ENUMERATIONS]
    assert not [
        name
        for name in enumerations
        if name.startswith(("cramtract.schema.", "cramtract.compatibility."))
    ]


# %% descriptions


def test_a_field_is_described_by_its_key_type_and_whether_it_is_required():
    fields = sample_schema()[SchemaKey.DOCUMENTS][qualified_name(SampleDocument)][
        DocumentSchemaKey.FIELDS
    ]
    assert fields["title"] == {
        FieldSchemaKey.LEGACY_KEYS: ["heading"],
        FieldSchemaKey.REQUIRED: True,
        FieldSchemaKey.TYPE: {TypeSchemaKey.KIND: TypeKind.STR},
    }
    assert fields["count"][FieldSchemaKey.REQUIRED] is False
    assert fields["count"][FieldSchemaKey.DEFAULT] is None
    assert fields["ratio"][FieldSchemaKey.DEFAULT] == 1.0
    assert fields["enabled"][FieldSchemaKey.DEFAULT] is False
    assert fields["count"][FieldSchemaKey.TYPE] == {
        TypeSchemaKey.KIND: TypeKind.OPTIONAL,
        TypeSchemaKey.ITEM: {TypeSchemaKey.KIND: TypeKind.INT},
    }
    assert fields["color"][FieldSchemaKey.TYPE][TypeSchemaKey.ITEM] == {
        TypeSchemaKey.KIND: TypeKind.ENUMERATION,
        TypeSchemaKey.NAME: qualified_name(ColorName),
    }
    assert fields["poses"][FieldSchemaKey.TYPE] == {
        TypeSchemaKey.KIND: TypeKind.LIST,
        TypeSchemaKey.ITEM: {
            TypeSchemaKey.KIND: TypeKind.VALUE,
            TypeSchemaKey.NAME: "cramtract.geometry.Pose",
        },
    }
    assert fields["table"][FieldSchemaKey.TYPE] == {
        TypeSchemaKey.KIND: TypeKind.DICTIONARY,
        TypeSchemaKey.ITEM: {
            TypeSchemaKey.KIND: TypeKind.LIST,
            TypeSchemaKey.ITEM: {TypeSchemaKey.KIND: TypeKind.FLOAT},
        },
    }
    assert fields["children"][FieldSchemaKey.TYPE][TypeSchemaKey.ITEM] == {
        TypeSchemaKey.KIND: TypeKind.DOCUMENT,
        TypeSchemaKey.NAME: qualified_name(SampleDocument),
    }
    assert fields["anything"][FieldSchemaKey.TYPE] == {TypeSchemaKey.KIND: TypeKind.ANY}


def test_nested_documents_enumerations_and_values_are_described_too():
    schema = sample_schema()
    assert set(schema[SchemaKey.DOCUMENTS]) == {
        qualified_name(NestingDocument),
        qualified_name(SampleDocument),
        qualified_name(OpenDocument),
    }
    assert schema[SchemaKey.ENUMERATIONS] == {
        qualified_name(ColorName): {"members": ["blue", "red"]}
    }
    assert schema[SchemaKey.VALUES] == {
        "cramtract.geometry.Pose": {
            "abstract": False,
            "length": 7,
            "shape": ["number"] * 7,
        }
    }


def test_a_document_says_whether_it_keeps_undeclared_keys():
    documents = sample_schema()[SchemaKey.DOCUMENTS]
    assert documents[qualified_name(OpenDocument)][DocumentSchemaKey.EXTENSION]
    assert not documents[qualified_name(SampleDocument)][DocumentSchemaKey.EXTENSION]


def test_an_abstract_document_names_its_kinds():
    description = contract_schema()[SchemaKey.DOCUMENTS][qualified_name(Reasoning)]
    assert description[DocumentSchemaKey.ABSTRACT] is True
    assert description[DocumentSchemaKey.KINDS] == sorted(
        qualified_name(kind) for kind in Reasoning.__subclasses__()
    )


def test_an_enumeration_lists_the_values_of_its_members():
    enumerations = contract_schema()[SchemaKey.ENUMERATIONS]
    assert enumerations["cramtract.resolutions.ReasoningKey"] == {"members": ["source"]}


# %% fingerprints


def test_the_fingerprint_of_the_whole_covers_every_description():
    schema = sample_schema()
    assert schema[SchemaKey.FINGERPRINT] == fingerprint_of(content_of(schema))


def test_a_document_fingerprint_changes_when_a_nested_document_changes():
    content = content_of(sample_schema())
    nesting = qualified_name(NestingDocument)
    before = document_fingerprint(nesting, content)
    fields = content[SchemaKey.DOCUMENTS][qualified_name(OpenDocument)][
        DocumentSchemaKey.FIELDS
    ]
    fields["title"][FieldSchemaKey.REQUIRED] = False
    assert document_fingerprint(nesting, content) != before


def test_a_document_fingerprint_changes_when_a_nested_enumeration_changes():
    content = content_of(sample_schema())
    sample = qualified_name(SampleDocument)
    before = document_fingerprint(sample, content)
    content[SchemaKey.ENUMERATIONS][qualified_name(ColorName)]["members"].append(
        "green"
    )
    assert document_fingerprint(sample, content) != before


def test_a_document_fingerprint_ignores_documents_it_does_not_nest():
    content = content_of(sample_schema())
    open_document = qualified_name(OpenDocument)
    before = document_fingerprint(open_document, content)
    fields = content[SchemaKey.DOCUMENTS][qualified_name(SampleDocument)][
        DocumentSchemaKey.FIELDS
    ]
    fields["title"][FieldSchemaKey.REQUIRED] = False
    assert document_fingerprint(open_document, content) == before


# %% command line


def test_the_check_passes_for_a_current_file(tmp_path):
    path = tmp_path / "schema.json"
    assert main(["--write", "--file", str(path)]) == 0
    assert main(["--check", "--file", str(path)]) == 0
    assert path.read_text(encoding="utf-8") == render_schema(contract_schema())


def test_the_check_fails_for_a_missing_file(tmp_path):
    assert main(["--check", "--file", str(tmp_path / "absent.json")]) == 1


def test_the_check_explains_how_the_file_differs_from_the_code(tmp_path):
    schema = contract_schema()
    stale = copy.deepcopy(schema)
    reasoning = stale[SchemaKey.DOCUMENTS][qualified_name(Reasoning)]
    reasoning[DocumentSchemaKey.FIELDS]["retired"] = {
        FieldSchemaKey.LEGACY_KEYS: [],
        FieldSchemaKey.REQUIRED: False,
        FieldSchemaKey.TYPE: {TypeSchemaKey.KIND: TypeKind.STR},
    }
    path = tmp_path / "schema.json"
    path.write_text(render_schema(stale), encoding="utf-8")
    lines = check(path, schema)
    assert any("'retired'" in line and "removed" in line for line in lines)
    assert "--write" in lines[-1]


def test_the_check_names_a_changed_contract_version(tmp_path):
    schema = contract_schema()
    stale = dict(schema, **{SchemaKey.CONTRACT_VERSION: "0.9"})
    path = tmp_path / "schema.json"
    path.write_text(render_schema(stale), encoding="utf-8")
    assert any("contract_version" in line for line in check(path, schema))


def test_the_schema_is_printed_without_options(capsys):
    assert main([]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed[SchemaKey.FINGERPRINT] == contract_schema()[SchemaKey.FINGERPRINT]
