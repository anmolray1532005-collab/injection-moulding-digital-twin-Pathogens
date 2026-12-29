"""Gazebo Harmonic launch file for injection_moulding_description (ROS 2 Jazzy)."""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, RegisterEventHandler, SetEnvironmentVariable
from launch.event_handlers import OnProcessExit
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description() -> LaunchDescription:
    pkg_share = get_package_share_directory('injection_moulding_description')
    resource_path = os.path.dirname(pkg_share)
    existing_gz_path = os.environ.get("GZ_SIM_RESOURCE_PATH", "")
    gz_resource_path = (
        os.pathsep.join([resource_path, existing_gz_path])
        if existing_gz_path
        else resource_path
    )
    set_gz_resource_path = SetEnvironmentVariable(
        name="GZ_SIM_RESOURCE_PATH",
        value=gz_resource_path,
    )

    gz_args_arg = DeclareLaunchArgument(
        "gz_args",
        default_value="-r empty.sdf",
        description="Arguments passed to gz_sim (e.g. '-r -s --headless-rendering empty.sdf' for headless).",
    )

    xacro_file = os.path.join(pkg_share, "urdf", 'injection_moulding_description.urdf.xacro')
    robot_description = ParameterValue(
        Command(["xacro ", xacro_file, " use_gazebo:=true"]),
        value_type=str,
    )

    robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        output="screen",
        parameters=[
            {
                "robot_description": robot_description,
                "use_sim_time": True,
            }
        ],
    )

    gz_sim = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(
                get_package_share_directory("ros_gz_sim"),
                "launch",
                "gz_sim.launch.py",
            )
        ),
        launch_arguments={"gz_args": LaunchConfiguration("gz_args")}.items(),
    )

    spawn_robot = Node(
        package="ros_gz_sim",
        executable="create",
        output="screen",
        arguments=[
            "-topic", "robot_description",
            "-name", 'injection_moulding_description',
            "-z", '0.0',
        ],
    )

    gz_bridge = Node(
        package="ros_gz_bridge",
        executable="parameter_bridge",
        output="screen",
        arguments=[
            "/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock",
            "/camera/image_raw@sensor_msgs/msg/Image[gz.msgs.Image",
        ],
    )

    joint_state_broadcaster_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=["joint_state_broadcaster", "--controller-manager", "/controller_manager"],
        output="screen",
    )

    position_controller_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=['position_controller', "--controller-manager", "/controller_manager"],
        output="screen",
    )

    velocity_controller_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=['velocity_controller', "--controller-manager", "/controller_manager"],
        output="screen",
    )

    spawn_jsb_after_robot = RegisterEventHandler(
        OnProcessExit(
            target_action=spawn_robot,
            on_exit=[joint_state_broadcaster_spawner],
        )
    )

    spawn_controllers_after_jsb = RegisterEventHandler(
        OnProcessExit(
            target_action=joint_state_broadcaster_spawner,
            on_exit=[position_controller_spawner, velocity_controller_spawner],
        )
    )

    return LaunchDescription(
        [
            gz_args_arg,
            set_gz_resource_path,
            robot_state_publisher,
            gz_sim,
            gz_bridge,
            spawn_robot,
            spawn_jsb_after_robot,
            spawn_controllers_after_jsb,
        ]
    )
