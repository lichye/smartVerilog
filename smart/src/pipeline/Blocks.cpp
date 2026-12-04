#include "Blocks.h"

#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <set>
#include <stdexcept>

#include "Module.h"

namespace smart {
namespace pipeline {
namespace {
namespace fs = std::filesystem;
}

int subsetSize(std::size_t variableCount, double kSize) {
    if (variableCount == 0) return 0;
    const double k = 2.7 + kSize * std::log10(static_cast<double>(variableCount));
    int rounded = static_cast<int>(std::lround(k));
    if (rounded < 1) rounded = 1;
    return std::min<int>(rounded, static_cast<int>(variableCount));
}

int subsetCount(std::size_t variableCount, double blockSize) {
    // Coverage is an explicit sampling budget, separate from worker count.
    // CLI checks on c17 (11 candidates, initial factor 0.5): hardware queries
    // of 1/128 used to yield 4/128 subsets; now both yield 4, at jobs 1 or 16
    // and LTL latencies 0..2. This checks independence, not MD effectiveness.
    if (variableCount == 0) return 0;
    const double n =
        blockSize * std::pow(static_cast<double>(variableCount), 0.9);
    return std::max(1, static_cast<int>(std::floor(n)));
}

CandidateSet candidateVariables(const std::string& top,
                                const std::string& simResultsDir,
                                bool hierarchical) {
    Module module(top, hierarchical);
    module.addTracesfromDir(SIM, simResultsDir);

    std::vector<Signal>* signals = module.getAllSignals();
    std::set<std::string> unique;
    for (const auto& signal : *signals) unique.insert(signal.name);

    CandidateSet found;
    found.names.assign(unique.begin(), unique.end());
    // A dot can only have come from an instance path: a Verilog identifier
    // cannot contain one.
    for (const auto& name : found.names)
        if (name.find('.') != std::string::npos) ++found.fromSubScopes;
    delete signals;
    return found;
}

int writeBlocks(const std::vector<std::string>& variables, int count, int k,
                const std::string& variablesDir, const std::string& prefix,
                std::mt19937_64& rng, int startIndex) {
    if (variables.empty() || count <= 0 || k <= 0) return 0;

    fs::create_directories(variablesDir);
    const int subset = std::min<int>(k, static_cast<int>(variables.size()));

    std::vector<std::string> pool(variables);
    for (int i = 0; i < count; ++i) {
        // Sample without replacement, like random.sample.
        std::shuffle(pool.begin(), pool.end(), rng);

        const auto path =
            variablesDir + "/" + prefix + std::to_string(startIndex + i) + ".txt";
        std::ofstream out(path);
        if (!out) throw std::runtime_error("cannot write " + path);
        for (int j = 0; j < subset; ++j) out << pool[j] << "\n";
    }
    return count;
}

InitialBlockPlan writeInitialBlocks(const std::vector<std::string>& variables,
                                    const std::string& variablesDir,
                                    bool blockified,
                                    std::mt19937_64& rng) {
    InitialBlockPlan plan;
    const std::size_t V = variables.size();

    // A kept workdir may hold more subsets from a previous run, including
    // the old hardware-sized batch. Each mode starts with only this draw.
    fs::remove_all(variablesDir);
    fs::create_directories(variablesDir);

    if (!blockified) {
        // FMSD Section 5.2: m = 2V below 400 variables, V otherwise;
        // k = round(2.7 + 2*log10(V)), clamped to [1, V-1]. Each shuffle
        // independently samples a subset without replacement. Overlap
        // between subsets is allowed; there is no extra thread_* batch.
        // 22-design A/B (2026-11-17, fixed MutationBenchmark 482b97d,
        // seed 42, --jobs 16 --core-timeout 60; old host floor 64):
        // old -> new means: MD 66.71% -> 65.89% (-0.83pp), complete-run
        // time 15.25s -> 20.00s, assertions 191.50 -> 188.82, subsets
        // 511.27 -> 421.55. MD improved/worsened/tied on 8/10/4 designs.
        // This implements the paper's core-independent policy, not a
        // measured quality/speed improvement. Fixed-denominator MD counts
        // the same 17 malformed mutants as zero detections in both arms.
        // A set with fewer than two variables has no nonempty proper subset.
        if (V < 2) return plan;
        plan.k = plan.initSubsetSize =
            std::min(subsetSize(V, 2.0), static_cast<int>(V) - 1);
        const int count = static_cast<int>(V) * (V < 400 ? 2 : 1);
        plan.initBlocks = writeBlocks(variables, count, plan.k,
                                      variablesDir, "Init_", rng);
        return plan;
    }

    if (V == 0) return plan;
    // Keep the initial literal 1.6/0.5 rather than configured k_size/Block_size;
    // those only take effect from the second round on (GenerateNewBlocks).
    plan.k = subsetSize(V, 1.6);
    plan.threadBlocks =
        writeBlocks(variables, subsetCount(V, 0.5), plan.k, variablesDir,
                    "thread_", rng);
    return plan;
}

}  // namespace pipeline
}  // namespace smart
