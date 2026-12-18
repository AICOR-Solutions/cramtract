"""
Compare two schema locks and decide which version step a change needs.

Every difference is breaking or additive. A breaking change removes or changes something
a reader relies on and needs a new major contract version; an additive change only adds
and needs at least a new minor version. Run
``python -m cramtract.compatibility OLD NEW`` on two schema files.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from typing_extensions import Any, Dict, List, Optional, Set

from cramtract.exceptions import MalformedProtocolVersion
from cramtract.schema import (
    DocumentSchemaKey,
    EnumerationSchemaKey,
    FieldSchemaKey,
    SchemaKey,
    TypeSchemaKey,
    ValueSchemaKey,
    type_names,
)
from cramtract.version import ProtocolVersion

# %% changes


class ChangeKind(StrEnum):
    """
    How a difference between two schemas affects readers.
    """

    BREAKING = "breaking"
    """
    A reader of the old schema misreads or refuses documents of the new one, or the
    other way round.
    """

    ADDITIVE = "additive"
    """
    The new schema only adds: readers of the old one read every new document that
    holds only what they know, and drop the keys they do not know. A new enumeration
    member or a new kind of an abstract document is additive too, but a reader of the
    old schema refuses, with an error naming the value, a document that uses it; it
    never misreads one.
    """


class VersionStep(StrEnum):
    """
    The smallest version change a set of differences needs.
    """

    NONE = "none"
    MINOR = "minor"
    MAJOR = "major"


@dataclass(frozen=True)
class SchemaChange:
    """
    One difference between two schemas.
    """

    kind: ChangeKind
    """
    Whether the difference breaks readers.
    """

    subject: str
    """
    What changed, such as a document, a key of a document or an enumeration.
    """

    description: str
    """
    What happened to the subject, as a sentence fragment.
    """

    def describe(self) -> str:
        """
        :return: The line a person reads about this change.
        """
        return f"[{self.kind}] {self.subject}: {self.description}"


def render_type(description: Dict[str, Any]) -> str:
    """
    :param description: A type description of a schema.
    :return: Its short form, such as ``list[optional[cramtract.geometry.Pose]]``.
    """
    kind = description[TypeSchemaKey.KIND]
    if TypeSchemaKey.ITEM in description:
        return f"{kind}[{render_type(description[TypeSchemaKey.ITEM])}]"
    if TypeSchemaKey.NAME in description:
        return f"{kind} {description[TypeSchemaKey.NAME]}"
    return kind


# %% comparison


@dataclass
class SchemaComparison:
    """
    The differences between an old and a new schema.
    """

    old: Dict[str, Any]
    """
    The schema of the earlier contract.
    """

    new: Dict[str, Any]
    """
    The schema of the later contract.
    """

    found: List[SchemaChange] = field(default_factory=list)
    """
    The differences found so far.
    """

    held: Set[str] = field(default_factory=set)
    """
    The qualified names of the types a field of either schema holds, see
    :meth:`field_types`.
    """

    def changes(self) -> List[SchemaChange]:
        """
        :return: Every difference, breaking ones first, each group in name order.
        """
        self.found = []
        self.held = self.field_types()
        self.compare_section(SchemaKey.DOCUMENTS, "document", self.compare_document)
        self.compare_section(
            SchemaKey.ENUMERATIONS, "enumeration", self.compare_enumeration
        )
        self.compare_section(SchemaKey.VALUES, "value", self.compare_value)
        self.compare_section(
            SchemaKey.FORMAT_VERSIONS, "format version", self.compare_format_version
        )
        return sorted(
            self.found,
            key=lambda change: (change.kind != ChangeKind.BREAKING, change.subject),
        )

    def field_types(self) -> Set[str]:
        """
        :return: The qualified names of the enumerations, documents and values a field
            of a document of either schema holds.
        """
        names: Set[str] = set()
        for schema in (self.old, self.new):
            for document in schema.get(SchemaKey.DOCUMENTS, {}).values():
                for described in document.get(DocumentSchemaKey.FIELDS, {}).values():
                    names.update(type_names(described[FieldSchemaKey.TYPE]))
        return names

    def note(self, kind: ChangeKind, subject: str, description: str) -> None:
        """
        Record a difference.

        :param kind: Whether it breaks readers.
        :param subject: What changed.
        :param description: What happened to it.
        """
        self.found.append(SchemaChange(kind, subject, description))

    def compare_section(self, section: SchemaKey, noun: str, compare: Any) -> None:
        """
        :param section: The section of the schemas to compare.
        :param noun: What the section holds, for the subjects of changes.
        :param compare: Compares the old and the new description of a name present in
            both schemas.
        """
        old = self.old.get(section, {})
        new = self.new.get(section, {})
        for name in sorted(old.keys() - new.keys()):
            self.note(ChangeKind.BREAKING, f"{noun} {name}", "removed")
        for name in sorted(new.keys() - old.keys()):
            self.note(ChangeKind.ADDITIVE, f"{noun} {name}", "added")
        for name in sorted(old.keys() & new.keys()):
            compare(f"{noun} {name}", old[name], new[name])

    def compare_document(
        self, subject: str, old: Dict[str, Any], new: Dict[str, Any]
    ) -> None:
        """
        :param subject: The document compared.
        :param old: Its old description.
        :param new: Its new description.
        """
        self.compare_flag(
            subject,
            "abstract",
            old.get(DocumentSchemaKey.ABSTRACT, False),
            new.get(DocumentSchemaKey.ABSTRACT, False),
            breaking_when_set=True,
        )
        self.compare_flag(
            subject,
            "keeps undeclared keys",
            old.get(DocumentSchemaKey.EXTENSION, False),
            new.get(DocumentSchemaKey.EXTENSION, False),
            breaking_when_set=False,
        )
        old_kinds = set(old.get(DocumentSchemaKey.KINDS, ()))
        new_kinds = set(new.get(DocumentSchemaKey.KINDS, ()))
        for kind in sorted(old_kinds - new_kinds):
            self.note(ChangeKind.BREAKING, subject, f"kind {kind} removed")
        for kind in sorted(new_kinds - old_kinds):
            self.note(ChangeKind.ADDITIVE, subject, f"kind {kind} added")
        self.compare_fields(
            subject,
            old.get(DocumentSchemaKey.FIELDS, {}),
            new.get(DocumentSchemaKey.FIELDS, {}),
        )

    def compare_flag(
        self, subject: str, flag: str, old: bool, new: bool, breaking_when_set: bool
    ) -> None:
        """
        :param subject: The document compared.
        :param flag: What the flag says about the document.
        :param old: The old value of the flag.
        :param new: The new value of the flag.
        :param breaking_when_set: Whether setting the flag breaks readers; clearing it
            then is additive, and the other way round.
        """
        if old == new:
            return
        breaking = new if breaking_when_set else old
        kind = ChangeKind.BREAKING if breaking else ChangeKind.ADDITIVE
        self.note(kind, subject, f"{flag}: {old} -> {new}")

    def compare_fields(
        self, subject: str, old: Dict[str, Any], new: Dict[str, Any]
    ) -> None:
        """
        :param subject: The document whose fields are compared.
        :param old: Its old fields by key.
        :param new: Its new fields by key.
        """
        matched_old = set()
        for key in sorted(new):
            legacy = new[key].get(FieldSchemaKey.LEGACY_KEYS, [])
            previous = self.previous_key(key, legacy, old, new)
            field_subject = f"{subject} key {key!r}"
            if previous is None:
                if new[key].get(FieldSchemaKey.REQUIRED, False):
                    self.note(ChangeKind.BREAKING, field_subject, "added as required")
                else:
                    self.note(ChangeKind.ADDITIVE, field_subject, "added as optional")
                continue
            matched_old.add(previous)
            if previous != key:
                self.note(
                    ChangeKind.BREAKING,
                    field_subject,
                    f"renamed from {previous!r}: new readers still read it as a legacy "
                    f"key, but writers now write {key!r}, which readers of the old "
                    f"schema do not know",
                )
            self.compare_field(field_subject, old[previous], new[key], previous)
        for key in sorted(old.keys() - matched_old):
            self.note(
                ChangeKind.BREAKING,
                f"{subject} key {key!r}",
                "removed (a renamed key keeps its old name as a legacy key)",
            )

    @staticmethod
    def previous_key(
        key: str, legacy: List[str], old: Dict[str, Any], new: Dict[str, Any]
    ) -> Optional[str]:
        """
        :param key: A key of the new document.
        :param legacy: Its legacy keys.
        :param old: The old fields by key.
        :param new: The new fields by key.
        :return: The old key the field had: the same key, or a legacy key the old
            document used and the new one no longer declares; None for a new field.
        """
        if key in old:
            return key
        for candidate in legacy:
            if candidate in old and candidate not in new:
                return candidate
        return None

    def compare_field(
        self, subject: str, old: Dict[str, Any], new: Dict[str, Any], previous: str
    ) -> None:
        """
        :param subject: The key compared.
        :param old: The old description of the field.
        :param new: The new description of the field.
        :param previous: The key the field had in the old document.
        """
        old_type = old[FieldSchemaKey.TYPE]
        new_type = new[FieldSchemaKey.TYPE]
        if old_type != new_type:
            self.note(
                ChangeKind.BREAKING,
                subject,
                f"type changed from {render_type(old_type)} to {render_type(new_type)}",
            )
        old_required = old.get(FieldSchemaKey.REQUIRED, False)
        new_required = new.get(FieldSchemaKey.REQUIRED, False)
        if not old_required and new_required:
            self.note(ChangeKind.BREAKING, subject, "optional made required")
        if old_required and not new_required:
            self.note(
                ChangeKind.BREAKING,
                subject,
                "required made optional: writers may leave it out, which readers of "
                "the old schema refuse",
            )
        if (
            FieldSchemaKey.DEFAULT in old
            and FieldSchemaKey.DEFAULT in new
            and old[FieldSchemaKey.DEFAULT] != new[FieldSchemaKey.DEFAULT]
        ):
            self.note(
                ChangeKind.BREAKING,
                subject,
                f"default changed from {json.dumps(old[FieldSchemaKey.DEFAULT])} to "
                f"{json.dumps(new[FieldSchemaKey.DEFAULT])}",
            )
        old_legacy = set(old.get(FieldSchemaKey.LEGACY_KEYS, ()))
        new_legacy = set(new.get(FieldSchemaKey.LEGACY_KEYS, ())) - {previous}
        for legacy in sorted(old_legacy - new_legacy):
            self.note(ChangeKind.BREAKING, subject, f"legacy key {legacy!r} removed")
        for legacy in sorted(new_legacy - old_legacy):
            self.note(ChangeKind.ADDITIVE, subject, f"legacy key {legacy!r} added")

    def compare_enumeration(
        self, subject: str, old: Dict[str, Any], new: Dict[str, Any]
    ) -> None:
        """
        The members of an enumeration of keys, named ``...Key`` and held by no field,
        are the keys of a document; the comparison of the document's fields covers
        them, including a key renamed with its old key kept as a legacy key, which is
        reported once, as a change of the field.

        :param subject: The enumeration compared.
        :param old: Its old description.
        :param new: Its new description.
        """
        name = subject.removeprefix("enumeration ")
        if name.endswith("Key") and name not in self.held:
            return
        old_members = {
            json.dumps(member) for member in old.get(EnumerationSchemaKey.MEMBERS, [])
        }
        new_members = {
            json.dumps(member) for member in new.get(EnumerationSchemaKey.MEMBERS, [])
        }
        for member in sorted(old_members - new_members):
            self.note(ChangeKind.BREAKING, subject, f"member {member} removed")
        for member in sorted(new_members - old_members):
            self.note(ChangeKind.ADDITIVE, subject, f"member {member} added")

    def compare_value(
        self, subject: str, old: Dict[str, Any], new: Dict[str, Any]
    ) -> None:
        """
        :param subject: The hand-written value class compared.
        :param old: Its old description.
        :param new: Its new description.
        """
        self.compare_flag(
            subject,
            "abstract",
            old.get(ValueSchemaKey.ABSTRACT, False),
            new.get(ValueSchemaKey.ABSTRACT, False),
            breaking_when_set=True,
        )
        old_shape = old.get(ValueSchemaKey.SHAPE)
        new_shape = new.get(ValueSchemaKey.SHAPE)
        if old_shape is not None and new_shape is not None and old_shape != new_shape:
            self.note(
                ChangeKind.BREAKING,
                subject,
                f"JSON form changed from {json.dumps(old_shape)} to "
                f"{json.dumps(new_shape)}",
            )
        old_length = old.get(ValueSchemaKey.LENGTH)
        new_length = new.get(ValueSchemaKey.LENGTH)
        if old_length != new_length:
            self.note(
                ChangeKind.BREAKING,
                subject,
                f"length changed from {old_length} to {new_length}",
            )

    def compare_format_version(self, subject: str, old: str, new: str) -> None:
        """
        :param subject: The format version compared.
        :param old: Its old value, such as ``1.2``.
        :param new: Its new value.
        """
        if old == new:
            return
        old_version = ProtocolVersion.from_json(old)
        new_version = ProtocolVersion.from_json(new)
        later_minor = (
            new_version.major == old_version.major
            and new_version.minor > old_version.minor
        )
        if later_minor:
            self.note(ChangeKind.ADDITIVE, subject, f"{old} -> {new}")
        else:
            self.note(
                ChangeKind.BREAKING,
                subject,
                f"{old} -> {new}, which readers of the old version refuse",
            )


# %% versions


def required_step(changes: List[SchemaChange]) -> VersionStep:
    """
    :param changes: The differences between two schemas.
    :return: A new major version for a breaking change, else a new minor version for
        an additive change, else none.
    """
    kinds = {change.kind for change in changes}
    if ChangeKind.BREAKING in kinds:
        return VersionStep.MAJOR
    if ChangeKind.ADDITIVE in kinds:
        return VersionStep.MINOR
    return VersionStep.NONE


def step_is_sufficient(
    step: VersionStep, old: ProtocolVersion, new: ProtocolVersion
) -> bool:
    """
    :param step: The version step the changes need.
    :param old: The contract version of the old schema.
    :param new: The contract version of the new schema.
    :return: Whether going from ``old`` to ``new`` is at least that step.
    """
    if step == VersionStep.MAJOR:
        return new.major > old.major
    if step == VersionStep.MINOR:
        return new.major > old.major or (
            new.major == old.major and new.minor > old.minor
        )
    return True


@dataclass
class CompatibilityReport:
    """
    The differences between two schemas and whether the version step covers them.
    """

    changes: List[SchemaChange]
    """
    Every difference, breaking ones first.
    """

    old_version: ProtocolVersion
    """
    The contract version of the old schema.
    """

    new_version: ProtocolVersion
    """
    The contract version of the new schema.
    """

    @classmethod
    def of(
        cls,
        old: Dict[str, Any],
        new: Dict[str, Any],
        old_version: Optional[ProtocolVersion] = None,
        new_version: Optional[ProtocolVersion] = None,
    ) -> CompatibilityReport:
        """
        :param old: The old schema.
        :param new: The new schema.
        :param old_version: The old contract version, the one ``old`` records if None.
        :param new_version: The new contract version, the one ``new`` records if None.
        :return: The report comparing them.
        """
        if old_version is None:
            old_version = ProtocolVersion.from_json(old[SchemaKey.CONTRACT_VERSION])
        if new_version is None:
            new_version = ProtocolVersion.from_json(new[SchemaKey.CONTRACT_VERSION])
        return cls(
            changes=SchemaComparison(old=old, new=new).changes(),
            old_version=old_version,
            new_version=new_version,
        )

    def step(self) -> VersionStep:
        """
        :return: The smallest version step the changes need.
        """
        return required_step(self.changes)

    def sufficient(self) -> bool:
        """
        :return: Whether the version step from old to new covers the changes.
        """
        return step_is_sufficient(self.step(), self.old_version, self.new_version)

    def lines(self) -> List[str]:
        """
        :return: The report a person reads.
        """
        old_version = self.old_version.to_json()
        new_version = self.new_version.to_json()
        lines = [f"Contract version {old_version} -> {new_version}"]
        for kind in ChangeKind:
            selected = [change for change in self.changes if change.kind == kind]
            lines.append(f"{kind.capitalize()} changes: {len(selected)}")
            lines.extend(
                f"  {change.subject}: {change.description}" for change in selected
            )
        step = self.step()
        if step == VersionStep.NONE:
            lines.append("No change; any version is fine.")
        elif self.sufficient():
            lines.append(f"The changes need a new {step} version; the version is fine.")
        else:
            lines.append(
                f"The changes need a new {step} version, "
                f"but {old_version} -> {new_version} is not one."
            )
        return lines


# %% command line


def read_version(text: str) -> ProtocolVersion:
    """
    :param text: A version given on the command line, such as ``1.2``.
    :return: The version.
    :raises argparse.ArgumentTypeError: When the text is not a version.
    """
    try:
        return ProtocolVersion.from_json(text)
    except MalformedProtocolVersion as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def main(arguments: Optional[List[str]] = None) -> int:
    """
    Compare two schema files and check the version step.

    :param arguments: The command line arguments, ``sys.argv`` by default.
    :return: The exit status: 1 when the version step does not cover the changes.
    """
    parser = argparse.ArgumentParser(
        prog="python -m cramtract.compatibility",
        description="Classify the differences between two cramtract schema files.",
    )
    parser.add_argument("old", type=Path, help="the schema file of the base")
    parser.add_argument("new", type=Path, help="the schema file of the change")
    parser.add_argument(
        "--version-old",
        type=read_version,
        default=None,
        help="the old contract version, the one in OLD by default",
    )
    parser.add_argument(
        "--version-new",
        type=read_version,
        default=None,
        help="the new contract version, the one in NEW by default",
    )
    options = parser.parse_args(arguments)
    report = CompatibilityReport.of(
        json.loads(options.old.read_text(encoding="utf-8")),
        json.loads(options.new.read_text(encoding="utf-8")),
        old_version=options.version_old,
        new_version=options.version_new,
    )
    print("\n".join(report.lines()))
    return 0 if report.sufficient() else 1


if __name__ == "__main__":
    sys.exit(main())
