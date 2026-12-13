#pragma once

#include <twtuner/dsp/estimator.hpp>

namespace twtuner::benchmark {

// Harness fixture only. This is not a pitch-detection algorithm or a baseline.
class NullEstimator final : public dsp::Estimator {
public:
    void reset(std::uint32_t /* sample_rate */) override {}

    void process(const dsp::AudioBlock& block, dsp::EstimateSink& sink) override {
        if (!block.samples.empty()) {
            sink.emit({std::nullopt, block.first_sample + block.samples.size() - 1, 0.0F});
        }
    }
};

}  // namespace twtuner::benchmark
