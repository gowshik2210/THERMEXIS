

cmake_minimum_required(VERSION 3.20)

project(THERMEXIS
    VERSION 1.0.0
    LANGUAGES CXX
)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

find_package(Eigen3 REQUIRED NO_MODULE)

# --------------------------------------------------
# CORE SOLVER LIBRARY
# --------------------------------------------------

add_library(thermexis_core
    src/mesh.cpp
    src/fem_solver.cpp
    src/fvm_solver.cpp
    src/fdm_solver.cpp
)

target_include_directories(thermexis_core
    PUBLIC
        ${CMAKE_CURRENT_SOURCE_DIR}/include
)

target_link_libraries(thermexis_core
    PUBLIC
        Eigen3::Eigen
)

# --------------------------------------------------
# TEST EXECUTABLES (PRESERVED)
# --------------------------------------------------

add_executable(MeshTest tests/mesh_test.cpp)
add_executable(FEMTest tests/fem_test.cpp)
add_executable(FVMTest tests/fvm_test.cpp)
add_executable(FVMMeshQualityTest tests/fvm_mesh_quality_test.cpp)
add_executable(FDMTest tests/fdm_test.cpp)

# --------------------------------------------------
# PRODUCTION SOLVER EXECUTABLES
# --------------------------------------------------

add_executable(THERMEXIS_FEM src/fem_main.cpp)
add_executable(THERMEXIS_FVM src/fvm_main.cpp)
add_executable(THERMEXIS_FDM src/fdm_main.cpp)

# --------------------------------------------------
# LINKING
# --------------------------------------------------

set(THERMEXIS_TARGETS
    MeshTest
    FEMTest
    FVMTest
    FVMMeshQualityTest
    FDMTest
    THERMEXIS_FEM
    THERMEXIS_FVM
    THERMEXIS_FDM
)

foreach(target IN LISTS THERMEXIS_TARGETS)
    target_link_libraries(${target} PRIVATE thermexis_core)
endforeach()

# --------------------------------------------------
# COMPILER WARNINGS
# --------------------------------------------------

if(MSVC)
    target_compile_options(thermexis_core PRIVATE /W4)

    foreach(target IN LISTS THERMEXIS_TARGETS)
        target_compile_options(${target} PRIVATE /W4)
    endforeach()
else()
    target_compile_options(thermexis_core PRIVATE
        -Wall -Wextra -Wpedantic
    )

    foreach(target IN LISTS THERMEXIS_TARGETS)
        target_compile_options(${target} PRIVATE
            -Wall -Wextra -Wpedantic
        )
    endforeach()
endif()
