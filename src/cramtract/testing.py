"""
The conformance kit: golden documents and assertions the CI of every repository that
writes or reads contract documents uses, so CRAM's bridge and cramera check their
documents against the same contract.

A golden document is a valid sample of a document family in the form a writer writes
it: read strictly, it is written back identically. The goldens ship as package data
under ``cramtract/golden``.
"""

from __future__ import annotations

import inspect
import json
from dataclasses import dataclass
from importlib import resources

from typing_extensions import Any, Iterator, List, Tuple, Type, TypeVar

from cramtract.bundle.acceptance import AcceptanceMetrics
from cramtract.bundle.collision_checks import RecordedCollisionChecks
from cramtract.bundle.conversion_report import ConversionReport
from cramtract.bundle.index import SceneIndex
from cramtract.bundle.lighting import Lighting
from cramtract.bundle.scene import SceneDescription
from cramtract.bundle.semantics import Semantics
from cramtract.bundle.statecharts import Statecharts
from cramtract.bundle.trajectory import Trajectory
from cramtract.detection import ScanRequest, SceneScan
from cramtract.document import JsonDocument
from cramtract.environment_layout import EnvironmentLayout, LayoutProposal
from cramtract.exceptions import ProtocolError
from cramtract.grounding import PlanDiagnostics
from cramtract.laboratory.layout import (
    BenchLayout,
    InstrumentCollection,
    VesselDimensions,
)
from cramtract.live import LiveInfo
from cramtract.live_messages import (
    CollisionChecks,
    ConstraintRequest,
    DetectedEvents,
    JointRequest,
    LivePlan,
    LiveState,
    LiveStatechart,
    MarkerOverlay,
    MarkerTopicRequest,
    MoveRequest,
    ObjectCatalog,
    RecordingSaveRequest,
    RecordingStatus,
    RobotRoster,
    TeleoperationRequest,
    TransformGraph,
)
from cramtract.plan_builder import ActionCatalog, PlanDocument
from cramtract.query_steps import QuerySteps, StepAdvance, SteppingRequest
from cramtract.questions import (
    GraphView,
    Members,
    PresetCatalog,
    QueryAnswer,
    QueryRequest,
    QuestionMatch,
    RecordedAnswers,
    Vocabulary,
)
from cramtract.reach import ReachRequest, RobotReach
from cramtract.arrangement import ArrangementCheck
from cramtract.resolutions import ExecutionRequest, PlanResolutions
from cramtract.rights import AssetRights
from cramtract.robot_profile import RobotProfile
from cramtract.robot_task import RobotTask
from cramtract.site import Site
from cramtract.stored_runs import StoredRunListing, StoredRunReplayStatus
from cramtract.validation import ValidationReport, ValidationRequest

Document = TypeVar("Document", bound=JsonDocument)

# %% golden documents


@dataclass(frozen=True)
class GoldenDocument:
    """
    One golden document: a valid sample of a document class, shipped as package data.
    """

    name: str
    """
    The document's name, ``family/sample``; its file is ``golden/family/sample.json``.
    """

    document_class: Type[JsonDocument]
    """
    The class the document is read as.
    """

    def json(self) -> Any:
        """
        :return: The decoded JSON of the document.
        """
        golden = resources.files("cramtract").joinpath("golden")
        text = golden.joinpath(*f"{self.name}.json".split("/")).read_text("utf-8")
        return json.loads(text)


