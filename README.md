# cramtract

cramtract is the contract between CRAM and cramera. It defines every document,
enumeration and file format that crosses between CRAM-side code and the cramera viewer,
and it tests them completely. It plays the role a ROS message package plays: both sides
depend on it, neither side defines the shapes on its own, and a change to a shape is a
change to this repository.

CRAM's `cramera_bridge` converts CRAM objects to cramtract documents and back. cramera
reads and writes the same documents. Neither imports the other.

## What is in it

- Core: `document` (the dataclass base and its JSON fields), `version`, `exceptions`,
  `geometry`, `timestamps`.
- Scene bundles: everything in `cramtract.bundle` (scene, index, files, trajectory,
  statecharts, collision checks, acceptance, conversion report, semantics, lighting,
  residuals), plus `rights` and `site`.
- Live runs: `live`, `live_messages`, `robot_task`, `resolutions`, `query_steps`,
  `registry`.
- The documents of `questions`, `stored_runs`, `plan_builder`, `robot_profile` and
  `laboratory/runs`, and `validation`, `detection`, `reach`, `arrangement`,
  `environment_layout`, `grounding`, `laboratory/cabinet`, `laboratory/layout`.
- `cramtract.schema`, `cramtract.compatibility` and `cramtract.testing`, described
  below.

Each module keeps the path it had in `cramera_protocol`: `cramera_protocol.x.Y` is now
`cramtract.x.Y`.

## What is not in it

Names that only the viewer or a plugin uses stay in cramera's `cramera_protocol`: the
browser, viewer, page, event and plugin modules, the scene builder, the object library,
and the route, parameter, variable and list documents of the mixed modules (for example
`PlanBuilderRoute`, `QuestionsRoute`, `StoredRunsRoute`, `DemoRoute`). `cramera_protocol`
re-exports everything that moved, so `cramera_protocol.x.Y is cramtract.x.Y` and old
imports keep working.

cramtract has no conversion code. Turning a CRAM object into a document is the job of
CRAM's `cramera_bridge`.

## Dependency rules

1. cramtract imports nothing but the standard library and `typing_extensions`.
2. CRAM's `cramera_bridge` imports cramtract and CRAM, never `cramera`,
   `cramera_protocol` or `cramera_runtime`.
3. cramera's viewer and plugins import no CRAM package. Only `cramera_runtime` imports
   CRAM, and every conversion between a CRAM object and a document goes through CRAM's
   `cramera_bridge`.

Names inside a document (actions, fields, robots, enumeration members, plan node kinds)
are cramtract identifiers. CRAM's class paths and attribute names stay inside the bridge.

## Using it

CRAM and cramera depend on a release tag, never on a commit or a branch:

```toml
dependencies = ["cramtract>=1.0,<2"]

[tool.uv.sources]
cramtract = { git = "https://github.com/AICOR-Solutions/cramtract", tag = "v1.0.0" }
```

With pip:

```
pip install "cramtract @ git+https://github.com/AICOR-Solutions/cramtract@v1.0.0"
```

## Versioning

`cramtract.version.CONTRACT_VERSION` is the version of the contract as a whole, a
major and a minor number such as `1.0`. The package version and the release tag add a
patch number to it: contract `1.0` is released as `1.0.0` and tagged `v1.0.0`.

- A new **major** version may remove or change things: a removed document, key or
  enumeration member, a changed type, a changed default, a changed JSON form of a value
  such as a pose, an optional key that became required, a required key that became
  optional (writers may then leave it out), a renamed key (writers then write the new
  name, which older readers do not know), or a new major format version of a document
  family.
- A new **minor** version only adds things: a new document, a new optional key, a new
  enumeration member, a new kind of an abstract document, a new minor format version.
- A patch release leaves `CONTRACT_VERSION` alone and changes no shape (documentation,
  tests, fixes that do not change the schema).

