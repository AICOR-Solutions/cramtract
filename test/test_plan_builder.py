"""
The plan builder's plans, catalog, constraints and demo runs.
"""

from __future__ import annotations

import pytest

from cramtract.exceptions import (
    InvalidDocumentValue,
    UnexpectedDocumentField,
    UnsupportedProtocolVersion,
)
from cramtract.geometry import Pose
from cramtract.live_messages import (
    ConstraintMonitorType,
    MonitorParameterKey,
    MonitorSpecificationKey,
)
from cramtract.plan_builder import (
    CLASS_NAME_FORMAT_VERSION,
    ActionCatalog,
    ActionCatalogKey,
    ActionFieldKind,
    ActionFieldKey,
    ActionGroup,
    ActionSchemaKey,
    ObjectModel,
    ObjectModelKey,
    DemoDocument,
    DemoDocumentKey,
    Destination,
    DestinationKey,
    LegacyStepKey,
    LegacyStepKind,
    MIGRATED_ACTIONS,
    MigratedAction,
    MigratedActionField,
    PLAN_FORMAT_VERSION,
    PlacementMode,
    PlanDocument,
    PlanKey,
    PlannedObjectKey,
    PlannedRobot,
    PlannedRobotKey,
    PlanStepKey,
    RequiredTopic,
    RobotModel,
    RobotModelKey,
    RunMode,
    StepConstraintKey,
)
from cramtract.robot_profile import (
    BaseInPhysics,
    CameraMount,
    ExecutorKind,
    GraspClosingAxis,
    PerceptionSettings,
    SafetyLimits,
    Skill,
)
from cramtract.version import CURRENT_VERSION, UNVERSIONED

# %% plans


def test_a_plan_reads_its_robots_steps_and_objects(read_json):
    data = read_json("plan_builder/plan.json")
    plan = PlanDocument.from_json(data)
    written_robot = data[PlanKey.ROBOTS][0]
    written_steps = written_robot[PlannedRobotKey.STEPS]
    robot, standing = plan.robots
    assert robot.pose == Pose.from_json(written_robot[PlannedRobotKey.POSE])
    assert robot.joint_positions == written_robot[PlannedRobotKey.JOINT_POSITIONS]
    assert [step.action for step in robot.steps] == [
        written[PlanStepKey.ACTION] for written in written_steps
    ]
    assert [step.values for step in robot.steps] == [
        written[PlanStepKey.VALUES] for written in written_steps
    ]
    assert standing.steps == []
    assert plan.selected_robot == data[PlanKey.SELECTED_ROBOT]
    assert plan.objects[0].pose == Pose.from_json(
        data[PlanKey.OBJECTS][0][PlannedObjectKey.POSE]
    )


def test_a_robot_reads_the_objects_its_grippers_hold_by_the_tool_frame_holding_each():
    robot = PlannedRobot.from_json(
        {
            PlannedRobotKey.IDENTIFIER: "robot_1",
            PlannedRobotKey.MODEL: "tracy",
            PlannedRobotKey.LABEL: "Tracy",
            PlannedRobotKey.POSE: [0, 0, 0, 0, 0, 0, 1],
            PlannedRobotKey.HELD_OBJECTS: {"red_cube": "robot_1/l_gripper_tool_frame"},
        }
    )
    assert robot.held_objects == {"red_cube": "robot_1/l_gripper_tool_frame"}
    assert PlannedRobot.from_json(robot.to_json()) == robot


def test_a_robot_of_an_earlier_plan_holds_nothing(read_json):
    robot, standing = PlanDocument.from_json(read_json("plan_builder/plan.json")).robots
    assert robot.held_objects == {} and standing.held_objects == {}


def test_a_robot_continued_from_a_run_reads_the_mode_of_that_run():
    robot = PlannedRobot.from_json(
        {
            PlannedRobotKey.IDENTIFIER: "robot_1",
            PlannedRobotKey.MODEL: "tracy",
            PlannedRobotKey.LABEL: "Tracy",
            PlannedRobotKey.POSE: [0, 0, 0, 0, 0, 0, 1],
            PlannedRobotKey.HELD_OBJECTS: {"red_cube": "robot_1/l_gripper_tool_frame"},
            PlannedRobotKey.CONTINUED_FROM: RunMode.PERFORM,
        }
    )
    assert robot.continued_from == RunMode.PERFORM
    assert PlannedRobot.from_json(robot.to_json()) == robot


