add_executable(twtuner_runner main.cpp)
target_link_libraries(twtuner_runner PRIVATE TwTuner::dsp)
target_include_directories(twtuner_runner PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}")
add_custom_command(TARGET twtuner_runner POST_BUILD
    COMMAND "${CMAKE_COMMAND}" "-DRUNNER=$<TARGET_FILE:twtuner_runner>"
            "-DBUILD_INFO=${PROJECT_BINARY_DIR}/build-info.json" "-DCONFIG=$<CONFIG>"
            -P "${PROJECT_SOURCE_DIR}/cmake/runner-info.cmake"
    VERBATIM)
if(MSVC)
    target_compile_options(twtuner_runner PRIVATE /W4)
else()
    target_compile_options(twtuner_runner PRIVATE -Wall -Wextra -Wpedantic)
endif()
