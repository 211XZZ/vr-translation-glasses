cmake_minimum_required(VERSION 3.20)
project(vtg_host_tests CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

set(CORE "${CMAKE_CURRENT_SOURCE_DIR}/../components/vtg_core")

add_executable(vtg_tests
    tests/core_tests.cpp
    ${CORE}/src/utf8.cpp
    ${CORE}/src/text_layout.cpp
    ${CORE}/src/subtitle.cpp
    ${CORE}/src/protocol.cpp
    ${CORE}/src/json.cpp
    ${CORE}/src/rle.cpp
    ${CORE}/src/framebuffer.cpp
)

target_include_directories(vtg_tests PRIVATE
    ${CORE}/include
    ${CORE}/src
)

target_compile_options(vtg_tests PRIVATE -Wall -Wextra -O1)

enable_testing()
add_test(NAME core COMMAND vtg_tests)