def test_a_robot_of_an_earlier_plan_was_continued_from_no_run(read_json):
    robot, standing = PlanDocument.from_json(read_json("plan_builder/plan.json")).robots
    assert robot.continued_from is None and standing.continued_from is None
    assert PlannedRobotKey.CONTINUED_FROM not in robot.to_json()


def test_a_step_keeps_the_monitor_and_the_switch_its_constraints_compiled_to(
    read_json,
):
    data = read_json("plan_builder/plan.json")
    transport = PlanDocument.from_json(data).robots[0].steps[2]
    upright, looking = transport.constraints
    written = data[PlanKey.ROBOTS][0][PlannedRobotKey.STEPS][2][
        PlanStepKey.CONSTRAINTS
    ][0]
    assert upright.monitor.monitor_type is ConstraintMonitorType.VECTORS_ALIGNED
    assert (
        upright.monitor.parameters[MonitorParameterKey.TIP_LINK]
        == written[StepConstraintKey.MONITOR][MonitorSpecificationKey.PARAMETERS][
            MonitorParameterKey.TIP_LINK
        ]
    )
    assert upright.switch is None
    assert looking.monitor is None
    assert looking.switch == written_looking_switch(data)


def written_looking_switch(data):
    """
    :param data: The test plan's JSON.
    :return: The switch its looking constraint names.
    """
    step = data[PlanKey.ROBOTS][0][PlannedRobotKey.STEPS][2]
    return step[PlanStepKey.CONSTRAINTS][1][StepConstraintKey.SWITCH]


def test_a_plan_round_trips(read_json):
    plan = PlanDocument.from_json(read_json("plan_builder/plan.json"))
    assert PlanDocument.from_json(plan.to_json()) == plan


def test_left_out_fields_take_their_defaults(read_json):
    plan = PlanDocument.from_json(read_json("plan_builder/plan_with_defaults.json"))
    step = plan.robots[0].steps[0]
    assert plan.format_version == PLAN_FORMAT_VERSION
    assert plan.environment is None and plan.selected_robot is None
    assert plan.task == ""
    assert step.values == {} and step.constraints == []
    assert plan.objects[0].color is None


def test_a_written_plan_names_the_plan_format_version():
    written = PlanDocument(name="empty").to_json()
    assert written[PlanKey.FORMAT_VERSION] == PLAN_FORMAT_VERSION.to_json()
    assert PLAN_FORMAT_VERSION.major == CURRENT_VERSION.major
    assert PlanKey.ENVIRONMENT not in written


# %% plans of earlier versions


def test_every_step_kind_names_an_action():
    assert set(MIGRATED_ACTIONS) == set(LegacyStepKind)
    assert set(MIGRATED_ACTIONS.values()) == set(MigratedAction)


def test_a_migrated_put_down_keeps_its_pose_as_a_destination(read_json):
    data = read_json("plan_builder/legacy/unfinished_place.json")
    place, pick_up = PlanDocument.from_json(data).robots[0].steps
    written = data[PlanKey.ROBOTS][0][PlannedRobotKey.STEPS][0]
    assert place.action == MigratedAction.PLACE
    assert place.values == {
        MigratedActionField.OBJECT: written[LegacyStepKey.OBJECT],
        MigratedActionField.ARM: written[LegacyStepKey.ARM],
    }
    assert pick_up.action == MigratedAction.PICK_UP


def test_a_migrated_pose_destination_reads_as_a_destination(read_json):
    data = read_json("plan_builder/legacy/plan.json")
    transport = PlanDocument.from_json(data).robots[0].steps[2]
    destination = Destination.from_json(transport.values[MigratedActionField.TARGET])
    assert destination.placement is PlacementMode.SURFACE
    assert destination.pose is None
    assert (
        destination.surface_type
        == data[PlanKey.ROBOTS][0][PlannedRobotKey.STEPS][2][LegacyStepKey.SURFACE_TYPE]
    )


@pytest.mark.parametrize(
    "relative_path", ["plan_builder/plan.json", "plan_builder/legacy/plan.json"]
)
def test_a_step_key_this_version_does_not_know_is_dropped_by_default(
    read_json, relative_path
):
    data = read_json(relative_path)
    expected = PlanDocument.from_json(data)
    data[PlanKey.ROBOTS][0][PlannedRobotKey.STEPS][0]["unknown"] = 1
    assert PlanDocument.from_json(data) == expected


