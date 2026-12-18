# What moved from cramera_protocol to cramtract

Source: `cramera/packages/protocol` at cramera `main` (2026-12-18). Every moved module keeps
its path (`cramera_protocol.x.y` -> `cramtract.x.y`); imports were rewritten from
`cramera_protocol` to `cramtract`, nothing else changed unless listed under "Changes
beyond the move".

How viewer-only names were found: every user of a mixed module's names in the cramera
checkout was grepped. A name stays viewer-side when only the viewer, a plugin, `mcp`,
`usd` or tests use it; it moves when `packages/bridge` (CRAM side) or another contract
module uses it, or when a moved name needs it (closure over field types, defaults and
method bodies; every `XKey` moves with its `X`). `*Route`, `*Parameter`, `*Variable`,
`*Topic`, `*Limits`, `*Name`, `*File` enums of the mixed modules stay viewer-side
unless a moved name needs them (`SafetyLimits`, `GraphViewName` and `ArmCommandTopic`
do: they are fields of contract documents or used by the bridge).

## 1. Modules moved whole

For each of these, `cramera_protocol.<m>` becomes a pure shim of `cramtract.<m>`.

- `cramera_protocol.__init__` -> `cramtract.__init__`
- `cramera_protocol.arrangement` -> `cramtract.arrangement`
- `cramera_protocol.bundle` -> `cramtract.bundle`
- `cramera_protocol.bundle.acceptance` -> `cramtract.bundle.acceptance`
- `cramera_protocol.bundle.collision_checks` -> `cramtract.bundle.collision_checks`
- `cramera_protocol.bundle.conversion_report` -> `cramtract.bundle.conversion_report`
- `cramera_protocol.bundle.files` -> `cramtract.bundle.files`
- `cramera_protocol.bundle.index` -> `cramtract.bundle.index`
- `cramera_protocol.bundle.lighting` -> `cramtract.bundle.lighting`
- `cramera_protocol.bundle.residuals` -> `cramtract.bundle.residuals`
- `cramera_protocol.bundle.scene` -> `cramtract.bundle.scene`
- `cramera_protocol.bundle.semantics` -> `cramtract.bundle.semantics`
- `cramera_protocol.bundle.statecharts` -> `cramtract.bundle.statecharts`
- `cramera_protocol.bundle.trajectory` -> `cramtract.bundle.trajectory`
- `cramera_protocol.detection` -> `cramtract.detection`
- `cramera_protocol.document` -> `cramtract.document`
- `cramera_protocol.environment_layout` -> `cramtract.environment_layout`
- `cramera_protocol.exceptions` -> `cramtract.exceptions`
- `cramera_protocol.geometry` -> `cramtract.geometry`
- `cramera_protocol.grounding` -> `cramtract.grounding`
- `cramera_protocol.laboratory` -> `cramtract.laboratory`
- `cramera_protocol.laboratory.cabinet` -> `cramtract.laboratory.cabinet`
- `cramera_protocol.laboratory.layout` -> `cramtract.laboratory.layout`
- `cramera_protocol.live` -> `cramtract.live`
- `cramera_protocol.live_messages` -> `cramtract.live_messages`
- `cramera_protocol.query_steps` -> `cramtract.query_steps`
- `cramera_protocol.reach` -> `cramtract.reach`
- `cramera_protocol.registry` -> `cramtract.registry`
- `cramera_protocol.resolutions` -> `cramtract.resolutions`
- `cramera_protocol.rights` -> `cramtract.rights`
- `cramera_protocol.robot_task` -> `cramtract.robot_task`
- `cramera_protocol.site` -> `cramtract.site`
- `cramera_protocol.timestamps` -> `cramtract.timestamps`
- `cramera_protocol.validation` -> `cramtract.validation`
- `cramera_protocol.version` -> `cramtract.version`

Modules staying whole in cramera_protocol (not copied): `browser`, `viewer`, `page`,
`events`, `plugins`, `offline`, `scene_runs`, `goal_editors`, `scene_builder`,
`object_library`, `laboratory.physics`, `laboratory.knowledge`. None of the moved
modules imports them.

