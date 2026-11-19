cmake_minimum_required(VERSION 3.8)
project(go1_navigation_bringup NONE)

find_package(ament_cmake REQUIRED)

install(DIRECTORY launch DESTINATION share/${PROJECT_NAME})

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  # Python launch files and package.xml; there is no C++ code.
  set(ament_cmake_copyright_FOUND TRUE)
  ament_lint_auto_find_test_dependencies()

  find_package(ament_cmake_pytest REQUIRED)
  ament_add_pytest_test(test_launch_descriptions test/test_launch_descriptions.py
    ENV LAUNCH_DIR=${CMAKE_CURRENT_SOURCE_DIR}/launch)
endif()

ament_package()
