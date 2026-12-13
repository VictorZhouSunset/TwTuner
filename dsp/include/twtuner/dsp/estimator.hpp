#pragma once

#include <cstdint>
#include <optional>
#include <span>

namespace twtuner::dsp {

// Provisional scaffold interface. No scoring rules or wall clocks belong here.
struct AudioBlock {
    std::uint64_t first_sample;
    std::span<const float> samples;
};

struct PitchEstimate {
    std::optional<double> frequency_hz;
    std::uint64_t audio_sample;
    float confidence;
};

class EstimateSink {
public:
    virtual ~EstimateSink() = default;
    virtual void emit(const PitchEstimate& estimate) = 0;
};

class Estimator {
public:
    virtual ~Estimator() = default;
    virtual void reset(std::uint32_t sample_rate) = 0;
    virtual void process(const AudioBlock& block, EstimateSink& sink) = 0;
};

}  // namespace twtuner::dsp