## 2. Mixed modules

For each, `cramtract.<m>` holds exactly the "moved" names; `cramera_protocol.<m>` must
re-export all of them (`from cramtract.<m> import ...`) and keep the viewer-side names
defined in itself, importing whatever contract names they use from cramtract.
Order of names is the order in the original module.

### `cramera_protocol.laboratory.runs` -> `cramtract.laboratory.runs`

Moved to cramtract (3): `TransferOption`, `TaskRecording`, `LaboratoryDemo`

Stay viewer-side in cramera_protocol (5): `LaboratoryTask`, `DemoRoute`, `TaskRunState`, `TaskRunKey`, `TaskRun`

### `cramera_protocol.plan_builder` -> `cramtract.plan_builder`

Moved to cramtract (54): `PLAN_FORMAT_VERSION`, `IDENTIFIER_FORMAT_VERSION`, `ACTION_IDENTIFIER_FORMAT_VERSION`, `CLASS_NAME_FORMAT_VERSION`, `PlacementMode`, `DestinationKey`, `Destination`, `StepConstraintKey`, `StepConstraint`, `EnvironmentAnnotationsKey`, `EnvironmentAnnotations`, `LoadedEnvironmentKey`, `LoadedEnvironment`, `PlanStepKey`, `PlanStep`, `LegacyStepKind`, `MigratedAction`, `MigratedActionField`, `MIGRATED_ACTIONS`, `DESTINATION_KINDS`, `LegacyStepKey`, `LegacyPlanStep`, `PlannedRobotKey`, `PlannedRobot`, `PlannedObjectKey`, `PlannedObject`, `PlanKey`, `PLAN_NAME_CHARACTERS`, `FILE_NAME_SPACE`, `PlanName`, `PlanDocument`, `ActionFieldKind`, `ActionGroup`, `ActionFieldKey`, `ActionField`, `HiddenActionFieldKey`, `HiddenActionField`, `ActionSchemaKey`, `ActionSchema`, `FailedActionModuleKey`, `FailedActionModule`, `ActionCatalogKey`, `ActionCatalog`, `RobotModelKey`, `RobotModel`, `ObjectModelKey`, `ObjectModel`, `RequiredTopicKey`, `RequiredTopic`, `DemoDocumentKey`, `DemoDocument`, `DemoOption`, `RunMode`, `DEFAULT_EXECUTORS`

Stay viewer-side in cramera_protocol (67): `PlanBuilderName`, `PlanBuilderFile`, `PlanBuilderRoute`, `PlanBuilderTopic`, `PlanBuilderPageParameter`, `PlanBuilderVariable`, `ConstraintTextKey`, `ConstraintText`, `UrdfEnvironmentKey`, `UrdfEnvironment`, `EnvironmentAnnotationsParameter`, `UrdfFolderParameter`, `UrdfFolderKey`, `UrdfFolder`, `RuleValue`, `ConstraintRuleKey`, `ConstraintRule`, `ConstraintRuleBookKey`, `ConstraintRuleBook`, `PlanSummaryKey`, `PlanSummary`, `PlanRecordKey`, `PlanRecord`, `PlanListKey`, `PlanList`, `PlanBuilderLimitsKey`, `KIBIBYTE`, `PlanBuilderLimits`, `PlanTemplateKey`, `PlanTemplate`, `PlanBuilderCatalogKey`, `PlanBuilderCatalog`, `DemoSourceKey`, `DemoSource`, `SavedDemoKey`, `SavedDemo`, `ArmHaltLine`, `RunState`, `RunRequestKey`, `RunRequest`, `RunOutputMarker`, `StepState`, `RunEventKind`, `RunMonitor`, `MonitorObservation`, `RunEventKey`, `ReportedObjectVerdict`, `DetectionPurpose`, `SurfaceDepthKey`, `SurfaceDepth`, `ReportedObjectKey`, `ReportedObject`, `PerceptionReportKey`, `PerceptionReport`, `RunEvent`, `SafetyStopKey`, `SafetyStop`, `StopAfterMotions`, `RunStatusKey`, `RunStatus`, `SceneStagingKey`, `SceneStaging`, `ArmReportKey`, `ArmReport`, `RobotPostureKey`, `RobotPosture`, `SavedNames`