@pytest.mark.parametrize(
    "relative_path", ["plan_builder/plan.json", "plan_builder/legacy/plan.json"]
)
def test_a_strict_reading_of_a_plan_refuses_a_step_key_it_does_not_know(
    read_json, relative_path
):
    data = read_json(relative_path)
    assert PlanDocument.from_json(data, strict=True) == PlanDocument.from_json(data)
    data[PlanKey.ROBOTS][0][PlannedRobotKey.STEPS][0]["unknown"] = 1
    with pytest.raises(UnexpectedDocumentField) as raised:
        PlanDocument.from_json(data, strict=True)
    assert raised.value.keys == ("unknown",)


def test_a_migrated_plan_carries_the_class_name_format_version(read_json):
    data = read_json("plan_builder/legacy/plan.json")
    assert data[PlanKey.FORMAT_VERSION] == CURRENT_VERSION.to_json()
    plan = PlanDocument.from_json(data)
    assert plan.format_version == CLASS_NAME_FORMAT_VERSION
    unversioned = PlanDocument.from_json(
        {PlanKey.FORMAT_VERSION: UNVERSIONED.to_json(), PlanKey.NAME: "old"}
    )
    assert unversioned.format_version == CLASS_NAME_FORMAT_VERSION


def test_a_destination_names_its_placement_pose_and_surface():
    destination = Destination(surface_type="Table", placement=PlacementMode.SURFACE)
    written = destination.to_json()
    assert written[DestinationKey.PLACEMENT] == PlacementMode.SURFACE
    assert DestinationKey.POSE not in written
    assert Destination.from_json(written) == destination


def test_a_zone_on_top_of_or_marker_destination_is_only_known_once_grounded():
    zone = Destination(placement=PlacementMode.ZONE, zone="left_tray")
    on_top = Destination(placement=PlacementMode.ON_TOP_OF, object="detected:step_2")
    marker = Destination(
        placement=PlacementMode.MARKER, pose=Pose(0.6, 0.2, 0.88, 0, 0, 0, 1)
    )
    for destination in (zone, on_top, marker):
        assert destination.is_grounded_late
        assert Destination.from_json(destination.to_json()) == destination
    assert on_top.to_json()[DestinationKey.OBJECT] == "detected:step_2"
    assert not Destination(pose=Pose(0, 0, 0, 0, 0, 0, 1)).is_grounded_late


def test_an_into_destination_names_its_container_and_is_only_known_once_grounded():
    into = Destination(placement=PlacementMode.INTO, object="tote")
    assert into.is_grounded_late
    assert into.to_json() == {
        DestinationKey.PLACEMENT: PlacementMode.INTO,
        DestinationKey.OBJECT: "tote",
    }
    assert Destination.from_json(into.to_json()) == into


def test_a_resolved_pose_keeps_the_container_its_object_is_let_go_into():
    resolved = Destination(pose=Pose(0.6, 0.2, 1.0, 0, 0, 0, 1), container="tote")
    assert not resolved.is_grounded_late
    assert resolved.to_json()[DestinationKey.CONTAINER] == "tote"
    assert Destination.from_json(resolved.to_json()) == resolved
    assert (
        DestinationKey.CONTAINER
        not in Destination(pose=Pose(0, 0, 0, 0, 0, 0, 1)).to_json()
    )


def test_an_object_model_says_whether_it_is_a_container():
    tote = ObjectModel(
        identifier="library/tote/model.urdf", name="Tote", container=True
    )
    assert tote.to_json()[ObjectModelKey.CONTAINER] is True
    assert ObjectModel.from_json(tote.to_json()) == tote
    cube = ObjectModel(identifier="cube.stl", name="cube")
    assert not cube.container
    assert ObjectModelKey.CONTAINER not in cube.to_json()


def test_a_plan_of_another_major_version_is_refused(read_json):
    with pytest.raises(UnsupportedProtocolVersion):
        PlanDocument.from_json(
            read_json("plan_builder/invalid/plan_from_next_major_version.json")
        )


@pytest.mark.parametrize(
    "file_name",
    [
        "plan_with_unknown_step_kind.json",
        "plan_with_short_pose.json",
        "plan_with_values_that_are_no_object.json",
    ],
)
def test_a_plan_with_a_malformed_value_is_refused(read_json, file_name):
    with pytest.raises(InvalidDocumentValue):
        PlanDocument.from_json(read_json(f"plan_builder/invalid/{file_name}"))


# %% catalog