GOLDEN_DOCUMENTS: Tuple[GoldenDocument, ...] = (
    GoldenDocument("acceptance/metrics", AcceptanceMetrics),
    GoldenDocument("arrangement/check", ArrangementCheck),
    GoldenDocument("collision_checks/recorded", RecordedCollisionChecks),
    GoldenDocument("conversion_report/converted_bundle", ConversionReport),
    GoldenDocument("conversion_report/converted_replay", ConversionReport),
    GoldenDocument("detection/scan_request", ScanRequest),
    GoldenDocument("detection/scene_scan", SceneScan),
    GoldenDocument("environment_layout/layout", EnvironmentLayout),
    GoldenDocument("environment_layout/proposal", LayoutProposal),
    GoldenDocument("grounding/plan_diagnostics", PlanDiagnostics),
    GoldenDocument("index/unversioned", SceneIndex),
    GoldenDocument("laboratory/bench", BenchLayout),
    GoldenDocument("laboratory/instruments", InstrumentCollection),
    GoldenDocument("laboratory/vessel_dimensions", VesselDimensions),
    GoldenDocument("lighting/converted_bundle", Lighting),
    GoldenDocument("live/collision_checks", CollisionChecks),
    GoldenDocument("live/constraint_request", ConstraintRequest),
    GoldenDocument("live/detected_events", DetectedEvents),
    GoldenDocument("live/info", LiveInfo),
    GoldenDocument("live/joint_request", JointRequest),
    GoldenDocument("live/marker_topic_request", MarkerTopicRequest),
    GoldenDocument("live/markers", MarkerOverlay),
    GoldenDocument("live/move_request", MoveRequest),
    GoldenDocument("live/objects", ObjectCatalog),
    GoldenDocument("live/plan", LivePlan),
    GoldenDocument("live/recording_save_request", RecordingSaveRequest),
    GoldenDocument("live/recording_status", RecordingStatus),
    GoldenDocument("live/robots", RobotRoster),
    GoldenDocument("live/state", LiveState),
    GoldenDocument("live/statechart", LiveStatechart),
    GoldenDocument("live/teleoperation_request", TeleoperationRequest),
    GoldenDocument("live/transforms", TransformGraph),
    GoldenDocument("plan_builder/actions", ActionCatalog),
    GoldenDocument("plan_builder/plan", PlanDocument),
    GoldenDocument("plan_builder/plan_with_defaults", PlanDocument),
    GoldenDocument("query_steps/query_steps", QuerySteps),
    GoldenDocument("query_steps/step_advance", StepAdvance),
    GoldenDocument("query_steps/stepping_request", SteppingRequest),
    GoldenDocument("questions/chart_graph", GraphView),
    GoldenDocument("questions/event_answer", QueryAnswer),
    GoldenDocument("questions/failed_query_answer", QueryAnswer),
    GoldenDocument("questions/members", Members),
    GoldenDocument("questions/plan_graph", GraphView),
    GoldenDocument("questions/preset_catalog", PresetCatalog),
    GoldenDocument("questions/query_answer", QueryAnswer),
    GoldenDocument("questions/query_request", QueryRequest),
    GoldenDocument("questions/question_match", QuestionMatch),
    GoldenDocument("questions/recorded_answers", RecordedAnswers),
    GoldenDocument("questions/translated_query_answer", QueryAnswer),
    GoldenDocument("questions/unmatched_question", QuestionMatch),
    GoldenDocument("questions/vocabulary", Vocabulary),
    GoldenDocument("reach/request", ReachRequest),
    GoldenDocument("reach/robot_reach", RobotReach),
    GoldenDocument("resolutions/execution_request", ExecutionRequest),
    GoldenDocument("resolutions/plan_resolutions", PlanResolutions),
    GoldenDocument("rights/asset_rights", AssetRights),
    GoldenDocument("robot_profile/tracy", RobotProfile),
    GoldenDocument("robot_task/faucet", RobotTask),
    GoldenDocument("scene/converted_bundle", SceneDescription),
    GoldenDocument("scene/recorded_cell", SceneDescription),
    GoldenDocument("scene/recorded_plan_steps", SceneDescription),
    GoldenDocument("scene/recorded_robot_plans", SceneDescription),
    GoldenDocument("scene/recorded_warehouse", SceneDescription),
    GoldenDocument("scene/with_plugin_content", SceneDescription),
    GoldenDocument("semantics/converted_bundle", Semantics),
    GoldenDocument("semantics/converted_replay", Semantics),
    GoldenDocument("site/walker_s2_table", Site),
    GoldenDocument("statecharts/excerpt", Statecharts),
    GoldenDocument("stored_runs/listing", StoredRunListing),
    GoldenDocument("stored_runs/replay_status", StoredRunReplayStatus),
    GoldenDocument("trajectory/recorded_cell", Trajectory),
    GoldenDocument("validation/report", ValidationReport),
    GoldenDocument("validation/request", ValidationRequest),
)
"""
Every golden document, by family and sample name.
"""


def golden_documents() -> Iterator[Tuple[str, Type[JsonDocument], Any]]:
    """
    :return: The name, the document class and the decoded JSON of every golden
        document.
    """
    for golden in GOLDEN_DOCUMENTS:
        yield golden.name, golden.document_class, golden.json()


# %% reading


def read_strictly(document_class: Type[Document], data: Any) -> Document:
    """
    Read a document refusing keys the contract does not declare.

    :param document_class: The class the document is read as.
    :param data: The decoded JSON of the document.
    :return: The document.
    :raises ProtocolError: When the data is no such document.
    :raises AssertionError: When the class's reader offers no strict reading, so a
        conformance check could not catch an undeclared key.
    """
    parameters = inspect.signature(document_class.from_json).parameters
    if "strict" not in parameters:
        raise AssertionError(
            f"{document_class.__name__}.from_json offers no strict reading, so "
            f"undeclared keys cannot be checked"
        )
    return document_class.from_json(data, strict=True)


