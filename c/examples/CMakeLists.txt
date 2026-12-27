# Builds the examples against an unpacked cav-runtime C/C++ archive:
#   cmake -S examples -B build -DCMAKE_PREFIX_PATH=/path/to/cav-runtime-c-<version>-<platform>
#   cmake --build build --config Release
# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.21)
project(cav_runtime_examples C CXX)

find_package(cav-runtime REQUIRED)

add_executable(chat_c chat.c)
target_link_libraries(chat_c PRIVATE cav::runtime)

add_executable(chat_cpp chat.cpp)
target_compile_features(chat_cpp PRIVATE cxx_std_17)
target_link_libraries(chat_cpp PRIVATE cav::runtime)

if(WIN32)
  # The DLL beside the programs, so they find it when run.
  foreach(example chat_c chat_cpp)
    add_custom_command(TARGET ${example} POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_if_different $<TARGET_RUNTIME_DLLS:${example}> $<TARGET_FILE_DIR:${example}>
      COMMAND_EXPAND_LISTS)
  endforeach()
endif()
