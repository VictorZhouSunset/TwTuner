add_library(twtuner_dsp INTERFACE)
add_library(TwTuner::dsp ALIAS twtuner_dsp)
target_include_directories(twtuner_dsp INTERFACE "${CMAKE_CURRENT_SOURCE_DIR}/include")
target_compile_features(twtuner_dsp INTERFACE cxx_std_20)