def as_written(value: Any) -> Any:
    """
    :param value: A JSON-serializable value, such as the output of ``to_json``.
    :return: The value as a JSON reader decodes it after it was written: enumeration
        keys and members become plain text.
    :raises AssertionError: When the value is not JSON-serializable, or holds a number
        JSON cannot write, such as infinity.
    """
    try:
        return json.loads(json.dumps(value, allow_nan=False))
    except (TypeError, ValueError) as error:
        raise AssertionError(f"The written document is no JSON: {error}") from error


def without_none(value: Any) -> Any:
    """
    :param value: A decoded JSON value.
    :return: The value without the object keys whose value is null, which a writer
        leaves out.
    """
    if isinstance(value, dict):
        return {
            key: without_none(item) for key, item in value.items() if item is not None
        }
    if isinstance(value, list):
        return [without_none(item) for item in value]
    return value


def differences(expected: Any, actual: Any, path: str = "") -> List[str]:
    """
    :param expected: A decoded JSON value.
    :param actual: The decoded JSON value compared with it.
    :param path: The keys and positions leading to both values.
    :return: A sentence for each place the values differ, by its path.
    """
    where = path or "the document"
    if isinstance(expected, dict) and isinstance(actual, dict):
        found = []
        for key in expected.keys() - actual.keys():
            found.append(f"{path}.{key}: given, not written back".lstrip("."))
        for key in actual.keys() - expected.keys():
            found.append(f"{path}.{key}: written, not given".lstrip("."))
        for key in expected.keys() & actual.keys():
            found.extend(differences(expected[key], actual[key], f"{path}.{key}"))
        return sorted(found)
    if isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            return [f"{where}: {len(expected)} elements given, {len(actual)} written"]
        found = []
        for index, (given, written) in enumerate(zip(expected, actual)):
            found.extend(differences(given, written, f"{path}[{index}]"))
        return found
    if expected == actual and isinstance(expected, bool) == isinstance(actual, bool):
        return []
    return [f"{where}: {expected!r} given, {actual!r} written".lstrip(".")]


def report(title: str, found: List[str], shown: int = 10) -> str:
    """
    :param title: What was compared.
    :param found: The differences.
    :param shown: How many differences the message lists.
    :return: The message listing the first differences.
    """
    lines = [title] + [f"  - {difference}" for difference in found[:shown]]
    if len(found) > shown:
        lines.append(f"  ... and {len(found) - shown} more")
    return "\n".join(lines)


# %% assertions


def reading_class(document_class: Type[JsonDocument]) -> Type[JsonDocument]:
    """
    :param document_class: A document class.
    :return: The class a reader reads its documents with: the abstract document class
        it derives from, which chooses the concrete class by a key the document
        carries, or the class itself.
    """
    for ancestor in reversed(document_class.__mro__):
        if (
            isinstance(ancestor, type)
            and issubclass(ancestor, JsonDocument)
            and ancestor is not JsonDocument
            and inspect.isabstract(ancestor)
        ):
            return ancestor
    return document_class


def assert_conforms(json_value: Any, document_class: Type[Document]) -> Document:
    """
    Check that a JSON value is a document of the contract: it reads strictly as the
    class, and the document writes it back identically, up to the null values a writer
    leaves out. Null values count as left out on both sides, since free-form values,
    such as the cells of a query answer, keep the nulls they hold.

    :param json_value: The decoded JSON value, such as a document another repository
        wrote.
    :param document_class: The class it must be a document of.
    :return: The document read.
    :raises AssertionError: Naming what does not conform.
    """
    try:
        document = read_strictly(document_class, json_value)
    except ProtocolError as error:
        raise AssertionError(
            f"The JSON is no {document_class.__name__}: {error}"
        ) from error
    written = without_none(as_written(document.to_json()))
    found = differences(without_none(as_written(json_value)), written)
    if found:
        raise AssertionError(
            report(
                f"The {document_class.__name__} is not written back as given:", found
            )
        )
    return document


def assert_round_trip(document: JsonDocument) -> None:
    """
    Check that a document survives being written as JSON text and read back strictly:
    the document read equals it and writes the same JSON.

    :param document: The document, such as one a bridge built.
    :raises AssertionError: Naming what did not survive.
    """
    written = as_written(document.to_json())
    reader = reading_class(type(document))
    try:
        read = read_strictly(reader, written)
    except ProtocolError as error:
        raise AssertionError(
            f"The written {type(document).__name__} cannot be read back: {error}"
        ) from error
    found = differences(written, as_written(read.to_json()))
    if found:
        raise AssertionError(
            report(f"The {type(document).__name__} read back writes other JSON:", found)
        )
    if read != document:
        raise AssertionError(
            f"The {type(document).__name__} read back differs from the one written:"
            f"\n  written: {document!r}\n  read:    {read!r}"
        )
