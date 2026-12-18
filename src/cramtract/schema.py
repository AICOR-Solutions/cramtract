"""
The schema lock: a machine-readable description of every document, enumeration and
hand-written value of the contract, with fingerprints, like the md5 sum of a ROS message.

The description is committed as ``schema/cramtract.schema.json``. Run
``python -m cramtract.schema --write`` after changing a document and
``python -m cramtract.schema --check`` to see whether the committed file is current.
"""

from __future__ import annotations

import argparse
import ast
import dataclasses
import hashlib
import importlib
import inspect
import json
import pkgutil
import sys
import types
from dataclasses import dataclass, field
from enum import Enum, StrEnum
from pathlib import Path

from typing_extensions import Any, Dict, Iterable, List, Optional, Set, Type

import cramtract
from cramtract.document import (
    AnyConverter,
    DictionaryConverter,
    DocumentLayout,
    EnumConverter,
    JsonDocument,
    JsonValue,
    JsonValueConverter,
    ListConverter,
    OptionalConverter,
    PrimitiveConverter,
    ValueConverter,
)
from cramtract.exceptions import UnsupportedFieldType
from cramtract.geometry import NumberArray
from cramtract.version import CONTRACT_VERSION, ProtocolVersion

SCHEMA_FORMAT = 1
"""
The version of the layout of the schema file itself.
"""

TOOLING_MODULES = frozenset(
    {
        "cramtract.schema",
        "cramtract.compatibility",
        "cramtract.examples",
        "cramtract.testing",
    }
)
"""
Modules of the package that check the contract instead of belonging to it; their
enumerations are not described.
"""

SCHEMA_FILE = Path("schema") / "cramtract.schema.json"
"""
Where the schema lock lives, relative to the repository root.
"""

# %% keys


class SchemaKey(StrEnum):
    """
    The top-level keys of the schema file.
    """

    FORMAT = "format"
    """
    The version of the layout of the schema file, see :data:`SCHEMA_FORMAT`.
    """

    CONTRACT_VERSION = "contract_version"
    """
    The contract version the description belongs to; not part of the fingerprint.
    """

    FINGERPRINT = "fingerprint"
    """
    The sha256 sum of the whole description.
    """

    DOCUMENTS = "documents"
    """
    Every document class by its qualified name.
    """

    ENUMERATIONS = "enumerations"
    """
    Every enumeration by its qualified name.
    """

    VALUES = "values"
    """
    Every hand-written value class by its qualified name.
    """

    FORMAT_VERSIONS = "format_versions"
    """
    The format version of every document family, such as the scene bundle's, by the
    qualified name of the constant holding it.
    """


class DocumentSchemaKey(StrEnum):
    """
    The keys describing one document class.
    """

    ABSTRACT = "abstract"
    """
    Whether the class is only read through one of its kinds.
    """

    KINDS = "kinds"
    """
    The qualified names of the direct subclasses of an abstract document.
    """

    EXTENSION = "extension"
    """
    Whether the document keeps the keys it does not declare.
    """

    FIELDS = "fields"
    """
    The declared fields by their JSON key.
    """

    FINGERPRINT = "fingerprint"
    """
    The sha256 sum of the document's description and of everything it nests.
    """


class FieldSchemaKey(StrEnum):
    """
    The keys describing one field of a document.
    """

    DEFAULT = "default"
    """
    The JSON form of the value an optional field takes when its key is missing; absent
    for a required field.
    """

    LEGACY_KEYS = "legacy_keys"
    """
    Keys earlier formats used for the field, sorted.
    """

    REQUIRED = "required"
    """
    Whether the key must be present because the field has no default.
    """

    TYPE = "type"
    """
    The description of the field's type.
    """


class TypeSchemaKey(StrEnum):
    """
    The keys describing a type.
    """

    KIND = "kind"
    """
    The kind of the type, see :class:`TypeKind`.
    """

    ITEM = "item"
    """
    The type of the content of an optional value, a list or a dictionary.
    """

    NAME = "name"
    """
    The qualified name of an enumeration, a document or a value class.
    """


class TypeKind(StrEnum):
    """
    The kinds of types a document field holds.
    """

    ANY = "any"
    BOOL = "bool"
    INT = "int"
    FLOAT = "float"
    STR = "str"
    OPTIONAL = "optional"
    LIST = "list"
    DICTIONARY = "dict"
    ENUMERATION = "enum"
    DOCUMENT = "document"
    VALUE = "value"