def test_a_robot_model_stands_on_the_floor_unless_it_names_a_height():
    standing = RobotModel(name="unitree_g1", module="robots", standing_height=0.7923)
    written = standing.to_json()
    assert written[RobotModelKey.STANDING_HEIGHT] == 0.7923
    assert RobotModel.from_json(written) == standing
    assert (
        RobotModel.from_json({"name": "pr2", "module": "robots"}).standing_height == 0
    )


# %% actions


def test_an_action_schema_reads_its_fields_and_enumerations(read_json):
    data = read_json("plan_builder/actions.json")
    gripper = ActionCatalog.from_json(data).actions[0]
    written = data[ActionCatalogKey.ACTIONS][0][ActionSchemaKey.FIELDS][1]
    motion = gripper.field_named(written[ActionFieldKey.NAME])
    assert gripper.group == ActionGroup.CORE
    assert gripper.available is True and gripper.unavailable_reason is None
    assert motion.kind is ActionFieldKind.ENUM
    assert motion.members == written[ActionFieldKey.MEMBERS]
    assert motion.enum_type == written[ActionFieldKey.ENUM_TYPE]
    assert gripper.field_named("nothing") is None


def test_a_derived_grasp_names_the_fields_it_is_derived_from(read_json):
    pick_up = ActionCatalog.from_json(read_json("plan_builder/actions.json")).actions[1]
    grasp = [entry for entry in pick_up.fields if entry.kind is ActionFieldKind.GRASP]
    assert [entry.derived_from for entry in grasp] == [["arm", "object_designator"]]
    assert pick_up.field_named("tolerate_grasp_stall").default is False


def test_an_unavailable_action_says_why_and_a_hidden_field_its_type(read_json):
    data = read_json("plan_builder/actions.json")
    catalog = ActionCatalog.from_json(data)
    unavailable, swirling = catalog.actions[2], catalog.actions[3]
    assert unavailable.available is False
    assert (
        unavailable.unavailable_reason
        == data[ActionCatalogKey.ACTIONS][2][ActionSchemaKey.UNAVAILABLE_REASON]
    )
    assert [hidden.name for hidden in swirling.hidden] == ["pivot"]
    assert swirling.group == ActionGroup.COMPOSITE


def test_the_action_catalog_names_the_modules_that_failed_to_import(read_json):
    data = read_json("plan_builder/actions.json")
    catalog = ActionCatalog.from_json(data)
    assert [failed.module for failed in catalog.failed_modules] == [
        written["module"] for written in data[ActionCatalogKey.FAILED_MODULES]
    ]
    assert ActionCatalog.from_json(catalog.to_json()) == catalog


# %% runs


def test_each_mode_that_performs_executes_on_its_default_executor():
    assert RunMode.STAGE.default_executor is None
    assert RunMode.PERFORM.default_executor is ExecutorKind.KINEMATIC
    assert RunMode.SIMULATE.default_executor is ExecutorKind.PHYSICS


# %% run events


# %% browser


# %% demos


def test_a_demo_document_carries_the_plan_and_its_environment(read_json):
    plan = PlanDocument.from_json(read_json("plan_builder/plan.json"))
    demo = DemoDocument(plan=plan, environment_directory="/scenes/aicor_medical_lab")
    assert DemoDocument.from_json(demo.to_json()) == demo


def test_a_demo_on_an_empty_floor_names_no_environment_directory():
    written = DemoDocument(plan=PlanDocument(name="x")).to_json()
    assert DemoDocumentKey.ENVIRONMENT_DIRECTORY not in written


def test_a_demo_document_carries_the_profiles_perception_settings():
    demo = DemoDocument(
        plan=PlanDocument(name="x"), perception=PerceptionSettings(answer_timeout=5.0)
    )

    assert DemoDocument.from_json(demo.to_json()) == demo


def test_a_demo_document_carries_the_axis_the_profiles_hand_closes_along():
    demo = DemoDocument(
        plan=PlanDocument(name="x"), grasp_closing_axis=GraspClosingAxis.Y
    )

    assert DemoDocument.from_json(demo.to_json()) == demo
    assert (
        DemoDocument.from_json(
            DemoDocument(plan=demo.plan).to_json()
        ).grasp_closing_axis
        is GraspClosingAxis.X
    )


def test_a_demo_document_carries_how_the_profiles_camera_is_mounted():
    demo = DemoDocument(plan=PlanDocument(name="x"), camera_mount=CameraMount.FIXED)

    assert DemoDocument.from_json(demo.to_json()) == demo
    assert DemoDocument(plan=demo.plan).camera_mount is None


