"""
The plan builder's documents CRAM-side code reads and writes: the plans a person
composes from robot actions, the robots, environments, actions and objects a plan uses,
and the demos generated from a plan and run as child processes.

A plan names its robots, its objects and their poses, and each robot's steps; a step
names a native action by its class name and gives the action's fields as JSON values.
The generated demo builds the world and the native actions from it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from typing_extensions import Any, Dict, List, Optional, Self

from cramtract.bundle.index import SceneIndexEntry, SceneName
from cramtract.document import JsonDocument, ValueLocation, document_field
from cramtract.environment_layout import EnvironmentLayout
from cramtract.geometry import Pose
from cramtract.live_messages import (
    ConstraintMonitorType,
    MonitorSpecification,
    SurfaceDescription,
)
from cramtract.robot_profile import (
    BaseInPhysics,
    CameraMount,
    ExecutorKind,
    GraspClosingAxis,
    PerceptionSettings,
    SafetyLimits,
    Skill,
    Zone,
)
from cramtract.version import CURRENT_VERSION, ProtocolVersion

PLAN_FORMAT_VERSION = ProtocolVersion(major=1, minor=4)
"""
The version plans are written with: steps name an action, its fields, enumeration
members and surface types, and robots a model, by the protocol's identifiers; a step may
name the robot profile's skill it was made from, and the plan the platform version it
was saved with.