### `cramera_protocol.questions` -> `cramtract.questions`

Moved to cramtract (46): `QueryScope`, `QueryRequestKey`, `QueryRequest`, `QuestionRequestKey`, `QuestionRequest`, `VerbalizationKey`, `Verbalization`, `ReplayWindowKey`, `ReplayWindow`, `AnswerKind`, `AnswerColumn`, `QueryAnswerKey`, `QueryTranslationKey`, `QueryTranslation`, `QueryAnswer`, `PresetKey`, `PresetDescription`, `ScopeDescriptionKey`, `ScopeDescription`, `PresetCatalogKey`, `PresetCatalog`, `QuestionMatchKey`, `QuestionMatch`, `VocabularyKind`, `VocabularyEntryKey`, `VocabularyEntry`, `VocabularyKey`, `Vocabulary`, `Members`, `GraphViewName`, `GraphLayout`, `GraphEdgeKind`, `GraphNodeKey`, `GraphNode`, `GraphEdgeKey`, `GraphEdge`, `GraphDetailKey`, `GraphDetail`, `LegendEntryKey`, `LegendEntry`, `GraphViewKey`, `GraphView`, `RecordedAnswerKey`, `RecordedAnswer`, `RecordedAnswersKey`, `RecordedAnswers`

Stay viewer-side in cramera_protocol (2): `QuestionsRoute`, `QuestionsParameter`

### `cramera_protocol.robot_profile` -> `cramtract.robot_profile`

Moved to cramtract (23): `PROFILE_FORMAT_VERSION`, `ExecutorKind`, `BaseInPhysics`, `CameraMount`, `RobotSync`, `GraspClosingAxis`, `SkillKey`, `Skill`, `ZoneKey`, `Zone`, `ArmWorkspaceKey`, `ArmWorkspace`, `SafetyLimitsKey`, `SafetyLimits`, `PerceptionSettingsKey`, `RuntimeCheck`, `PerceptionSettings`, `ArmCommandTopicKey`, `ArmCommandTopic`, `RealRobotSettingsKey`, `RealRobotSettings`, `RobotProfileKey`, `RobotProfile`

Stay viewer-side in cramera_protocol (2): `RobotProfileVariable`, `RobotConnection`

### `cramera_protocol.stored_runs` -> `cramtract.stored_runs`

Moved to cramtract (11): `StoredRunReplayState`, `StoredRunChoiceKey`, `StoredRunChoice`, `StoredRunDatabaseKey`, `StoredRunDatabaseListing`, `StoredRunListingKey`, `StoredRunListing`, `StoredRunReplayRequestKey`, `StoredRunReplayRequest`, `StoredRunReplayStatusKey`, `StoredRunReplayStatus`

Stay viewer-side in cramera_protocol (5): `StoredRunsName`, `StoredRunsVariable`, `StoredRunsRoute`, `StoredRunReplaysKey`, `StoredRunReplays`

## Changes beyond the move

- `cramtract.laboratory.runs.LaboratoryDemo.route(route)` takes any `StrEnum` (was
  annotated `DemoRoute`); behaviour is unchanged (`f"{demo}/{route.value}"`), so the
  laboratory plugin's `demo.route(DemoRoute.STATE)` keeps working with the viewer-side
  `DemoRoute`.
- `cramtract.laboratory.runs` module docstring, `cramtract.laboratory` package
  docstring, `cramtract.plan_builder` module docstring and `cramtract.robot_profile`
  module docstring were reworded to describe only what moved (the latter no longer
  names `RobotProfileVariable`).
- `IDENTIFIER_FORMAT_VERSION` and `ACTION_IDENTIFIER_FORMAT_VERSION` moved with the
  plan format although only the viewer-side `SavedNames` uses them in code: they
  describe the plan document's format history next to `PLAN_FORMAT_VERSION` and
  `CLASS_NAME_FORMAT_VERSION`. `SavedNames` has to import them from cramtract.
