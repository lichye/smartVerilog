// Blocks: candidate-variable bookkeeping and block generation.
//
// A "block" is one SyGuS problem over a subset of the design's variables.
// Non-blockified sampling follows FMSD Section 5.2. Blockified counts depend
// only on the candidate pool and block-size factor, independently of scheduling.

#ifndef SMART_PIPELINE_BLOCKS_H
#define SMART_PIPELINE_BLOCKS_H

#include <cstdint>
#include <random>
#include <string>
#include <vector>

namespace smart {
namespace pipeline {

// k = round(2.7 + k_size * log10(V)), clamped to [1, V]; zero for V = 0.
// Non-blockified sampling additionally clamps the upper bound to V-1.
int subsetSize(std::size_t variableCount, double kSize);

// m = max(1, floor(block_size * V^0.9)) for a nonempty blockified pool;
// zero for an empty pool. Hardware cores and --jobs never affect this count.
int subsetCount(std::size_t variableCount, double blockSize);

// Candidate variables for `top`: every signal the VCD traces carry for that
// module's scope.
//
// preAnalyzer.py instead intersected two regex sweeps — one over the VCD text,
// one over the module text. The result is the same set for every design in the
// repo, because a signal in the top scope is by construction declared in the
// module; the regex version merely also let through stray tokens that the
// keyword blocklist then had to remove. Reading the trace loader's own view
// of the VCD is both simpler and exactly what the blocks can actually use:
// smart.cpp drops any variable that is not a signal anyway.
//
// `hierarchical` additionally takes every scope BELOW the mined one, naming
// those signals by the instance path that reaches them (`U0.count`). The count
// of those is reported separately because hierarchy is the one input that can
// multiply the candidate set, and the block-count formulas above are driven by
// the total.
struct CandidateSet {
    std::vector<std::string> names;      // sorted, unique
    std::size_t fromSubScopes = 0;       // how many of them carry an instance path
};

CandidateSet candidateVariables(const std::string& top,
                                const std::string& simResultsDir,
                                bool hierarchical = false);

// Write one file per block into `variablesDir`, named `<prefix><i>.txt`.
// Each holds `k` variables, one per line.
int writeBlocks(const std::vector<std::string>& variables, int count, int k,
                const std::string& variablesDir, const std::string& prefix,
                std::mt19937_64& rng, int startIndex = 0);

// Replaces variablesDir in either mode, so kept files cannot add subsets.
// Non-blockified: only Init_* subsets, m = 2V for V < 400, V otherwise,
// k = clamp(round(2.7 + 2*log10(V)), 1, V-1). V < 2 has no admissible subset.
// Neither cores nor configured blockified sizing factors affect this mode.
// Blockified: only thread_* subsets, using literal factors 1.6/0.5 initially.
struct InitialBlockPlan {
    int threadBlocks = 0;
    int initBlocks = 0;
    int k = 0;
    int initSubsetSize = 0;
};

InitialBlockPlan writeInitialBlocks(const std::vector<std::string>& variables,
                                    const std::string& variablesDir,
                                    bool blockified,
                                    std::mt19937_64& rng);

}  // namespace pipeline
}  // namespace smart

#endif  // SMART_PIPELINE_BLOCKS_H
