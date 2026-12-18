# Contributing

cramtract is a contract: CRAM and cramera both depend on it. Keep every change small and
say in the pull request which side needs it.

## Rules

- Import nothing but the standard library and `typing_extensions`. Never import CRAM,
  cramera or `cramera_protocol`.
- Only documents, enumerations and file formats belong here. Conversion code belongs in
  CRAM's `cramera_bridge`; viewer-only names belong in `cramera_protocol`.
- Follow the existing style: dataclasses with `document_field`, a `StrEnum` of keys per
  document, plain English docstrings, test names that read as sentences.
- Format with black 26.3.1 (`black src test`).

## A change to a document

1. Change the document and its tests. A new document gets a golden sample in
   `cramtract.testing`.
2. Run `python -m cramtract.schema --write` and commit `schema/cramtract.schema.json`.
3. Bump `CONTRACT_VERSION` and the version in `pyproject.toml`: minor if you only added
   something, major if you removed or changed something. CI checks this against the base
   branch.
4. Add an entry to `CHANGELOG.md`.

Prefer an additive change. A new optional key keeps every existing reader working; a
removed key forces a new major version and an upgrade on both sides. So does renaming a
key or making a required key optional: writers then write a name, or leave out a key,
that readers of the older version need. When you rename, keep the old name as a legacy
key of the field, so the new version still reads the files the old one wrote. A new
enumeration member is additive,
but a reader of an older minor version refuses a document that uses it, so writers only
send it to readers that already depend on the new minor version. A breaking change to a
document family also gives its format version (such as `CURRENT_VERSION` or
`PLAN_FORMAT_VERSION`) a new major.

## Releases

After the merge to `main`, tag the commit `vX.Y.Z` with the new version. Then CRAM and
cramera each raise their dependency in their own pull request.

## Running the checks

```
pip install -e '.[test]' black==26.3.1
pytest
python -m cramtract.schema --check
black --check src test
```