- Empty `# %%` section comments left behind by the split were removed;
  `stored_runs`' first section is now `# %% replay states`, `questions`' first
  `# %% scopes`.
- Docstrings of moved names still mention some viewer-side names in prose
  (`SavedNames`, `IDENTIFIER_FORMAT_VERSION`); no code refers to them.

## 3. Tests

Copied from `cramera/packages/protocol/test` to `cramtract/test` with imports rewritten
to `cramtract`, viewer imports and viewer-only tests removed, black-formatted.
`test/__init__.py`, `test/conftest.py` and `test/dataset/documents.py` were copied too.
In cramera, a "moved whole" file is deleted; for a split file cramera keeps only the
listed tests (plus the helpers and imports they need).

- `test_acceptance.py`: moved whole (1 test)
- `test_bundle_files.py`: moved whole (15 tests)
- `test_conversion_outputs.py`: moved whole (13 tests)
- `test_detection.py`: split; 9 tests moved, these stay in cramera: `test_the_browser_reads_the_names_of_a_scan`
- `test_document.py`: moved whole (15 tests)
- `test_environment_layout.py`: split; 15 tests moved, these stay in cramera: `test_the_catalog_lists_the_layouts`
- `test_geometry.py`: moved whole (5 tests)
- `test_grounding.py`: split; 5 tests moved, these stay in cramera: `test_the_browser_reads_the_names_of_diagnostics`
- `test_laboratory_cabinet.py`: moved whole (2 tests)
- `test_laboratory_knowledge.py`: stays whole in cramera (viewer-only subject)
- `test_laboratory_layout.py`: split; 11 tests moved, these stay in cramera: `test_the_browser_reads_the_laboratory_keys`, `test_every_enumeration_the_browser_reads_has_its_own_name`
- `test_laboratory_physics.py`: stays whole in cramera (viewer-only subject)
- `test_laboratory_runs.py`: split; 1 test moved, these stay in cramera: `test_a_running_demo_names_its_recording_without_an_error`, `test_a_failed_demo_round_trips_with_its_error`, `test_the_browser_reads_the_run_states`, `test_a_running_demo_carries_its_local_live_address_and_run_availability`, `test_every_demo_answers_on_routes_below_its_own_name`, `test_the_browser_reads_the_demos_and_their_routes`
- `test_live_messages.py`: moved whole (20 tests)
- `test_messages.py`: split; 2 tests moved, these stay in cramera: `test_viewer_information_lists_plugins`, `test_a_plugin_names_its_page_in_the_navigation`, `test_a_navigation_entry_without_a_page_opens_the_plugins_panel`, `test_a_viewer_is_served_by_its_server_unless_it_says_otherwise`, `test_the_browser_module_exports_every_member`, `test_the_browser_module_imports_in_node`, `test_a_published_build_names_its_commit_and_time`, `test_the_page_names_are_offered_to_the_browser`
- `test_object_library.py`: stays whole in cramera (viewer-only subject)
- `test_offline.py`: stays whole in cramera (viewer-only subject)
- `test_plan_builder.py`: split; 38 tests moved, these stay in cramera: `test_a_plan_of_step_kinds_is_read_as_the_actions_they_stood_for`, `test_a_plan_of_identifiers_is_left_as_it_is`, `test_a_plan_of_format_1_3_is_read_as_the_same_plan_of_format_1_4`, `test_names_a_catalog_does_not_list_stay_for_its_check_to_report`, `test_saved_names_are_read_from_a_catalog`, `test_a_record_without_identity_asks_for_a_new_plan`, `test_the_catalog_reads_robots_environments_objects_and_rules`, `test_a_catalog_without_cram_names_what_is_missing`, `test_the_plan_builder_catalog_carries_the_actions`, `test_a_run_request_stages_by_default`, `test_a_run_request_with_an_unknown_mode_is_refused`, `test_the_run_status_reads_the_exit_and_the_log`, `test_a_safety_stop_is_read_back_from_the_line_reporting_it`, `test_output_reporting_no_safety_stop_reads_as_none`, `test_a_run_status_carries_its_safety_stop`, `test_a_run_event_is_read_back_from_the_line_reporting_it`, `test_a_perception_event_is_read_back_with_every_object_reported`, `test_a_line_reporting_no_event_reads_as_none`, `test_an_event_leaves_out_what_does_not_concern_it`, `test_a_run_status_carries_its_events`, `test_a_posture_carries_when_each_arm_last_reported`, `test_an_arm_that_never_reported_reads_as_not_live`, `test_a_posture_reads_as_not_mirrored_and_without_arms_by_default`, `test_an_idle_status_names_no_mode_and_no_exit`, `test_the_plan_builder_names_reach_the_browser`; viewer-only helpers staying: `CLASS_NAMES`
- `test_query_steps.py`: moved whole (9 tests)
- `test_questions.py`: moved whole (15 tests)
- `test_reach.py`: split; 2 tests moved, these stay in cramera: `test_the_reach_survives_its_json_and_the_browser_reads_its_keys`
- `test_registry.py`: moved whole (25 tests)
- `test_resolutions.py`: moved whole (9 tests)
- `test_robot_profile.py`: split; 20 tests moved, these stay in cramera: `test_the_browser_reads_the_profile_keys`, `test_the_browser_reads_the_executor_kinds`, `test_a_profile_names_its_zones_on_the_robots_table`, `test_the_browser_reads_how_strictly_a_run_checks_what_it_perceives`, `test_the_browser_reads_how_a_robot_syncs`
- `test_robot_task.py`: split; 9 tests moved, these stay in cramera: `test_the_page_address_names_a_robot_task`
- `test_scene.py`: moved whole (25 tests)
- `test_scene_builder.py`: stays whole in cramera (viewer-only subject)
- `test_scene_runs.py`: stays whole in cramera (viewer-only subject)
- `test_site.py`: moved whole (15 tests)
- `test_stored_runs.py`: split; 3 tests moved, these stay in cramera: `test_a_replay_names_its_run_and_how_far_it_is`, `test_the_browser_reads_the_names_of_stored_runs`
- `test_validation.py`: split; 13 tests moved, these stay in cramera: `test_a_run_request_keeps_the_validation_unless_it_overrides_it`, `test_the_browser_reads_the_names_of_a_validation`, `test_the_browser_reads_the_names_of_a_validation_preview`
- `test_version.py`: moved whole (5 tests)

