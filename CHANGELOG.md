# Changelog

Every release of cramtract, newest first. The version is `CONTRACT_VERSION` in
`cramtract.version`; see README.md, "Versioning", for what a major and a minor version
may change.

## 1.0.0 (unreleased)

First release. The contract between CRAM and cramera moves out of cramera's
`cramera_protocol` into its own repository.

### Added

- Every document, enumeration and file format that crosses between CRAM-side code and
  cramera, with the module layout it had in `cramera_protocol`: the core modules, every
  scene bundle module, `rights`, `site`, the live run messages, and the documents of
  `questions`, `stored_runs`, `plan_builder`, `robot_profile` and `laboratory/runs`.
  Names that only the viewer or a plugin uses stay in `cramera_protocol`.
- Forward compatible reading within a major version: a reader drops keys it does not
  know. `from_json(data, strict=True)` refuses them, for writers and tests.
- `cramtract.schema`: a description of every document class (keys, types, defaults),
  enumeration, hand-written value (its JSON form) and document family format version,
  with fingerprints, committed as `schema/cramtract.schema.json` and checked by a test.
- `cramtract.compatibility`: sorts the differences between two schema files into
  breaking and additive and checks the version step.
- A round trip test for every document class.
- `cramtract.testing`: golden documents and checks for the conformance tests of CRAM and
  cramera.
- CI on Python 3.11, 3.12 and 3.13 with the schema lock, the compatibility check against
  the pull request's base and a black check.

### Changed

- `LaboratoryDemo.route` takes any `StrEnum`, since `DemoRoute` stays in
  `cramera_protocol`.