class EnumerationSchemaKey(StrEnum):
    """
    The keys describing one enumeration.
    """

    MEMBERS = "members"
    """
    The values of the members, sorted; the JSON form of each member.
    """


class ValueSchemaKey(StrEnum):
    """
    The keys describing one hand-written value class.
    """

    ABSTRACT = "abstract"
    """
    Whether the class only serves as a base of other value classes.
    """

    LENGTH = "length"
    """
    How many numbers a fixed-length number array holds, if the value is one.
    """

    SHAPE = "shape"
    """
    The shape of the JSON form of an example of a concrete value class, see
    :func:`json_shape`.
    """


# %% helpers


def qualified_name(cls: type) -> str:
    """
    :param cls: A class.
    :return: Its module path and qualified name, the name the schema knows it by.
    """
    return f"{cls.__module__}.{cls.__qualname__}"


def qualified_name_of_contract_version() -> str:
    """
    :return: The qualified name of :data:`~cramtract.version.CONTRACT_VERSION`, which
        is recorded on its own rather than as a format version.
    """
    return "cramtract.version.CONTRACT_VERSION"


def canonical_json(description: Any) -> str:
    """
    :param description: A JSON-serializable description.
    :return: Its JSON text with sorted keys and no whitespace, the text fingerprints are
        computed over.
    """
    return json.dumps(
        description, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


def json_shape(value: Any) -> Any:
    """
    :param value: A decoded JSON value.
    :return: Its shape: objects and arrays as they are, every other value replaced by
        the name of its JSON type, so the shape changes when the form of the value
        does but not when the example's numbers or text do.
    """
    if isinstance(value, dict):
        return {key: json_shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_shape(item) for item in value]
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    return "string"


def module_versions(module: types.ModuleType) -> Dict[str, ProtocolVersion]:
    """
    :param module: A module of the package.
    :return: The format versions the module declares, the module-level constants it
        assigns a :class:`~cramtract.version.ProtocolVersion` to, by qualified name;
        versions it only imports are left to the module declaring them.
    """
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    names = [
        target.id
        for statement in tree.body
        if isinstance(statement, ast.Assign)
        for target in statement.targets
        if isinstance(target, ast.Name)
    ]
    return {
        f"{module.__name__}.{name}": getattr(module, name)
        for name in names
        if isinstance(getattr(module, name, None), ProtocolVersion)
    }


def fingerprint_of(description: Any) -> str:
    """
    :param description: A JSON-serializable description.
    :return: The sha256 sum of its canonical JSON text, in hexadecimal.
    """
    return hashlib.sha256(canonical_json(description).encode("utf-8")).hexdigest()


def render_schema(schema: Dict[str, Any]) -> str:
    """
    :param schema: A schema description.
    :return: The text of the schema file: sorted keys, indented, ending in a newline.
    """
    return json.dumps(schema, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def classes_below(base: type) -> Iterable[type]:
    """
    :param base: A class.
    :return: Every class derived from it, directly or not.
    """
    for derived in base.__subclasses__():
        yield derived
        yield from classes_below(derived)


def belongs_to(cls: type, package: str) -> bool:
    """
    :param cls: A class.
    :param package: The name of a package.
    :return: Whether the class is declared at module or class level of a module of the
        package that is not a tooling module.
    """
    module = cls.__module__
    return (
        (module == package or module.startswith(package + "."))
        and module not in TOOLING_MODULES
        and "<locals>" not in cls.__qualname__
    )


def import_package(package: types.ModuleType) -> None:
    """
    Import every module of a package, so every class it declares exists.

    :param package: The package.
    """
    for module in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
        if module.name not in TOOLING_MODULES:
            importlib.import_module(module.name)


# %% description


@dataclass
class SchemaBuilder:
    """
    Describes a set of document classes, enumerations and value classes; whatever their
    fields refer to is described as well.
    """

    documents: Dict[str, Type[JsonDocument]]
    """
    The document classes described, by qualified name.
    """

    enumerations: Dict[str, Type[Enum]]
    """
    The enumerations described, by qualified name.
    """

    values: Dict[str, Type[JsonValue]]
    """
    The hand-written value classes described, by qualified name.
    """

    format_versions: Dict[str, ProtocolVersion] = field(default_factory=dict)
    """
    The format versions of the document families, by the qualified name of their
    constant; the contract version itself is not one of them.
    """

    @classmethod
    def of_classes(cls, classes: Iterable[type]) -> SchemaBuilder:
        """
        :param classes: Document classes, value classes and enumerations.
        :return: The builder describing them.
        """
        builder = cls(documents={}, enumerations={}, values={})
        for described in classes:
            builder.add(described)
        return builder

    @classmethod
    def of_package(cls, package: types.ModuleType) -> SchemaBuilder:
        """
        :param package: A package declaring documents, such as :mod:`cramtract`.
        :return: The builder describing every document class, value class and
            enumeration the package declares.
        """
        import_package(package)
        bases = (JsonDocument, JsonValue, Enum)
        builder = cls.of_classes(
            declared
            for base in bases
            for declared in classes_below(base)
            if belongs_to(declared, package.__name__) and declared not in bases
        )
        for name, module in sorted(sys.modules.items()):
            if (
                name == package.__name__ or name.startswith(package.__name__ + ".")
            ) and name not in TOOLING_MODULES:
                builder.format_versions.update(module_versions(module))
        builder.format_versions.pop(qualified_name_of_contract_version(), None)
        return builder

    def add(self, described: type) -> None:
        """
        Describe a class and, for a document, everything its fields refer to.

        :param described: A document class, value class or enumeration.
        """
        name = qualified_name(described)
        if issubclass(described, Enum):
            self.enumerations[name] = described
        elif issubclass(described, JsonDocument):
            if name in self.documents:
                return
            self.documents[name] = described
            for field_layout in DocumentLayout.of(described).fields:
                self.add_referenced(field_layout.converter)
            if inspect.isabstract(described):
                for kind in described.__subclasses__():
                    self.add(kind)
        elif issubclass(described, JsonValue):
            self.values[name] = described

    def add_referenced(self, converter: ValueConverter) -> None:
        """
        :param converter: The converter of a field; the classes it reads are described.
        """
        if isinstance(converter, EnumConverter):
            self.add(converter.enumeration)
        elif isinstance(converter, JsonValueConverter):
            self.add(converter.value_class)
        elif isinstance(
            converter, (OptionalConverter, ListConverter, DictionaryConverter)
        ):
            self.add_referenced(
                converter.inner
                if isinstance(converter, OptionalConverter)
                else converter.item
            )

    def type_of(
        self, document: str, field_name: str, converter: ValueConverter
    ) -> Dict[str, Any]:
        """
        :param document: The name of the document holding the field, for errors.
        :param field_name: The Python name of the field, for errors.
        :param converter: The converter of the field's values.
        :return: The description of the type the converter reads.
        :raises UnsupportedFieldType: For a converter the schema does not know.
        """
        if isinstance(converter, AnyConverter):
            return {TypeSchemaKey.KIND: TypeKind.ANY}
        if isinstance(converter, PrimitiveConverter):
            return {TypeSchemaKey.KIND: TypeKind(converter.primitive.__name__)}
        if isinstance(converter, EnumConverter):
            return {
                TypeSchemaKey.KIND: TypeKind.ENUMERATION,
                TypeSchemaKey.NAME: qualified_name(converter.enumeration),
            }
        if isinstance(converter, JsonValueConverter):
            kind = (
                TypeKind.DOCUMENT
                if issubclass(converter.value_class, JsonDocument)
                else TypeKind.VALUE
            )
            return {
                TypeSchemaKey.KIND: kind,
                TypeSchemaKey.NAME: qualified_name(converter.value_class),
            }
        containers = {
            OptionalConverter: TypeKind.OPTIONAL,
            ListConverter: TypeKind.LIST,
            DictionaryConverter: TypeKind.DICTIONARY,
        }
        if type(converter) in containers:
            inner = (
                converter.inner
                if isinstance(converter, OptionalConverter)
                else converter.item
            )
            return {
                TypeSchemaKey.KIND: containers[type(converter)],
                TypeSchemaKey.ITEM: self.type_of(document, field_name, inner),
            }
        raise UnsupportedFieldType(document, field_name, type(converter).__name__)

    def describe_document(self, document_class: Type[JsonDocument]) -> Dict[str, Any]:
        """
        :param document_class: A document class.
        :return: Its description without fingerprint.
        """
        layout = DocumentLayout.of(document_class)
        declared = {
            declaration.name: declaration
            for declaration in dataclasses.fields(document_class)
        }
        fields = {}
        for field_layout in layout.fields:
            description = {
                FieldSchemaKey.LEGACY_KEYS: sorted(
                    field_layout.declaration.legacy_keys
                ),
                FieldSchemaKey.REQUIRED: field_layout.required,
                FieldSchemaKey.TYPE: self.type_of(
                    document_class.__name__, field_layout.name, field_layout.converter
                ),
            }
            if not field_layout.required:
                description[FieldSchemaKey.DEFAULT] = default_json(
                    declared[field_layout.name], field_layout.converter
                )
            fields[field_layout.declaration.key] = description
        description: Dict[str, Any] = {
            DocumentSchemaKey.ABSTRACT: inspect.isabstract(document_class),
            DocumentSchemaKey.EXTENSION: layout.extension is not None,
            DocumentSchemaKey.FIELDS: fields,
        }
        if inspect.isabstract(document_class):
            description[DocumentSchemaKey.KINDS] = sorted(
                qualified_name(kind) for kind in document_class.__subclasses__()
            )
        return description

    @staticmethod
    def describe_enumeration(enumeration: Type[Enum]) -> Dict[str, Any]:
        """
        :param enumeration: An enumeration.
        :return: Its description: the JSON values of its members.
        """
        return {
            EnumerationSchemaKey.MEMBERS: sorted(
                (member.value for member in enumeration), key=canonical_json
            )
        }

    @staticmethod
    def describe_value(value_class: Type[JsonValue]) -> Dict[str, Any]:
        """
        :param value_class: A hand-written value class.
        :return: Its description: whether it is abstract, the length of a fixed-length
            number array, and the shape of the JSON form of an example of a concrete
            class.
        """
        from cramtract.examples import value_example

        description: Dict[str, Any] = {
            ValueSchemaKey.ABSTRACT: inspect.isabstract(value_class)
        }
        if inspect.isabstract(value_class):
            return description
        if issubclass(value_class, NumberArray):
            description[ValueSchemaKey.LENGTH] = value_class.length()
        written = json.loads(json.dumps(value_example(value_class).to_json()))
        description[ValueSchemaKey.SHAPE] = json_shape(written)
        return description

    def build(self, contract_version: str = CONTRACT_VERSION.to_json()) -> Dict:
        """
        :param contract_version: The contract version recorded in the description.
        :return: The schema: every class described, each document with the fingerprint
            of itself and everything it nests, and the fingerprint of the whole.
        """
        documents = {
            name: self.describe_document(document_class)
            for name, document_class in self.documents.items()
        }
        enumerations = {
            name: self.describe_enumeration(enumeration)
            for name, enumeration in self.enumerations.items()
        }
        values = {
            name: self.describe_value(value_class)
            for name, value_class in self.values.items()
        }
        format_versions = {
            name: version.to_json() for name, version in self.format_versions.items()
        }
        content = json.loads(
            canonical_json(
                {
                    SchemaKey.DOCUMENTS: documents,
                    SchemaKey.ENUMERATIONS: enumerations,
                    SchemaKey.VALUES: values,
                    SchemaKey.FORMAT_VERSIONS: format_versions,
                }
            )
        )
        whole = fingerprint_of(content)
        for name, description in content[SchemaKey.DOCUMENTS].items():
            description[DocumentSchemaKey.FINGERPRINT] = document_fingerprint(
                name, content
            )
        return {
            SchemaKey.FORMAT: SCHEMA_FORMAT,
            SchemaKey.CONTRACT_VERSION: contract_version,
            SchemaKey.FINGERPRINT: whole,
            **content,
        }


def default_json(declaration: dataclasses.Field, converter: ValueConverter) -> Any:
    """
    :param declaration: The dataclass field of an optional document field.
    :param converter: The converter of the field's values.
    :return: The JSON form of the field's default, as a reader decodes it.
    """
    if declaration.default is not dataclasses.MISSING:
        default = declaration.default
    else:
        default = declaration.default_factory()
    if default is None:
        return None
    return json.loads(json.dumps(converter.write(default)))


# %% fingerprints


def type_names(description: Dict[str, Any]) -> Set[str]:
    """
    :param description: A type description.
    :return: The qualified names of the documents, enumerations and values it refers to.
    """
    if TypeSchemaKey.ITEM in description:
        return type_names(description[TypeSchemaKey.ITEM])
    if TypeSchemaKey.NAME in description:
        return {description[TypeSchemaKey.NAME]}
    return set()


def referenced_names(description: Dict[str, Any]) -> Set[str]:
    """
    :param description: A document, enumeration or value description.
    :return: The qualified names of the documents, enumerations and values its fields
        and kinds refer to.
    """
    names: Set[str] = set(description.get(DocumentSchemaKey.KINDS, ()))
    for field_description in description.get(DocumentSchemaKey.FIELDS, {}).values():
        names.update(type_names(field_description[FieldSchemaKey.TYPE]))
    return names


def document_fingerprint(name: str, content: Dict[str, Any]) -> str:
    """
    :param name: The qualified name of a document in ``content``.
    :param content: The documents, enumerations and values of a schema, without
        fingerprints.
    :return: The sha256 sum over the document's description and the descriptions of
        every document, enumeration and value it nests, directly or not.
    """
    sections = (SchemaKey.DOCUMENTS, SchemaKey.ENUMERATIONS, SchemaKey.VALUES)
    closure: Dict[str, Dict[str, Any]] = {section: {} for section in sections}
    pending = [name]
    while pending:
        current = pending.pop()
        for section in sections:
            if current in content[section] and current not in closure[section]:
                described = {
                    key: value
                    for key, value in content[section][current].items()
                    if key != DocumentSchemaKey.FINGERPRINT
                }
                closure[section][current] = described
                pending.extend(referenced_names(described))
    return fingerprint_of({"root": name, **closure})


def contract_schema(contract_version: str = CONTRACT_VERSION.to_json()) -> Dict:
    """
    :param contract_version: The contract version recorded in the description.
    :return: The schema of every document of :mod:`cramtract`.
    """
    return SchemaBuilder.of_package(cramtract).build(contract_version)


# %% command line


def repository_root() -> Optional[Path]:
    """
    :return: The root of the checkout this module runs from, where ``schema/`` lives;
        None when the module is installed rather than run from a checkout.
    """
    root = Path(__file__).resolve().parents[2]
    if not (root / "pyproject.toml").exists() or not (root / "src").is_dir():
        return None
    return root


def check(path: Path, schema: Dict[str, Any]) -> List[str]:
    """
    :param path: The committed schema file.
    :param schema: The schema of the code.
    :return: The lines explaining how the file differs from the code; empty when the
        file is current.
    """
    from cramtract.compatibility import SchemaComparison

    if not path.exists():
        return [f"{path} does not exist."]
    committed_text = path.read_text(encoding="utf-8")
    if committed_text == render_schema(schema):
        return []
    committed = json.loads(committed_text)
    lines = [f"{path} does not match the code."]
    changes = SchemaComparison(old=committed, new=schema).changes()
    lines.extend(f"  {change.describe()}" for change in changes)
    for key in (SchemaKey.FORMAT, SchemaKey.CONTRACT_VERSION):
        if committed.get(key) != schema[key]:
            lines.append(
                f"  {key} is {committed.get(key)!r} in the file, "
                f"{schema[key]!r} in the code."
            )
    if len(lines) == 1:
        lines.append("  Only the layout or the fingerprints of the file differ.")
    lines.append("Regenerate it with: python -m cramtract.schema --write")
    return lines


def main(arguments: Optional[List[str]] = None) -> int:
    """
    Print the schema, write it to the schema file or check the schema file.

    :param arguments: The command line arguments, ``sys.argv`` by default.
    :return: The exit status: 1 when ``--check`` finds the file out of date.
    """
    parser = argparse.ArgumentParser(
        prog="python -m cramtract.schema",
        description="Describe every cramtract document, or write or check the lock.",
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--write", action="store_true", help="write the schema file")
    action.add_argument(
        "--check",
        action="store_true",
        help="exit with status 1 when the schema file differs from the code",
    )
    parser.add_argument(
        "--file",
        type=Path,
        default=None,
        help=(
            f"the schema file, {SCHEMA_FILE.as_posix()} of the checkout this module "
            "runs from by default; required when cramtract is installed rather than "
            "run from a checkout"
        ),
    )
    options = parser.parse_args(arguments)
    root = repository_root()
    if options.file is None and root is None and (options.write or options.check):
        parser.error("cramtract is not run from a checkout: name the file with --file")
    path = options.file or (root or Path.cwd()) / SCHEMA_FILE
    schema = contract_schema()
    if options.write:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_schema(schema), encoding="utf-8", newline="\n")
        print(f"Wrote {path}")
        return 0
    if options.check:
        problems = check(path, schema)
        print("\n".join(problems) if problems else f"{path} matches the code.")
        return 1 if problems else 0
    sys.stdout.write(render_schema(schema))
    return 0


if __name__ == "__main__":
    sys.exit(main())