The two tests moved from `test_messages.py` are `test_live_information_round_trips` and
`test_live_information_of_another_major_version_is_refused`; the one moved from
`test_laboratory_runs.py` is `test_every_demo_saves_a_recording_of_its_own`.

Added in cramtract without a browser assertion (cramera keeps its own, browser-asserting
version):
- `test_reach.py::test_the_reach_survives_its_json` (the round-trip half of
  `test_the_reach_survives_its_json_and_the_browser_reads_its_keys`)
- `test_robot_profile.py::test_a_profile_names_its_zones_on_the_robots_table` (without
  `assert ZoneKey in BROWSER_ENUMERATIONS`)

### Dataset

`test/dataset` was copied without the files only viewer-side tests read; cramera keeps
all of them for its remaining tests:
`offline/` (all), `scene_builder/` (all), `laboratory/centrifuge_secure_request.json`,
`laboratory/contact_physics.json`, `laboratory/idle_answer.json`,
`laboratory/knowledge.json`, `laboratory/manual_request.json`,
`laboratory/simulation_answer.json`, `laboratory/target_request.json`,
`laboratory/invalid/centrifuge_request_with_unknown_action.json`,
`laboratory/invalid/empty_request_with_key.json`,
`laboratory/invalid/target_request_with_force.json`,
`laboratory/invalid/target_request_with_short_position.json`,
`plan_builder/run_status.json`, `plan_builder/invalid/run_request_with_unknown_mode.json`.
Every other dataset file is in both places.

### Result

388 tests pass on Linux (WSL Ubuntu 24.04, Python 3.12). On Windows two `test_site.py`
tests fail because they compare POSIX paths (`/data/customer/...`); they fail the same
way for cramera_protocol on Windows and are unchanged.
