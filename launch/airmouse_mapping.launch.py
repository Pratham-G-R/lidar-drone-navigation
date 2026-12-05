"""Replay or bench mapping with a GPS-independent odometry producer."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    use_sim_time = LaunchConfiguration('use_sim_time')
    slam_params = LaunchConfiguration('slam_params_file')
    odom_topic = LaunchConfiguration('odom_topic')
    slam_launch = PathJoinSubstitution([
        FindPackageShare('slam_toolbox'), 'launch', 'online_async_launch.py',
    ])
    mapper_config = PathJoinSubstitution([
        FindPackageShare('lidar_drone'), 'config', 'airmouse_slam.yaml',
    ])
    return LaunchDescription([
        DeclareLaunchArgument('use_sim_time', default_value='false'),
        DeclareLaunchArgument('slam_params_file', default_value=mapper_config),
        DeclareLaunchArgument('odom_topic', default_value='/airmouse/odom'),
        DeclareLaunchArgument('preview_mission', default_value='false'),
        Node(
            package='lidar_drone', executable='odom_to_tf', name='airmouse_odom_to_tf',
            output='screen',
            parameters=[{'use_sim_time': ParameterValue(use_sim_time, value_type=bool)}],
            remappings=[('/mavros/local_position/odom', odom_topic)],
        ),
        Node(
            package='lidar_drone', executable='airmouse_preview', output='screen',
            condition=IfCondition(LaunchConfiguration('preview_mission')),
            parameters=[{'use_sim_time': ParameterValue(use_sim_time, value_type=bool)}],
        ),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(slam_launch),
            launch_arguments={
                'use_sim_time': use_sim_time, 'slam_params_file': slam_params,
            }.items(),
        ),
    ])
