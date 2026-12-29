cmake_minimum_required(VERSION 3.8)
project(injection_moulding_description)

find_package(ament_cmake REQUIRED)

foreach(dir config launch meshes rviz urdf)
  if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${dir}")
    install(
      DIRECTORY ${dir}
      DESTINATION share/${PROJECT_NAME}
    )
  endif()
endforeach()

ament_package()
