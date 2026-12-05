from glob import glob

from setuptools import setup

package_name = 'go1_route_navigation'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', glob('launch/*.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='go1_navigation maintainers',
    maintainer_email='admin@go1-navigation.invalid',
    description='Route navigation for the Go1: Nav2 route server + waypoint follower.',
    license='Apache-2.0',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'route_goal = go1_route_navigation.route_goal:main',
        ],
    },
)
