#include "null_estimator.hpp"

#include <algorithm>
#include <charconv>
#include <chrono>
#include <cstdio>
#include <iostream>
#include <stdexcept>
#include <string_view>
#include <vector>

namespace {
int finish_output() {
    if (!std::cout.flush() || std::ferror(stdout)) {
        std::cerr << "twtuner_runner: failed to write stdout\n";
        return 1;
    }
    return 0;
}

std::uint32_t positive_integer(std::string_view text) {
    std::uint32_t value{};
    const auto [end, error] = std::from_chars(text.data(), text.data() + text.size(), value);
    if (error != std::errc{} || end != text.data() + text.size() || value == 0 || value > 1000000) {
        throw std::invalid_argument("expected an integer in [1, 1000000]");
    }
    return value;
}

class ObservationSink final : public twtuner::dsp::EstimateSink {
public:
    std::vector<twtuner::dsp::PitchEstimate> estimates;
    void emit(const twtuner::dsp::PitchEstimate& estimate) override { estimates.push_back(estimate); }
};
}  // namespace

int main(int argc, char** argv) {
    try {
        if (argc == 2 && std::string_view(argv[1]) == "--version") {
            std::cout << "twtuner_runner 0.1.0 (scaffold-v1)\n";
            return finish_output();
        }
        if (argc == 2 && std::string_view(argv[1]) == "--list-algorithms") {
            std::cout << "[{\"id\":\"null-fixture\",\"kind\":\"harness-fixture\"}]\n";
            return finish_output();
        }
        if (argc < 2 || std::string_view(argv[1]) != "--smoke") {
            throw std::invalid_argument("use --version, --list-algorithms, or --smoke [--sample-count N] [--block-size N] [--sample-rate N]");
        }
        std::uint32_t sample_count = 1000;
        std::uint32_t block_size = 128;
        std::uint32_t sample_rate = 48000;
        for (int index = 2; index < argc; index += 2) {
            if (index + 1 >= argc) { throw std::invalid_argument("missing option value"); }
            const std::string_view option(argv[index]);
            const auto value = positive_integer(argv[index + 1]);
            if (option == "--sample-count") { sample_count = value; }
            else if (option == "--block-size") { block_size = value; }
            else if (option == "--sample-rate") { sample_rate = value; }
            else { throw std::invalid_argument("unknown option"); }
        }

        // Release one block at a time. The fixture sees only the released block.
        std::vector<float> silence(block_size, 0.0F);
        twtuner::benchmark::NullEstimator estimator;
        estimator.reset(sample_rate);
        ObservationSink sink;
        sink.estimates.reserve(1);
        std::cout << "{\"type\":\"run\",\"schema_version\":\"scaffold-v1\","
                     "\"algorithm_id\":\"null-fixture\",\"dataset_id\":\"scaffold-silence-v1\","
                     "\"sample_rate\":" << sample_rate << ",\"sample_count\":" << sample_count
                  << ",\"block_size\":" << block_size << "}\n";
        for (std::uint64_t first = 0; first < sample_count; first += block_size) {
            const auto count = std::min<std::uint64_t>(block_size, sample_count - first);
            const auto released_end = first + count;  // Exclusive; owned by the runner.
            sink.estimates.clear();
            const auto started = std::chrono::steady_clock::now();
            estimator.process({first, std::span<const float>(silence.data(), count)}, sink);
            const auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(
                std::chrono::steady_clock::now() - started).count();
            for (const auto& estimate : sink.estimates) {
                std::cout << "{\"type\":\"estimate\",\"available_sample\":" << released_end
                          << ",\"audio_sample\":" << estimate.audio_sample
                          << ",\"frequency_hz\":null,\"confidence\":" << estimate.confidence
                          << ",\"processing_ns\":" << elapsed << "}\n";
            }
        }
        return finish_output();
    } catch (const std::exception& error) {
        std::cerr << "twtuner_runner: " << error.what() << '\n';
        return 2;
    }
}
