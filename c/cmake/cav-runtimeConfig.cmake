# CMake package for the CAV Runtime: find_package(cav-runtime) gives the imported target
# cav::runtime (the runtime library, cavs_mesh.h and cav_runtime.hpp).
# SPDX-License-Identifier: Apache-2.0
if(TARGET cav::runtime)
  return()
endif()

get_filename_component(_cav_prefix "${CMAKE_CURRENT_LIST_DIR}/../../.." ABSOLUTE)

add_library(cav::runtime SHARED IMPORTED)
set_target_properties(cav::runtime PROPERTIES
  INTERFACE_INCLUDE_DIRECTORIES "${_cav_prefix}/include")

if(WIN32)
  set_target_properties(cav::runtime PROPERTIES
    IMPORTED_LOCATION "${_cav_prefix}/bin/mesh_ffi.dll"
    IMPORTED_IMPLIB "${_cav_prefix}/lib/mesh_ffi.lib")
elseif(APPLE)
  set_target_properties(cav::runtime PROPERTIES
    IMPORTED_LOCATION "${_cav_prefix}/lib/libmesh_ffi.dylib"
    IMPORTED_SONAME "@rpath/libmesh_ffi.dylib")
else()
  set_target_properties(cav::runtime PROPERTIES
    IMPORTED_LOCATION "${_cav_prefix}/lib/libmesh_ffi.so"
    IMPORTED_SONAME "libmesh_ffi.so")
endif()

set(cav-runtime_FOUND TRUE)
unset(_cav_prefix)