Each document family also carries its own format version (for example the scene
bundle's format version). It records the history of that file format and is written into
the files; `CONTRACT_VERSION` is not. Readers refuse a document of another major format
version, so a breaking change to a family also gives that family's format version a new
major. The format versions are part of the schema lock, and the scene's format version
(`CURRENT_VERSION`) has the same major as `CONTRACT_VERSION` (a test checks this).

Reading is forward compatible within a major version. By default a reader drops keys it
does not know, so a program built against 1.2 reads the documents written by 1.5 that
use only values 1.2 knows. A new enumeration member or a new kind of reasoning is the
exception: a 1.2 reader refuses, with an error naming the value, a document that uses
one, rather than misreading it. A writer therefore sends a new member only to consumers
that already depend on the minor version adding it. Writers and tests read strictly
instead (`from_json(data, strict=True)`): an unknown key is an error there, so a
misspelled key cannot slip through.

## Schema lock and compatibility check

`python -m cramtract.schema` describes every document class: its keys, their types,
whether each is required and its default, nested documents, enumeration members, the
JSON form of hand-written values such as poses, and the format version of every
document family. The description and
its fingerprint are committed as `schema/cramtract.schema.json`, like the md5 sum of a
ROS message. A test fails when the code and the committed file differ.

```
python -m cramtract.schema --write   # regenerate after a change
python -m cramtract.schema --check   # what CI runs
```

Both look for `schema/` in the checkout they run from; an installed cramtract needs the
file named with `--file`.

`python -m cramtract.compatibility OLD NEW --version-old 1.0 --version-new 1.1` compares
two schema files and sorts every difference into breaking or additive. It fails when the
version step is too small for the change: a breaking change needs a new major version,
an additive change a new minor version. CI runs it on every pull request against the
schema of the base branch.

## Changing the contract

1. Edit the documents in `src/cramtract` and their tests.
2. Regenerate the schema lock with `python -m cramtract.schema --write`.
3. Bump `CONTRACT_VERSION` and the version in `pyproject.toml`: minor for additions,
   major for anything breaking, only the patch number of `pyproject.toml` when no shape
   changed.
4. Add an entry to `CHANGELOG.md`.
5. After the merge, tag the release (`vX.Y.Z`) on `main`.

Release first, then upgrade each consumer on its own. CRAM and cramera each raise the tag
in their own pull request, when they are ready. Within a major version an older consumer
keeps reading newer documents, so the two do not have to upgrade at the same time; only
a document using a new enumeration member or kind waits for the reader to upgrade.

Keys are declared by `...Key` enumerations. Rename a key by changing its member and
keeping the old key as a legacy key of the field, so files written before still read.
The compatibility check reports the rename once, as a breaking change of the field
(readers of the old version do not know the new name), and does not also count the old
member as removed.

## Conformance kit

`cramtract.testing` lets a consumer's CI check that what it writes is a valid document.

- `golden_documents()` yields the name, the document class and the JSON of valid sample
  documents, at least one per document family. They ship with the package.
- `assert_round_trip(document)` checks that a document survives `to_json` and
  `from_json` unchanged.
- `assert_conforms(data, Type)` reads JSON data strictly as `Type` and checks that
  writing it back gives the same data.

```python
import pytest

from cramtract.bundle.scene import SceneDescription
from cramtract.testing import assert_conforms, assert_round_trip, golden_documents


@pytest.mark.parametrize("name, document_class, data", golden_documents())
def test_every_golden_document_is_read_and_written_back(name, document_class, data):
    assert_round_trip(assert_conforms(data, document_class))


def test_the_exported_scene_conforms_to_the_contract(exported_scene_json):
    assert_conforms(exported_scene_json, SceneDescription)
```

## Development

```
python -m venv .venv
source .venv/bin/activate
pip install -e '.[test]' black==26.3.1
pytest
black --check src test
```

See `CONTRIBUTING.md` for the rules a change follows.

## License

BSD 3-Clause, see `LICENSE`.
