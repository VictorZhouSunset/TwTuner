#include <twtuner/dsp/estimator.hpp>

#include <array>
#include <iostream>
#include <type_traits>

class RecordingSink final : public twtuner::dsp::EstimateSink {
public:
    twtuner::dsp::PitchEstimate last{};
    unsigned count{};
    void emit(const twtuner::dsp::PitchEstimate& estimate) override { last = estimate; ++count; }
};

// A consumer of the public interface, independent of benchmark implementation.
class TestEstimator final : public twtuner::dsp::Estimator {
public:
    void reset(std::uint32_t rate) override { sample_rate = rate; }
    void process(const twtuner::dsp::AudioBlock& block, twtuner::dsp::EstimateSink& sink) override {
        if (!block.samples.empty()) { sink.emit({std::nullopt, block.first_sample, 0.0F}); }
    }
    std::uint32_t sample_rate{};
};

int main() {
    static_assert(std::has_virtual_destructor_v<twtuner::dsp::Estimator>);
    static_assert(std::has_virtual_destructor_v<twtuner::dsp::EstimateSink>);
    TestEstimator estimator;
    RecordingSink sink;
    estimator.reset(48000);
    estimator.process({0, {}}, sink);
    if (sink.count != 0) { return 1; }
    const std::array<float, 4> samples{};
    estimator.process({100, samples}, sink);
    if (estimator.sample_rate != 48000 || sink.count != 1 || sink.last.frequency_hz.has_value() ||
        sink.last.audio_sample != 100 || sink.last.confidence != 0.0F) {
        std::cerr << "public estimator interface contract failed\n";
        return 1;
    }
    return 0;
}