def test_a_demo_document_carries_how_the_profile_moves_a_walking_base_in_physics():
    demo = DemoDocument(
        plan=PlanDocument(name="x"), base_in_physics=BaseInPhysics.WALK_THEN_FIX
    )

    assert DemoDocument.from_json(demo.to_json()) == demo
    assert DemoDocument(plan=demo.plan).base_in_physics is None


def test_a_demo_document_carries_the_profiles_safety_limits():
    demo = DemoDocument(
        plan=PlanDocument(name="x"),
        safety=SafetyLimits(
            maximum_tool_velocity=0.5, maximum_real_robot_tool_velocity=0.1
        ),
    )
    assert DemoDocument.from_json(demo.to_json()) == demo
    assert DemoDocumentKey.SAFETY not in DemoDocument(plan=demo.plan).to_json()


def test_a_demo_document_carries_the_topics_its_steps_need_on_the_real_robot():
    demo = DemoDocument(
        plan=PlanDocument(name="x"),
        required_topics=[RequiredTopic(topic="arm/wrench", required_by="Insert")],
    )
    assert DemoDocument.from_json(demo.to_json()) == demo
    assert DemoDocument(plan=demo.plan).required_topics == []


# %% topics a run on the real robot needs


@pytest.fixture
def sensing_skills() -> list[Skill]:
    """
    :return: A skill watching a sensor's topics on the real robot, and one that needs
        no topic.
    """
    return [
        Skill(
            identifier="press",
            label="Press the part home",
            action="press_home",
            real_robot_topics=["left/wrench", "right/wrench"],
        ),
        Skill(identifier="park", label="Park arms", action="park_arms"),
    ]


def plan_of_steps(*steps: tuple[str | None, str]) -> PlanDocument:
    """
    :param steps: Each step's skill, or None for none, and action.
    :return: A plan whose one robot has the steps.
    """
    return PlanDocument.from_json(
        {
            PlanKey.NAME: "x",
            PlanKey.ROBOTS: [
                {
                    PlannedRobotKey.IDENTIFIER: "robot_1",
                    PlannedRobotKey.MODEL: "tracy",
                    PlannedRobotKey.LABEL: "Tracy",
                    PlannedRobotKey.POSE: [0, 0, 0, 0, 0, 0, 1],
                    PlannedRobotKey.STEPS: [
                        {
                            PlanStepKey.IDENTIFIER: f"step_{number}",
                            PlanStepKey.ACTION: action,
                            **({} if skill is None else {PlanStepKey.SKILL: skill}),
                        }
                        for number, (skill, action) in enumerate(steps, start=1)
                    ],
                }
            ],
        }
    )


def test_a_plan_with_a_step_of_a_sensing_skill_needs_its_topics(sensing_skills):
    plan = plan_of_steps(("park", "park_arms"), ("press", "press_home"))
    assert plan.topics_required_on_the_real_robot(skills=sensing_skills) == [
        RequiredTopic(topic=topic, required_by=sensing_skills[0].label)
        for topic in sensing_skills[0].real_robot_topics
    ]


def test_a_step_carrying_out_a_sensing_skills_action_needs_its_topics_too(
    sensing_skills,
):
    """
    As a step added from the full catalog does, which names no skill.
    """
    plan = plan_of_steps((None, "press_home"))
    assert [
        required.topic
        for required in plan.topics_required_on_the_real_robot(skills=sensing_skills)
    ] == sensing_skills[0].real_robot_topics


def test_a_plan_without_a_sensing_step_needs_no_topic(sensing_skills):
    plan = plan_of_steps(("park", "park_arms"))
    assert plan.topics_required_on_the_real_robot(skills=sensing_skills) == []


# %% object models


def test_an_object_model_names_its_group_description_and_thumbnail_when_known():
    described = ObjectModel(
        identifier="lab/objects/scale/model.urdf",
        name="Scale",
        description="A bench scale.",
        group="Laboratory",
        thumbnail="object-thumbnails/lab/objects/scale/model.urdf?v=3",
    )
    data = described.to_json()
    assert data[ObjectModelKey.GROUP] == described.group
    assert data[ObjectModelKey.DESCRIPTION] == described.description
    assert data[ObjectModelKey.THUMBNAIL] == described.thumbnail
    assert ObjectModel.from_json(data) == described
    bare = ObjectModel(identifier="milk.stl", name="milk")
    assert bare.to_json() == {
        ObjectModelKey.IDENTIFIER: "milk.stl",
        ObjectModelKey.NAME: "milk",
    }
