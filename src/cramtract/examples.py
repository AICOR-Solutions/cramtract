"""
Example documents built from type hints, so every document class of the contract can be
written, read and compared without a hand-written sample for each.

An example fills every field, optional ones included, with a small deterministic value
of the field's type: the first member of an enumeration, one element in a list, one
entry in a dictionary, an example of a nested document. A document whose
``__post_init__`` refuses such values is built with its required fields only, then
taken from the golden documents of :mod:`cramtract.testing`, then from an example
registered with :func:`example_factory`.
"""

from __future__ import annotations

import copy
import dataclasses
import functools
import importlib
import inspect
import pkgutil
import types
import typing
from dataclasses import dataclass
from enum import Enum

from typing_extensions import (
    Any,
    Callable,
    Dict,
    List,
    Mapping,
    Optional,
    Sequence,
    Tuple,
    Type,
    TypeVar,
)

import cramtract
from cramtract.document import DocumentField, JsonDocument, JsonValue
from cramtract.exceptions import ProtocolError
from cramtract.geometry import Bounds, NumberArray, Vector3
from cramtract.testing import golden_documents
from cramtract.version import CURRENT_VERSION, ProtocolVersion

ValueClass = TypeVar("ValueClass")

# %% errors


@dataclass
class NoDocumentExample(ProtocolError):
    """
    A document class of which no example can be built.
    """

    document: str
    """
    The name of the document class.
    """

    reason: str
    """
    Why the built example was refused or could not be built.
    """

    def message(self) -> str:
        return (
            f"No example of {self.document} can be built ({self.reason}); register "
            f"one with cramtract.examples.example_factory."
        )


# %% discovery


def document_classes() -> List[Type[JsonDocument]]:
    """
    :return: Every document class the package declares, abstract ones included, in a
        stable order: by module, then by name.
    """
    for module in pkgutil.walk_packages(cramtract.__path__, "cramtract."):
        importlib.import_module(module.name)
    found: set[Type[JsonDocument]] = set()
    pending: List[type] = [JsonDocument]
    while pending:
        for subclass in pending.pop().__subclasses__():
            if subclass not in found:
                found.add(subclass)
                pending.append(subclass)
    return sorted(
        (
            document_class
            for document_class in found
            if document_class.__module__.startswith("cramtract.")
        ),
        key=lambda document_class: (
            document_class.__module__,
            document_class.__qualname__,
        ),
    )


def concrete_class(document_class: Type[JsonDocument]) -> Type[JsonDocument]:
    """
    :param document_class: A document class, possibly abstract.
    :return: The class itself, or for an abstract one the first concrete class derived
        from it, in definition order.
    :raises NoDocumentExample: For an abstract class without concrete classes.
    """
    pending: List[type] = [document_class]
    while pending:
        candidate = pending.pop(0)
        if not inspect.isabstract(candidate):
            return candidate
        pending.extend(candidate.__subclasses__())
    raise NoDocumentExample(document_class.__name__, "no concrete class derives it")


# %% registered examples

FACTORIES: Dict[type, Callable[[], Any]] = {}
"""
Examples registered with :func:`example_factory`, by the class they are an example of.
"""


def example_factory(
    value_class: type,
) -> Callable[[Callable[[], ValueClass]], Callable[[], ValueClass]]:
    """
    Register the function building the example of a class that cannot be built from its
    type hints, such as a value class with its own JSON form or a document whose
    ``__post_init__`` checks its values.

    :param value_class: The class the function builds an example of.
    :return: A decorator registering the function and returning it unchanged.
    """

    def register(factory: Callable[[], ValueClass]) -> Callable[[], ValueClass]:
        FACTORIES[value_class] = factory
        return factory

    return register


@example_factory(Bounds)
def example_bounds() -> Bounds:
    """
    :return: The unit box at the origin.
    """
    return Bounds(minimum=Vector3(0.0, 0.0, 0.0), maximum=Vector3(1.0, 1.0, 1.0))


@example_factory(ProtocolVersion)
def example_protocol_version() -> ProtocolVersion:
    """
    :return: The version this package reads and writes.
    """
    return CURRENT_VERSION


# %% building