Plans of an earlier version are migrated when they are read: those before
:data:`CLASS_NAME_FORMAT_VERSION` name a step kind, which becomes an action; those of
that version name the planner's classes, and those of
:data:`ACTION_IDENTIFIER_FORMAT_VERSION` its member and annotation names, which
:class:`SavedNames` translates; those of :data:`IDENTIFIER_FORMAT_VERSION` only take the
current version.
"""

IDENTIFIER_FORMAT_VERSION = ProtocolVersion(major=1, minor=3)
"""
The version whose plans name everything by the protocol's identifiers but neither a
step's skill nor the platform version.
"""

ACTION_IDENTIFIER_FORMAT_VERSION = ProtocolVersion(major=1, minor=2)
"""
The version whose plans name actions and robot models by identifiers but enumeration
members and surface types by the planner's names.
"""

CLASS_NAME_FORMAT_VERSION = ProtocolVersion(major=1, minor=1)
"""
The version whose plans name actions and robot models by the planner's class names.
"""

# %% destinations


class PlacementMode(StrEnum):
    """
    How a step that puts an object down names where.
    """

    POSE = "pose"
    """
    At an exact pose.
    """

    SURFACE = "surface"
    """
    On or in an annotated surface of the environment, at a free spot found when the step
    runs.
    """

    ZONE = "zone"
    """
    Into a named zone of the robot profile, at the free spot within reach nearest its
    centre, found when the plan is grounded.
    """

    ON_TOP_OF = "on_top_of"
    """
    On top of another object, wherever that object stands when the plan is grounded.
    """

    MARKER = "marker"
    """
    At a marker dragged across the scene: its position and heading, resting on the
    surface the marker snapped to.
    """

    INTO = "into"
    """
    Into a container object, such as a tote: let go from above its rim over a free spot
    of its floor, found when the plan is grounded, so it comes to rest inside and moves
    with the container from then on.
    """


class DestinationKey(StrEnum):
    """
    The keys of where a step puts an object down.
    """

    PLACEMENT = "placement"
    """
    Whether the object goes to a pose or onto a surface.
    """

    POSE = "pose"
    """
    The pose.
    """

    SURFACE_TYPE = "surfaceType"
    """
    The class of the surface.
    """

    SURFACE_NAME = "surfaceName"
    """
    The surface.
    """

    ZONE = "zone"
    """
    The named zone.
    """

    OBJECT = "object"
    """
    The object the step puts its object on top of, or into.
    """

    CONTAINER = "container"
    """
    The container a pose found once the plan was grounded lets its object go into.
    """


@dataclass(kw_only=True)
class Destination(JsonDocument):
    """
    Where a step puts an object down: at a pose, or on or in a surface of the
    environment; the value of a field that accepts a surface.
    """

    placement: PlacementMode = document_field(
        DestinationKey.PLACEMENT, default=PlacementMode.POSE
    )
    """
    Whether the object goes to :attr:`pose` or onto a surface.
    """

    pose: Optional[Pose] = document_field(DestinationKey.POSE, default=None)
    """
    The pose in world coordinates the object is put down at; at a marker, the marker's
    pose, resting on the surface below it.
    """

    surface_type: Optional[str] = document_field(
        DestinationKey.SURFACE_TYPE, default=None
    )
    """
    The class name of the surface annotation the object is put on or in.
    """

    surface_name: Optional[str] = document_field(
        DestinationKey.SURFACE_NAME, default=None
    )
    """
    The name of one surface annotation, or None for any surface of the type.
    """

    zone: Optional[str] = document_field(DestinationKey.ZONE, default=None)
    """
    The identifier of the robot profile's zone the object is put into.
    """

    object: Optional[str] = document_field(DestinationKey.OBJECT, default=None)
    """
    The identity of the object, or the reference to the object a detection finds, that
    the step puts its object on top of or into.
    """

    container: Optional[str] = document_field(DestinationKey.CONTAINER, default=None)
    """
    For a pose an :attr:`PlacementMode.INTO` destination resolved to once the plan was
    grounded, the identity of the container the object is let go into there, which it
    comes to rest in; None for any other destination.
    """

    @property
    def is_grounded_late(self) -> bool:
        """
        Whether the pose the object goes to is only known once the plan is grounded: in
        a zone, on top of an object, at a marker or into a container.
        """
        return self.placement in (
            PlacementMode.ZONE,
            PlacementMode.ON_TOP_OF,
            PlacementMode.MARKER,
            PlacementMode.INTO,
        )


# %% constraints


class StepConstraintKey(StrEnum):
    """
    The keys of a constraint attached to a step.
    """

    TEXT = "text"
    """
    The constraint as it was written.
    """

    MONITOR_TYPE = "monitorType"
    """
    The monitor the sentence means.
    """

    MONITOR = "monitor"
    """
    The monitor observed while the step runs.
    """

    SWITCH = "switch"
    """
    The switch of the step's action the constraint turns on.
    """


@dataclass(kw_only=True)
class StepConstraint(JsonDocument):
    """
    A constraint written in plain language and what it compiled to: a monitor the live
    publisher observes, a switch of the step's own action, both or neither.
    """

    text: str = document_field(StepConstraintKey.TEXT)
    """
    The constraint as it was written.
    """

    monitor_type: Optional[ConstraintMonitorType] = document_field(
        StepConstraintKey.MONITOR_TYPE, default=None
    )
    """
    The monitor the sentence means, or None when no rule matches it.
    """

    monitor: Optional[MonitorSpecification] = document_field(
        StepConstraintKey.MONITOR, default=None
    )
    """
    The monitor the live publisher observes while the step runs, or None when the
    sentence names nothing to observe.
    """

    switch: Optional[str] = document_field(StepConstraintKey.SWITCH, default=None)
    """
    The boolean field of the step's action the constraint turns on, or None.
    """


class EnvironmentAnnotationsKey(StrEnum):
    """
    The keys of an environment's semantic annotations.
    """

    ANNOTATIONS = "annotations"
    """
    The annotations, each its class's identifier and its name.
    """


@dataclass(kw_only=True)
class EnvironmentAnnotations(JsonDocument):
    """
    The semantic annotations of an environment as a plan run finds them, so an
    annotation field offers their names; none without the CRAM workspace.
    """

    annotations: List[SurfaceDescription] = document_field(
        EnvironmentAnnotationsKey.ANNOTATIONS, default_factory=list
    )
    """
    The annotations, sorted by class and name.
    """


class LoadedEnvironmentKey(StrEnum):
    """
    The keys of the answer to loading a URDF as an environment.
    """

    ENTRY = "entry"
    """
    The written bundle as the catalog lists it.
    """

    MISSING_MESHES = "missingMeshes"
    """
    The mesh references that resolved to no file.
    """


@dataclass(kw_only=True)
class LoadedEnvironment(JsonDocument):
    """
    An environment bundle written from a URDF or xacro file.
    """

    entry: SceneIndexEntry = document_field(LoadedEnvironmentKey.ENTRY)
    """
    The bundle as the catalog's environments list it.
    """

    missing_meshes: List[str] = document_field(
        LoadedEnvironmentKey.MISSING_MESHES, default_factory=list
    )
    """
    The mesh references of the file that resolved to no file, left out of the bundle.
    """


# %% plan


class PlanStepKey(StrEnum):
    """
    The keys of one step of a robot's plan.
    """

    IDENTIFIER = "id"
    """
    The step's identity within the plan.
    """

    SKILL = "skill"
    """
    The robot profile's skill the step was added as.
    """

    ACTION = "action"
    """
    The native action the step is.
    """

    VALUES = "values"
    """
    The values of the action's fields.
    """

    CONSTRAINTS = "constraints"
    """
    The constraints attached to the step.
    """


@dataclass(kw_only=True)
class PlanStep(JsonDocument):
    """
    One native action of a robot's plan with the values of its fields; a step written in
    the format before :data:`CLASS_NAME_FORMAT_VERSION`, naming a step kind, is read as
    the action that kind stood for.
    """

    identifier: str = document_field(PlanStepKey.IDENTIFIER)
    """
    The step's identity within the plan.
    """

    action: str = document_field(PlanStepKey.ACTION)
    """
    The native action's identifier, as the catalog's action schemas name it.
    """

    skill: Optional[str] = document_field(PlanStepKey.SKILL, default=None)
    """
    The stable identifier of the robot profile's skill the step was added as, which
    names its action again when the profile maps the skill to another one; None for a
    step added as a native action.
    """

    values: Dict[str, Any] = document_field(PlanStepKey.VALUES, default_factory=dict)
    """
    The JSON values of the action's fields by field name: an object's identity, an
    annotation's name, an enumeration member's name, a pose, a :class:`Destination`, a
    number, a boolean or a text, as the field's :class:`ActionFieldKind` asks; fields
    left out keep the action's default.
    """

    constraints: List[StepConstraint] = document_field(
        PlanStepKey.CONSTRAINTS, default_factory=list
    )
    """
    The constraints attached to the step.
    """

    @classmethod
    def read_at(cls, data: Any, location: ValueLocation) -> Self:
        """
        Read a step, migrating one that names a step kind; see
        :meth:`JsonDocument.read_at`.
        """
        if isinstance(data, dict) and LegacyStepKey.KIND in data:
            return LegacyPlanStep.read_at(data, location).migrated()
        return super().read_at(data, location)


# %% steps of earlier plans


class LegacyStepKind(StrEnum):
    """
    The step kinds plans named before :data:`CLASS_NAME_FORMAT_VERSION`; read only to
    migrate such plans.
    """

    PARK_ARMS = "park_arms"
    """
    Parked arms.
    """

    MOVE_TORSO = "move_torso"
    """
    Moved the torso to a named height.
    """

    NAVIGATE = "navigate"
    """
    Drove the base to a pose.
    """

    TRANSPORT = "transport"
    """
    Carried an object to a pose or a surface.
    """

    PICK_UP = "pick_up"
    """
    Picked an object up.
    """

    PLACE = "place"
    """
    Put a held object down at a pose or on a surface.
    """


class MigratedAction(StrEnum):
    """
    The native actions the step kinds of earlier plans stood for, named as plans of
    :data:`CLASS_NAME_FORMAT_VERSION` named them, by the planner's class names; frozen,
    since :class:`SavedNames` translates them further.
    """

    PARK_ARMS = "ParkArmsAction"
    """
    Parks arms.
    """

    MOVE_TORSO = "MoveTorsoAction"
    """
    Moves the torso.
    """

    NAVIGATE = "NavigateAction"
    """
    Drives the base.
    """

    TRANSPORT = "TransportAction"
    """
    Carries an object.
    """

    PICK_UP = "PickUpAction"
    """
    Picks an object up.
    """

    PLACE = "PlaceAction"
    """
    Puts a held object down.
    """


class MigratedActionField(StrEnum):
    """
    The fields of the migrated actions the parameters of earlier steps become.
    """

    ARM = "arm"
    """
    The arm.
    """

    TORSO_STATE = "torso_state"
    """
    The torso height.
    """

    OBJECT = "object_designator"
    """
    The object acted on.
    """

    TARGET = "target_location"
    """
    Where the base drives to or the object is put down.
    """


MIGRATED_ACTIONS = MappingProxyType(
    {
        LegacyStepKind.PARK_ARMS: MigratedAction.PARK_ARMS,
        LegacyStepKind.MOVE_TORSO: MigratedAction.MOVE_TORSO,
        LegacyStepKind.NAVIGATE: MigratedAction.NAVIGATE,
        LegacyStepKind.TRANSPORT: MigratedAction.TRANSPORT,
        LegacyStepKind.PICK_UP: MigratedAction.PICK_UP,
        LegacyStepKind.PLACE: MigratedAction.PLACE,
    }
)
"""
The native action each step kind of earlier plans stood for.
"""

DESTINATION_KINDS = frozenset({LegacyStepKind.TRANSPORT, LegacyStepKind.PLACE})
"""
The step kinds of earlier plans whose target was a :class:`Destination`.
"""


class LegacyStepKey(StrEnum):
    """
    The keys of a step of a plan written before :data:`CLASS_NAME_FORMAT_VERSION`.
    """

    IDENTIFIER = "id"
    """
    The step's identity.
    """

    KIND = "kind"
    """
    The step kind, whose presence marks such a step.
    """

    ARM = "arm"
    """
    The arm.
    """

    TORSO_STATE = "torsoState"
    """
    The torso height.
    """

    OBJECT = "object"
    """
    The object acted on.
    """

    TARGET = "target"
    """
    The pose driven to or put down at.
    """

    PLACEMENT = "placement"
    """
    Whether the object went to the pose or onto a surface.
    """

    SURFACE_TYPE = "surfaceType"
    """
    The class of the surface.
    """

    SURFACE_NAME = "surfaceName"
    """
    The surface.
    """

    CONSTRAINTS = "constraints"
    """
    The constraints.
    """


@dataclass(kw_only=True)
class LegacyPlanStep(JsonDocument):
    """
    A step of a plan written before :data:`CLASS_NAME_FORMAT_VERSION`: a step kind with
    kind-specific parameters, read only to migrate it.
    """

    identifier: str = document_field(LegacyStepKey.IDENTIFIER)
    """
    The step's identity.
    """

    kind: LegacyStepKind = document_field(LegacyStepKey.KIND)
    """
    The step kind.
    """

    arm: Optional[str] = document_field(LegacyStepKey.ARM, default=None)
    """
    The name of the arm choice.
    """

    torso_state: Optional[str] = document_field(LegacyStepKey.TORSO_STATE, default=None)
    """
    The name of the torso state.
    """

    object_identifier: Optional[str] = document_field(
        LegacyStepKey.OBJECT, default=None
    )
    """
    The identity of the object acted on.
    """

    target: Optional[Pose] = document_field(LegacyStepKey.TARGET, default=None)
    """
    The pose driven to or put down at.
    """

    placement: PlacementMode = document_field(
        LegacyStepKey.PLACEMENT, default=PlacementMode.POSE
    )
    """
    Whether the object went to :attr:`target` or onto a surface.
    """

    surface_type: Optional[str] = document_field(
        LegacyStepKey.SURFACE_TYPE, default=None
    )
    """
    The class name of the surface annotation.
    """

    surface_name: Optional[str] = document_field(
        LegacyStepKey.SURFACE_NAME, default=None
    )
    """
    The name of one surface annotation.
    """

    constraints: List[StepConstraint] = document_field(
        LegacyStepKey.CONSTRAINTS, default_factory=list
    )
    """
    The constraints, whose switches already named the action's fields.
    """

    def migrated(self) -> PlanStep:
        """
        :return: The step as the native action its kind stood for, with the parameters
            it gave as the action's values.
        """
        values: Dict[str, Any] = {}
        given = {
            MigratedActionField.ARM: self.arm,
            MigratedActionField.TORSO_STATE: self.torso_state,
            MigratedActionField.OBJECT: self.object_identifier,
        }
        for field_name, value in given.items():
            if value is not None:
                values[field_name.value] = value
        target = self.target_value()
        if target is not None:
            values[MigratedActionField.TARGET.value] = target
        return PlanStep(
            identifier=self.identifier,
            action=MIGRATED_ACTIONS[self.kind].value,
            values=values,
            constraints=self.constraints,
        )

    def target_value(self) -> Any:
        """
        :return: The JSON value of the migrated target: a :class:`Destination` for a
            step putting an object down, a pose for a navigation, or None when the step
            gave none.
        """
        if self.kind in DESTINATION_KINDS:
            if self.target is None and self.surface_type is None:
                return None
            return Destination(
                placement=self.placement,
                pose=self.target,
                surface_type=self.surface_type,
                surface_name=self.surface_name,
            ).to_json()
        if self.target is None:
            return None
        return self.target.to_json()


class PlannedRobotKey(StrEnum):
    """
    The keys of one robot of a plan.
    """

    IDENTIFIER = "id"
    """
    The robot's identity within the plan.
    """

    MODEL = "model"
    """
    The robot's annotation class.
    """

    LABEL = "label"
    """
    The robot's display name.
    """

    POSE = "pose"
    """
    Where the robot starts.
    """

    JOINT_POSITIONS = "jointPositions"
    """
    The robot's start posture.
    """

    HELD_OBJECTS = "heldObjects"
    """
    The objects the robot's grippers hold when it starts.
    """

    CONTINUED_FROM = "continuedFrom"
    """
    The mode of the run whose end the robot starts from.
    """

    STEPS = "steps"
    """
    The robot's plan.
    """


@dataclass(kw_only=True)
class PlannedRobot(JsonDocument):
    """
    One robot of a plan: its model, where it starts and what it does.
    """

    identifier: str = document_field(PlannedRobotKey.IDENTIFIER)
    """
    The robot's identity within the plan; it also namespaces the robot's names in the
    built world, so it starts with a letter and holds letters, digits and ``_``.
    """

    model: str = document_field(PlannedRobotKey.MODEL)
    """
    The robot model's identifier, as the catalog lists it.
    """

    label: str = document_field(PlannedRobotKey.LABEL)
    """
    The robot's display name.
    """

    pose: Pose = document_field(PlannedRobotKey.POSE)
    """
    Where the robot's base starts, in world coordinates.
    """

    joint_positions: Dict[str, float] = document_field(
        PlannedRobotKey.JOINT_POSITIONS, default_factory=dict
    )
    """
    Start values of the robot's joints by their full names.

    A robot given none starts a simulated run with its arms parked; one given a posture,
    as a plan continued from where a run left the robot is, starts in it.
    """

    held_objects: Dict[str, str] = document_field(
        PlannedRobotKey.HELD_OBJECTS, default_factory=dict
    )
    """
    The objects of the plan the robot's grippers hold when it starts, as a run that
    picked them up left them: the full name of the tool frame each hangs from, by the
    object's identity.
    """

    continued_from: Optional[RunMode] = document_field(
        PlannedRobotKey.CONTINUED_FROM, default=None
    )
    """
    The mode of the simulated run the robot's start pose, posture and held objects were
    taken from, as a plan continued from where a run left the robot has them; None for a
    robot the plan starts otherwise.

    A run of another mode may not hold the objects as that run did, as with and without
    physics a gripper holds an object differently.
    """

    steps: List[PlanStep] = document_field(PlannedRobotKey.STEPS, default_factory=list)
    """
    The robot's plan, in the order it runs.
    """


class PlannedObjectKey(StrEnum):
    """
    The keys of one object of a plan.
    """

    IDENTIFIER = "id"
    """
    The object's name in the built world.
    """

    MODEL = "model"
    """
    The object model it is a copy of.
    """

    POSE = "pose"
    """
    Where the object starts.
    """

    COLOR = "color"
    """
    The object's colour.
    """

    LAST_SEEN = "lastSeen"
    """
    When the robot's perception last saw the object.
    """


@dataclass(kw_only=True)
class PlannedObject(JsonDocument):
    """
    One free object of a plan, a copy of an object model at a start pose.
    """

    identifier: str = document_field(PlannedObjectKey.IDENTIFIER)
    """
    The name of the object's body in the built world, which steps and constraints name.
    """

    model: str = document_field(PlannedObjectKey.MODEL)
    """
    The identifier of the object model, as the catalog lists it.
    """

    pose: Pose = document_field(PlannedObjectKey.POSE)
    """
    Where the object starts, in world coordinates.
    """

    color: Optional[str] = document_field(PlannedObjectKey.COLOR, default=None)
    """
    The object's colour as a CSS hexadecimal colour, or None for the model's own.
    """

    last_seen: Optional[str] = document_field(PlannedObjectKey.LAST_SEEN, default=None)
    """
    When the attached robot's perception last saw the object where :attr:`pose` puts it,
    as an ISO 8601 time, or None when no look of a robot that sees only what is in view
    saw it.

    It informs the person only: an object of the twin counts as seen.
    """


class PlanKey(StrEnum):
    """
    The keys of a plan.
    """

    FORMAT_VERSION = "formatVersion"
    """
    The format version the plan is written in.
    """

    PLATFORM_VERSION = "platformVersion"
    """
    The version of the platform the plan was saved with.
    """

    NAME = "name"
    """
    The plan's name.
    """

    TASK = "task"
    """
    What the plan does.
    """

    ENVIRONMENT = "environment"
    """
    The environment bundle the plan runs in.
    """

    ROBOTS = "robots"
    """
    The robots.
    """

    SELECTED_ROBOT = "selectedRobot"
    """
    The robot whose plan runs.
    """

    OBJECTS = "objects"
    """
    The free objects.
    """


PLAN_NAME_CHARACTERS = re.compile(r"[A-Za-z0-9_-]+(?: +[A-Za-z0-9_-]+)*")
"""
A plan's name: words of letters, digits, ``_`` or ``-``, separated by spaces.
"""

FILE_NAME_SPACE = "_"
"""
What a space of a plan's name becomes in the names of its demo and recording.
"""


@dataclass(frozen=True)
class PlanName:
    """
    A plan's name as a person gives it, and the file name its demo and recording take.
    """

    text: str
    """
    The name.
    """

    def is_valid(self) -> bool:
        """
        :return: Whether it is words of letters, digits, ``_`` or ``-`` separated by
            spaces, whose file name is a scene name.
        """
        return PLAN_NAME_CHARACTERS.fullmatch(
            self.text
        ) is not None and SceneName.is_valid(self.file_name())

    def file_name(self) -> str:
        """
        :return: The name with each space as :data:`FILE_NAME_SPACE`.
        """
        return self.text.replace(" ", FILE_NAME_SPACE)


@dataclass(kw_only=True)
class PlanDocument(JsonDocument):
    """
    A composed plan: the environment, the robots with their steps, and the free objects;
    the selected robot's steps run when the generated demo runs.
    """

    name: str = document_field(PlanKey.NAME)
    """
    The plan's name; the generated demo's file and recording are named after its
    :meth:`PlanName.file_name`.
    """

    format_version: ProtocolVersion = document_field(
        PlanKey.FORMAT_VERSION, default=PLAN_FORMAT_VERSION
    )
    """
    The format version the plan is written in.

    A plan before :data:`CLASS_NAME_FORMAT_VERSION` is migrated to that version when it
    is read; a plan of that version is translated by :class:`SavedNames` and then
    carries :data:`PLAN_FORMAT_VERSION`.
    """

    task: str = document_field(PlanKey.TASK, default="")
    """
    What the plan does, as the scene picker labels its recording.
    """

    environment: Optional[str] = document_field(PlanKey.ENVIRONMENT, default=None)
    """
    The name of the environment bundle, or None for an empty floor.
    """

    robots: List[PlannedRobot] = document_field(PlanKey.ROBOTS, default_factory=list)
    """
    The robots, in the order they were added.
    """

    selected_robot: Optional[str] = document_field(PlanKey.SELECTED_ROBOT, default=None)
    """
    The identifier of the robot whose plan runs.
    """

    objects: List[PlannedObject] = document_field(PlanKey.OBJECTS, default_factory=list)
    """
    The free objects, in the order they were added.
    """

    platform_version: Optional[str] = document_field(
        PlanKey.PLATFORM_VERSION, default=None
    )
    """
    The version of the platform whose robot profile the plan was last saved with, for
    migrating it when a later platform maps its skills differently; None for a plan
    saved without a profile.
    """

    def __post_init__(self) -> None:
        self.format_version.require_readable_by(CURRENT_VERSION)

    def file_name(self) -> str:
        """
        :return: The name the plan's demo file and recording take, see
            :meth:`PlanName.file_name`.
        """
        return PlanName(self.name).file_name()

    def performing_robot(self) -> Optional[PlannedRobot]:
        """
        :return: The robot whose steps run: the selected one, else the first; None for
            a plan without robots.
        """
        for robot in self.robots:
            if robot.identifier == self.selected_robot:
                return robot
        return self.robots[0] if self.robots else None

    def topics_required_on_the_real_robot(
        self, *, skills: List[Skill]
    ) -> List[RequiredTopic]:
        """
        :param skills: The skills of the robot profile.
        :return: The topics a run of the plan on the real robot needs published: those
            of every skill a step was added as or carries out the action of.
        """
        steps = [step for robot in self.robots for step in robot.steps]
        return [
            RequiredTopic(topic=topic, required_by=skill.label)
            for skill in skills
            if any(
                step.skill == skill.identifier or step.action == skill.action
                for step in steps
            )
            for topic in skill.real_robot_topics
        ]

    @classmethod
    def read_at(cls, data: Any, location: ValueLocation) -> Self:
        """
        Read a plan, migrating one of an earlier format version; see
        :meth:`JsonDocument.read_at`.
        """
        plan = super().read_at(data, location)
        if plan.format_version < CLASS_NAME_FORMAT_VERSION or cls.names_step_kinds(
            data
        ):
            plan.format_version = CLASS_NAME_FORMAT_VERSION
        return plan

    @staticmethod
    def names_step_kinds(data: Any) -> bool:
        """
        :param data: A plan's JSON object.
        :return: Whether a step names a step kind, which a plan without a format version
            may do and which migrates to the planner's class names.
        """
        robots = data.get(PlanKey.ROBOTS, []) if isinstance(data, dict) else []
        return any(
            isinstance(step, dict) and LegacyStepKey.KIND in step
            for robot in robots
            if isinstance(robot, dict)
            for step in robot.get(PlannedRobotKey.STEPS, [])
        )


# %% actions


class ActionFieldKind(StrEnum):
    """
    What a field of a native action holds, which decides how the builder asks for it and
    how the demo converts it.
    """

    BODY = "body"
    """
    An object of the plan, named by its identity.
    """

    ANNOTATION = "annotation"
    """
    A world entity carrying a given semantic annotation class, named by the annotation's
    name.
    """

    ENUM = "enum"
    """
    A member of an enumeration, named by the member's name.
    """

    POSE = "pose"
    """
    A pose in world coordinates.
    """

    POSE_OR_SURFACE = "poseOrSurface"
    """
    A pose, or the free spots of a surface sampled when the step runs.
    """

    NUMBER = "number"
    """
    A real number.
    """

    INTEGER = "integer"
    """
    A whole number.
    """

    BOOLEAN = "boolean"
    """
    A switch that is on or off.
    """

    TEXT = "text"
    """
    A text.
    """

    GRASP = "grasp"
    """
    A grasp, never entered: the demo derives it from the action's arm and object.
    """

    REGION = "region"
    """
    A region of the scene objects are looked for in, a
    :class:`~cramtract.detection.DetectionRegion`.
    """


class ActionGroup(StrEnum):
    """
    The packages of native actions the builder groups its palette by.
    """

    CORE = "core"
    """
    The actions the robot performs directly.
    """

    COMPOSITE = "composite"
    """
    The actions made of other actions.
    """


class ActionFieldKey(StrEnum):
    """
    The keys of one field of an action schema.
    """

    NAME = "name"
    """
    The field's identifier.
    """

    SAVED_MEMBERS = "savedMembers"
    """
    The member identifiers by the names plans saved them under before.
    """

    LABEL = "label"
    """
    The field's display name.
    """

    KIND = "kind"
    """
    What the field holds.
    """

    REQUIRED = "required"
    """
    Whether a step must give the field.
    """

    DEFAULT = "default"
    """
    The value the action takes when a step leaves the field out.
    """

    ENUM_TYPE = "enumType"
    """
    The enumeration of an enumeration field.
    """

    MEMBERS = "members"
    """
    The members of the enumeration.
    """

    ANNOTATION = "annotation"
    """
    The annotation class of an annotation field.
    """

    ACCEPTS_SURFACE = "acceptsSurface"
    """
    Whether a pose field also takes a surface.
    """

    DERIVED_FROM = "derivedFrom"
    """
    The fields a derived field is computed from.
    """

    DOCUMENTATION = "documentation"
    """
    What the field means.
    """


@dataclass(kw_only=True)
class ActionField(JsonDocument):
    """
    One keyword argument of a native action the builder offers, with what it holds.
    """

    name: str = document_field(ActionFieldKey.NAME)
    """
    The field's identifier, which a step's values are keyed by and which stays when the
    planner renames the field: its name when the bridge pinned the action.
    """

    label: str = document_field(ActionFieldKey.LABEL)
    """
    The display name.
    """

    kind: ActionFieldKind = document_field(ActionFieldKey.KIND)
    """
    What the field holds.
    """

    required: bool = document_field(ActionFieldKey.REQUIRED)
    """
    Whether a step must give the field before its demo runs.
    """

    default: Any = document_field(ActionFieldKey.DEFAULT, default=None)
    """
    The JSON form of the value the action takes when a step leaves the field out, or
    None when it has none or none JSON can hold.
    """

    enum_type: Optional[str] = document_field(ActionFieldKey.ENUM_TYPE, default=None)
    """
    The identifier of the enumeration of an :attr:`ActionFieldKind.ENUM` field, such as
    ``torso_state``.
    """

    members: List[str] = document_field(ActionFieldKey.MEMBERS, default_factory=list)
    """
    The identifiers of the enumeration's members, in their order, such as ``high``.
    """

    saved_members: Dict[str, str] = document_field(
        ActionFieldKey.SAVED_MEMBERS, default_factory=dict
    )
    """
    The identifier of each member by the name plans of
    :data:`ACTION_IDENTIFIER_FORMAT_VERSION` and earlier saved it under, the planner's
    member name then, such as ``HIGH``.
    """

    annotation: Optional[str] = document_field(ActionFieldKey.ANNOTATION, default=None)
    """
    The identifier of the semantic annotation class an
    :attr:`ActionFieldKind.ANNOTATION` field names an entity of, such as ``handle``.
    """

    accepts_surface: bool = document_field(
        ActionFieldKey.ACCEPTS_SURFACE, default=False
    )
    """
    Whether the field takes a surface besides a pose; its value is then a
    :class:`Destination`.
    """

    derived_from: List[str] = document_field(
        ActionFieldKey.DERIVED_FROM, default_factory=list
    )
    """
    The names of the fields an :attr:`ActionFieldKind.GRASP` field is derived from: the
    arm and the object.
    """

    documentation: str = document_field(ActionFieldKey.DOCUMENTATION, default="")
    """
    What the field means, as its attribute docstring says, or the empty text.
    """


class HiddenActionFieldKey(StrEnum):
    """
    The keys of a field the builder leaves at its default.
    """

    NAME = "name"
    """
    The field's keyword argument.
    """

    TYPE = "type"
    """
    The field's type.
    """


@dataclass(kw_only=True)
class HiddenActionField(JsonDocument):
    """
    A field with a default whose type the builder has no form control for; the action
    keeps its default.
    """

    name: str = document_field(HiddenActionFieldKey.NAME)
    """
    The keyword argument.
    """

    type_name: str = document_field(HiddenActionFieldKey.TYPE)
    """
    The field's type as text, or why it cannot be resolved.
    """


class ActionSchemaKey(StrEnum):
    """
    The keys of one action schema.
    """

    NAME = "name"
    """
    The action's identifier.
    """

    MODULE = "module"
    """
    The module defining the class.
    """

    LABEL = "label"
    """
    The action's display name.
    """

    SAVED_AS = "savedAs"
    """
    The names plans saved the action under before the protocol named it.
    """

    GROUP = "group"
    """
    The package the action belongs to.
    """

    DOCUMENTATION = "documentation"
    """
    What the action does.
    """

    FIELDS = "fields"
    """
    The fields a step gives.
    """

    HIDDEN = "hidden"
    """
    The fields left at their default.
    """

    AVAILABLE = "available"
    """
    Whether a step can be this action.
    """

    UNAVAILABLE_REASON = "unavailableReason"
    """
    Why a step cannot be this action.
    """


@dataclass(kw_only=True)
class ActionSchema(JsonDocument):
    """
    A native action of the CRAM workspace as the builder offers it: its fields, read
    from the action's dataclass fields, and whether every required one has a form
    control.
    """

    name: str = document_field(ActionSchemaKey.NAME)
    """
    The action's identifier, which plans name it by and which stays when the planner
    renames its class, such as ``pick_up``.
    """

    module: str = document_field(ActionSchemaKey.MODULE)
    """
    The module defining the class.
    """

    label: str = document_field(ActionSchemaKey.LABEL)
    """
    The display name: the words of the class name without the ``Action`` suffix.
    """

    group: str = document_field(ActionSchemaKey.GROUP)
    """
    The package below the actions package the module lies in, mostly an
    :class:`ActionGroup` value.
    """

    documentation: str = document_field(ActionSchemaKey.DOCUMENTATION, default="")
    """
    The first paragraph of the class's docstring, or the empty text.
    """

    fields: List[ActionField] = document_field(
        ActionSchemaKey.FIELDS, default_factory=list
    )
    """
    The fields a step gives, required ones first, in the order the class declares them.
    """

    hidden: List[HiddenActionField] = document_field(
        ActionSchemaKey.HIDDEN, default_factory=list
    )
    """
    The fields with a default the builder has no form control for.
    """

    available: bool = document_field(ActionSchemaKey.AVAILABLE, default=True)
    """
    Whether a step can be this action.
    """

    unavailable_reason: Optional[str] = document_field(
        ActionSchemaKey.UNAVAILABLE_REASON, default=None
    )
    """
    Why a step cannot be this action, or None for an available one.
    """

    saved_as: List[str] = document_field(ActionSchemaKey.SAVED_AS, default_factory=list)
    """
    The names plans of format 1.1 and earlier saved the action under, the planner's
    class names then, so such plans are translated to :attr:`name` when read.
    """

    def field_named(self, name: str) -> Optional[ActionField]:
        """
        :param name: A keyword argument.
        :return: The field of that name, or None.
        """
        for candidate in self.fields:
            if candidate.name == name:
                return candidate
        return None


class FailedActionModuleKey(StrEnum):
    """
    The keys of an action module that cannot be imported.
    """

    MODULE = "module"
    """
    The module's name.
    """

    ERROR = "error"
    """
    What importing it raised.
    """


@dataclass(kw_only=True)
class FailedActionModule(JsonDocument):
    """
    A module of the actions package that cannot be imported, so its actions are not
    offered.
    """

    module: str = document_field(FailedActionModuleKey.MODULE)
    """
    The module's name.
    """

    error: str = document_field(FailedActionModuleKey.ERROR)
    """
    The class and message of the error importing it raised.
    """


class ActionCatalogKey(StrEnum):
    """
    The keys of the discovered actions.
    """

    ACTIONS = "actions"
    """
    The action schemas.
    """

    FAILED_MODULES = "failedModules"
    """
    The action modules that cannot be imported.
    """


@dataclass(kw_only=True)
class ActionCatalog(JsonDocument):
    """
    The native actions found in the CRAM workspace's actions package.
    """

    actions: List[ActionSchema] = document_field(
        ActionCatalogKey.ACTIONS, default_factory=list
    )
    """
    The action schemas, core actions first, then by label.
    """

    failed_modules: List[FailedActionModule] = document_field(
        ActionCatalogKey.FAILED_MODULES, default_factory=list
    )
    """
    The modules that cannot be imported, sorted by name.
    """


# %% catalog


class RobotModelKey(StrEnum):
    """
    The keys of one robot model of the catalog.
    """

    NAME = "name"
    """
    The robot's identifier.
    """

    LABEL = "label"
    """
    The robot's display name.
    """

    MODULE = "module"
    """
    The module defining the class.
    """

    SAVED_AS = "savedAs"
    """
    The names plans saved the robot under before the protocol named it.
    """

    CHOICES = "choices"
    """
    The members of the enumerations whose choices depend on the robot.
    """

    STANDING_HEIGHT = "standingHeight"
    """
    How high the robot's root stands above the floor when it stands on it.
    """


@dataclass(kw_only=True)
class RobotModel(JsonDocument):
    """
    A robot annotation of the CRAM workspace and what its parts let it do.
    """

    name: str = document_field(RobotModelKey.NAME)
    """
    The robot's identifier, which plans name it by and which stays when the planner
    renames its annotation class, such as ``pr2``.
    """

    label: str = document_field(RobotModelKey.LABEL, default="")
    """
    The robot's display name, such as ``PR2``; empty in catalogs written before, which
    show the identifier.
    """

    module: str = document_field(RobotModelKey.MODULE)
    """
    The module defining the annotation class.
    """

    saved_as: List[str] = document_field(RobotModelKey.SAVED_AS, default_factory=list)
    """
    The names plans of format 1.1 and earlier saved the robot under, the class names of
    its annotation then, so such plans are translated to :attr:`name` when read.
    """

    choices: Dict[str, List[str]] = document_field(
        RobotModelKey.CHOICES, default_factory=dict
    )
    """
    The identifiers of the members the robot's parts allow, by the identifier of their
    enumeration: the arm choices of its arms, the torso states when it has a torso and
    none otherwise. An enumeration not listed offers all its members.
    """

    standing_height: float = document_field(RobotModelKey.STANDING_HEIGHT, default=0.0)
    """
    How high the robot's root stands above the floor, in metres, when its joints are at
    zero and its feet or base rest on the floor, so a new robot is placed that high; 0
    for robots whose root is on the floor, more for one whose root is its pelvis.
    """


class ObjectModelKey(StrEnum):
    """
    The keys of one object model of the catalog.
    """

    IDENTIFIER = "id"
    """
    The model's file name.
    """

    NAME = "name"
    """
    The model's display name.
    """

    DESCRIPTION = "description"
    """
    The model's short description for people.
    """

    GROUP = "group"
    """
    The group the model is offered in, such as its library's category.
    """

    THUMBNAIL = "thumbnail"
    """
    The address of the model's picture.
    """

    CONTAINER = "container"
    """
    Whether the model holds things a step puts into it.
    """


@dataclass(kw_only=True)
class ObjectModel(JsonDocument):
    """
    A mesh a plan can place copies of as free objects.
    """

    identifier: str = document_field(ObjectModelKey.IDENTIFIER)
    """
    The mesh's file name, served below :attr:`PlanBuilderRoute.OBJECT_FILES`.
    """

    name: str = document_field(ObjectModelKey.NAME)
    """
    The model's display name, the file name without its suffix.
    """

    description: Optional[str] = document_field(
        ObjectModelKey.DESCRIPTION, default=None
    )
    """
    The model's short description, or None where its library gives none.
    """

    group: Optional[str] = document_field(ObjectModelKey.GROUP, default=None)
    """
    The group the model is offered in, or None for a model of no group.
    """

    thumbnail: Optional[str] = document_field(ObjectModelKey.THUMBNAIL, default=None)
    """
    The model's picture, relative to the plan builder's routes, or None while it has
    none.
    """

    container: Optional[bool] = document_field(ObjectModelKey.CONTAINER, default=None)
    """
    True for a model that holds things a step puts into it, as its library's collection
    says (a frame for a container volume); None, and left out, for any other.
    """


# %% demos


class RequiredTopicKey(StrEnum):
    """
    The keys of a topic a run on the real robot requires.
    """

    TOPIC = "topic"
    """
    The topic.
    """

    REQUIRED_BY = "requiredBy"
    """
    The skill whose steps need it.
    """


@dataclass(kw_only=True)
class RequiredTopic(JsonDocument):
    """
    A topic a run on the real robot needs published because a step of its plan reads it,
    such as a sensor's.
    """

    topic: str = document_field(RequiredTopicKey.TOPIC)
    """
    The topic's name.
    """

    required_by: str = document_field(RequiredTopicKey.REQUIRED_BY)
    """
    The label of the skill whose steps need it.
    """


class DemoDocumentKey(StrEnum):
    """
    The keys of what a generated demo runs.
    """

    PLAN = "plan"
    """
    The plan.
    """

    ENVIRONMENT_DIRECTORY = "environmentDirectory"
    """
    The environment bundle's directory.
    """

    ZONES = "zones"
    """
    The named zones of the robot profile.
    """

    SAFETY = "safety"
    """
    The safety limits of the robot profile.
    """

    PERCEPTION = "perception"
    """
    How the robot profile's perception is asked.
    """

    GRASP_CLOSING_AXIS = "graspClosingAxis"
    """
    The axis of an object taken from above the robot profile's hand closes along.
    """

    CAMERA_MOUNT = "cameraMount"
    """
    How the robot profile says its camera is mounted.
    """

    BASE_IN_PHYSICS = "baseInPhysics"
    """
    How the robot profile has a run in physics move a walking robot's base.
    """

    REQUIRED_TOPICS = "requiredTopics"
    """
    The topics a run on the real robot needs published for the plan's steps.
    """

    ENVIRONMENT_LAYOUT = "environmentLayout"
    """
    Where a person moved the environment's bodies.
    """


@dataclass(kw_only=True)
class DemoDocument(JsonDocument):
    """
    What a generated demo runs: the plan, with where its environment bundle was found
    when the demo was generated, so the demo finds it in any scenes directory.
    """

    plan: PlanDocument = document_field(DemoDocumentKey.PLAN)
    """
    The plan.
    """

    environment_directory: Optional[str] = document_field(
        DemoDocumentKey.ENVIRONMENT_DIRECTORY, default=None
    )
    """
    The absolute path of the plan's environment bundle, or None for an empty floor.
    """

    zones: List[Zone] = document_field(DemoDocumentKey.ZONES, default_factory=list)
    """
    The robot profile's named zones the plan's steps may name.
    """

    safety: Optional[SafetyLimits] = document_field(
        DemoDocumentKey.SAFETY, default=None
    )
    """
    The robot profile's safety limits every motion of the run is held to, or None.
    """

    perception: PerceptionSettings = document_field(
        DemoDocumentKey.PERCEPTION, default_factory=PerceptionSettings
    )
    """
    How the robot profile's perception is asked.
    """

    grasp_closing_axis: GraspClosingAxis = document_field(
        DemoDocumentKey.GRASP_CLOSING_AXIS, default=GraspClosingAxis.X
    )
    """
    The axis of an object taken from above, in its own frame, the robot profile's hand
    closes along.
    """

    camera_mount: Optional[CameraMount] = document_field(
        DemoDocumentKey.CAMERA_MOUNT, default=None
    )
    """
    How the robot profile says the robot's camera is mounted, which decides whether a
    grasp turns the camera to its object first; None leaves it to the robot's parts.
    """

    base_in_physics: Optional[BaseInPhysics] = document_field(
        DemoDocumentKey.BASE_IN_PHYSICS, default=None
    )
    """
    How the robot profile has a run in physics move the base of a robot that walks on
    legs; None walks it on its legs all the time.
    """

    required_topics: List[RequiredTopic] = document_field(
        DemoDocumentKey.REQUIRED_TOPICS, default_factory=list
    )
    """
    The topics a run on the real robot needs published for the plan's steps, as the
    robot profile's skills name them; a run missing one is refused before it moves.
    """

    environment_layout: Optional[EnvironmentLayout] = document_field(
        DemoDocumentKey.ENVIRONMENT_LAYOUT, default=None
    )
    """
    Where a person moved bodies of the plan's environment, which the run's world stands
    them at; None leaves every body where the environment bundle places it.
    """


class DemoOption(StrEnum):
    """
    The options of a generated demo's command line, which the plan builder starts it
    with and cramera-bridge's plan demo command reads.
    """

    STAGE = "--stage"
    """
    Only build the world and publish it until the process is stopped.
    """

    PORT = "--port"
    """
    The port the world is published on.
    """

    LIFELINE = "--lifeline"
    """
    End when standard input closes, which happens when the process that started the demo
    ends.
    """

    EXECUTOR = "--executor"
    """
    How the plan's motions are executed, an :class:`ExecutorKind` value; kinematically
    when it is left out.
    """

    GROUNDING = "--grounding"
    """
    A file holding the grounding a passed validation made of the plan, see
    :class:`~cramtract.validation.ValidatedGrounding`, which a simulated run
    performs instead of grounding the plan again; the plan is grounded as it runs when
    it is left out.
    """


# %% runs


class RunMode(StrEnum):
    """
    What a started demo does.
    """

    STAGE = "stage"
    """
    Builds the world and publishes it until it is stopped, so objects can be placed in
    it.
    """

    PERFORM = "perform"
    """
    Performs the selected robot's plan, records it and saves the recording.
    """

    SIMULATE = "simulate"
    """
    Performs the selected robot's plan in a physics simulation, records it and saves the
    recording.
    """

    ROBOT = "robot"
    """
    Performs the selected robot's plan on the real robot, once the plan passed its
    validation; it has no executor unless the robot profile names one.
    """

    @property
    def default_executor(self) -> Optional[ExecutorKind]:
        """
        How a run of this mode executes unless the robot profile says otherwise; None
        for a mode that performs nothing and for one only a profile can execute.
        """
        return DEFAULT_EXECUTORS.get(self)

    @property
    def performs_plan(self) -> bool:
        """
        Whether a run of this mode performs the plan, rather than only staging its
        world.
        """
        return self is not RunMode.STAGE

    @property
    def needs_validation(self) -> bool:
        """
        Whether a run of this mode starts only for a plan that passed its validation.
        """
        return self is RunMode.ROBOT


DEFAULT_EXECUTORS = MappingProxyType(
    {RunMode.PERFORM: ExecutorKind.KINEMATIC, RunMode.SIMULATE: ExecutorKind.PHYSICS}
)
"""
How each run mode that performs the plan executes it unless a robot profile names
another executor.
"""