@dataclass(frozen=True)
class ExampleBuilder:
    """
    Builds the example value of a type annotation, following nested documents but never
    into a document already being built.
    """

    building: Tuple[type, ...] = ()
    """
    The document classes being built, outermost first; a field leading back to one of
    them is left empty.
    """

    def document(self, document_class: Type[JsonDocument]) -> JsonDocument:
        """
        :param document_class: A document class.
        :return: Its example.
        :raises NoDocumentExample: When no example of the class can be built.
        """
        if document_class in FACTORIES:
            return FACTORIES[document_class]()
        built = concrete_class(document_class)
        if built in FACTORIES:
            return FACTORIES[built]()
        inner = ExampleBuilder(building=self.building + (built,))
        values = inner.field_values(built)
        try:
            return built(**values)
        except (ProtocolError, ValueError, TypeError) as full_refused:
            required = inner.field_values(built, required_only=True)
            try:
                return built(**required)
            except (ProtocolError, ValueError, TypeError):
                golden = golden_example(built)
                if golden is None:
                    raise NoDocumentExample(built.__name__, str(full_refused))
                return golden

    def field_values(
        self, document_class: Type[JsonDocument], required_only: bool = False
    ) -> Dict[str, Any]:
        """
        :param document_class: A concrete document class.
        :param required_only: Whether to leave fields with a default at their default.
        :return: The example value of each declared field, by Python name.
        """
        hints = typing.get_type_hints(document_class)
        values: Dict[str, Any] = {}
        for declared in dataclasses.fields(document_class):
            if DocumentField not in declared.metadata or not declared.init:
                continue
            has_default = (
                declared.default is not dataclasses.MISSING
                or declared.default_factory is not dataclasses.MISSING
            )
            if has_default and required_only:
                continue
            if has_default and hints[declared.name] in FACTORIES:
                continue
            value = self.value(hints[declared.name], declared.name)
            if value is not EMPTY:
                values[declared.name] = value
        return values

    def value(self, annotation: Any, name: str) -> Any:
        """
        :param annotation: A field's resolved type annotation.
        :param name: The field's Python name, the example of a text.
        :return: The example value, or :data:`EMPTY` when the field leads back to a
            document being built and is to keep its default.
        """
        origin = typing.get_origin(annotation)
        arguments = typing.get_args(annotation)
        if annotation is Any:
            return name
        if origin in (typing.Union, types.UnionType):
            present = [argument for argument in arguments if argument is not type(None)]
            value = self.value(present[0], name)
            return None if value is EMPTY else value
        if origin in (list, List, Sequence):
            value = self.value(arguments[0], name)
            return [] if value is EMPTY else [value]
        if origin in (dict, Dict, Mapping):
            value = self.value(arguments[1], name)
            return {} if value is EMPTY else {self.key(arguments[0], name): value}
        return self.plain_value(annotation, name)

    def plain_value(self, annotation: Any, name: str) -> Any:
        """
        :param annotation: A type annotation that is neither a container nor a union.
        :param name: The field's Python name.
        :return: The example value of the type.
        :raises NoDocumentExample: For a value class without a registered example.
        """
        if annotation is bool:
            return True
        if annotation is int:
            return 1
        if annotation is float:
            return 0.5
        if annotation is str:
            return name
        if annotation in FACTORIES:
            return FACTORIES[annotation]()
        if isinstance(annotation, type) and issubclass(annotation, Enum):
            return next(iter(annotation))
        if isinstance(annotation, type) and issubclass(annotation, NumberArray):
            return unit_numbers(annotation)
        if isinstance(annotation, type) and issubclass(annotation, JsonDocument):
            if concrete_class(annotation) in self.building:
                return EMPTY
            return self.document(annotation)
        raise NoDocumentExample(str(annotation), "a value class without an example")

    @staticmethod
    def key(annotation: Any, name: str) -> Any:
        """
        :param annotation: The key type of a dictionary.
        :param name: The field's Python name.
        :return: The key of the dictionary's one entry.
        """
        if isinstance(annotation, type) and issubclass(annotation, Enum):
            return next(iter(annotation)).value
        return name


EMPTY = object()
"""
Stands for the value of a field leading back to a document being built.
"""


def unit_numbers(array_class: Type[NumberArray]) -> NumberArray:
    """
    :param array_class: A fixed-length number array.
    :return: The array of zeros ending in one, which makes a pose's or a quaternion's
        orientation the identity.
    """
    numbers = [0.0] * (array_class.length() - 1) + [1.0]
    return array_class(*numbers)


def value_example(value_class: Type[JsonValue]) -> JsonValue:
    """
    :param value_class: A concrete hand-written value class.
    :return: Its example: the registered one, or the unit array of a number array.
    :raises NoDocumentExample: For a value class without a registered example.
    """
    return ExampleBuilder().plain_value(value_class, value_class.__name__)


def golden_example(document_class: Type[JsonDocument]) -> Optional[JsonDocument]:
    """
    :param document_class: A concrete document class.
    :return: The first golden document of the class, read, or None when there is none.
    """
    for _, golden_class, data in golden_documents():
        if golden_class is document_class:
            return document_class.from_json(data)
    return None


def example_of(document_class: Type[JsonDocument]) -> JsonDocument:
    """
    :param document_class: A document class; for an abstract one, the example is one of
        the first concrete class derived from it.
    :return: A fresh copy of the example of the class, equal on every call.
    :raises NoDocumentExample: When no example of the class can be built.
    """
    return copy.deepcopy(built_example(document_class))


@functools.cache
def built_example(document_class: Type[JsonDocument]) -> JsonDocument:
    """
    :param document_class: A document class.
    :return: Its example, built once.
    :raises NoDocumentExample: When no example of the class can be built.
    """
    return ExampleBuilder().document(document_class)


def missing_examples() -> List[Tuple[str, str]]:
    """
    :return: The qualified name of every document class without an example and why.
    """
    missing = []
    for document_class in document_classes():
        try:
            example_of(document_class)
        except NoDocumentExample as error:
            name = f"{document_class.__module__}.{document_class.__qualname__}"
            missing.append((name, error.message()))
    return missing
