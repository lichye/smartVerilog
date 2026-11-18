#include "Blocks.h"
#include "Options.h"

#include <algorithm>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

// The linker wraps hardware_concurrency only in this test executable. This
// varies the actual query used by defaultJobs, without running extra workers.
namespace { unsigned testHardwareCores = 1; }
extern "C" unsigned __wrap__ZNSt6thread20hardware_concurrencyEv() noexcept {
    return testHardwareCores;
}

namespace {
namespace fs = std::filesystem;
using namespace smart::pipeline;

int failures = 0;

void check(bool ok, const std::string& message) {
    if (!ok) {
        std::cerr << "FAIL " << message << '\n';
        ++failures;
    }
}

struct TempDir {
    fs::path path;
    TempDir() {
        auto pattern = (fs::temp_directory_path() / "smart-blocks-XXXXXX").string();
        const auto created = mkdtemp(pattern.data());
        if (!created) throw std::runtime_error("cannot create block test directory");
        path = created;
    }
    ~TempDir() { fs::remove_all(path); }
};

std::vector<std::string> variables(int n) {
    std::vector<std::string> result;
    for (int i = 0; i < n; ++i) result.push_back("v" + std::to_string(i));
    return result;
}

using Snapshot = std::map<std::string, std::string>;

Snapshot snapshot(const fs::path& directory) {
    Snapshot result;
    if (!fs::exists(directory)) return result;
    for (const auto& entry : fs::directory_iterator(directory)) {
        std::ifstream input(entry.path());
        std::ostringstream content;
        content << input.rdbuf();
        result.emplace(entry.path().filename().string(), content.str());
    }
    return result;
}

void testCountsAndSizes() {
    struct Case { int n, m, k; };
    // Hand-calculated log-fit results, including both sides of the count
    // discontinuity and the upper clamp. V < 2 has no nonempty proper subset.
    const std::vector<Case> cases = {
        {0, 0, 0}, {1, 0, 0}, {2, 4, 1}, {3, 6, 2}, {4, 8, 3},
        {5, 10, 4}, {8, 16, 5}, {10, 20, 5}, {11, 22, 5},
        {100, 200, 7}, {399, 798, 8}, {400, 400, 8}, {1000, 1000, 9},
    };
    TempDir temp;
    for (const auto& c : cases) {
        const auto names = variables(c.n);
        const std::set<std::string> candidates(names.begin(), names.end());
        const auto dir = temp.path / std::to_string(c.n);
        std::mt19937_64 rng(42);
        const auto plan = writeInitialBlocks(names, dir.string(), false, rng);
        const auto files = snapshot(dir);
        const auto label = "V=" + std::to_string(c.n);
        check(plan.initBlocks == c.m && plan.threadBlocks == 0,
              label + " has exactly m Init blocks, no thread batch");
        check(plan.k == c.k && plan.initSubsetSize == c.k,
              label + " reports the clamped log-fit size");
        check(files.size() == static_cast<std::size_t>(c.m),
              label + " writes exactly m files");
        for (int i = 0; i < c.m; ++i)
            check(files.count("Init_" + std::to_string(i) + ".txt") == 1,
                  label + " uses only Init filenames");
        for (const auto& file : files) {
            std::istringstream lines(file.second);
            std::set<std::string> seen;
            std::string name;
            int count = 0;
            while (std::getline(lines, name)) {
                check(candidates.count(name) == 1, label + " samples a candidate");
                check(seen.insert(name).second, label + " samples without replacement");
                ++count;
            }
            check(count == c.k, label + " writes k variables per subset");
        }
        if (c.n == 2) {
            std::set<std::string> distinct;
            for (const auto& file : files) distinct.insert(file.second);
            check(distinct.size() < files.size(),
                  "different subsets may overlap or repeat; no global deduplication");
        }
    }
}

Options optionsFor(int jobs, int seed, bool blockified) {
    std::vector<std::string> args = {
        "smart", "design.sv", blockified ? "--blockified" : "--no-blockified",
        "--jobs", std::to_string(jobs), "--seed", std::to_string(seed),
        "--block-size", blockified ? "0.25" : "9",
        "--k-size", blockified ? "2.0" : "9"
    };
    std::vector<char*> argv;
    for (auto& arg : args) argv.push_back(arg.data());
    Options options;
    check(std::thread::hardware_concurrency() == testHardwareCores,
          "the test controls the actual hardware-concurrency query");
    // Options caches its default table on first use. Vary the query itself
    // here, then select the explicit worker count independently of that cache.
    options.parseCommandLine(static_cast<int>(argv.size()), argv.data());
    options.validate();
    return options;
}

std::vector<Snapshot> latencies(unsigned cores, int jobs, int seed, bool blockified) {
    testHardwareCores = cores;
    const auto options = optionsFor(jobs, seed, blockified);
    check(options.getInt("jobs") == jobs, "test uses the requested worker count");
    TempDir temp;
    std::mt19937_64 rng(options.getInt("seed"));
    std::vector<Snapshot> result;
    // Match Pipeline's latency loop: recreate the directory and continue the
    // same seeded stream. No worker or sizing factor enters this call.
    for (int latency = 0; latency < 3; ++latency) {
        const auto dir = temp.path / "variables";
        fs::remove_all(dir);
        const auto plan = writeInitialBlocks(variables(37), dir.string(),
                                             options.getBool("blockified"), rng);
        if (blockified)
            check(plan.initBlocks == 0 && plan.threadBlocks == 12 && plan.k == 5,
                  "every latency keeps initial literal factors 1.6/0.5, without a core floor");
        else
            check(plan.initBlocks == 74 && plan.threadBlocks == 0 && plan.k == 6,
                  "every latency obeys the one-shot policy despite sizing overrides");
        result.push_back(snapshot(dir));
    }
    return result;
}

void testSeedIndependence() {
    for (const bool blockified : {false, true}) {
        const auto expected = latencies(1, 1, 42, blockified);
        for (const unsigned cores : {0u, 1u, 16u, 64u, 128u})
            for (const int jobs : {1, 4, 16})
                check(latencies(cores, jobs, 42, blockified) == expected,
                      "same seed gives identical subsets across cores/jobs at every latency");
        check(expected[0] != expected[1] && expected[1] != expected[2],
              "latencies advance the RNG stream instead of repeating the first batch");
        check(latencies(16, 1, 7, blockified) != expected,
              "a different seed changes the subsets");
    }
}

void testReusedDirectory() {
    TempDir temp;
    const auto reused = temp.path / "reused";
    const auto fresh = temp.path / "fresh";
    std::mt19937_64 previous(7), rng(42), freshRng(42);
    writeInitialBlocks(variables(100), reused.string(), true, previous);
    writeBlocks(variables(100), 200, 5, reused.string(), "Init_", previous);
    const auto plan = writeInitialBlocks(variables(11), reused.string(), false, rng);
    writeInitialBlocks(variables(11), fresh.string(), false, freshRng);
    check(plan.initBlocks == 22 && snapshot(reused).size() == 22,
          "reusing a workdir discards old thread and excess Init files");
    check(snapshot(reused) == snapshot(fresh) && rng == freshRng,
          "a reused directory yields the same draw and RNG state as a fresh one");
    for (const int n : {0, 1}) {
        writeBlocks(variables(11), 10, 5, reused.string(), "thread_", rng);
        const auto empty = writeInitialBlocks(variables(n), reused.string(), false, rng);
        check(empty.initBlocks == 0 && empty.threadBlocks == 0 &&
                  fs::is_directory(reused) && snapshot(reused).empty(),
              "a degenerate pool leaves an empty iterable directory, no stale subsets");
    }
}

void testBlockifiedCountsAndSizes() {
    struct Case { int n, m, k; };
    const std::vector<Case> cases = {
        {0, 0, 0}, {1, 1, 1}, {2, 1, 2}, {10, 3, 4}, {11, 4, 4},
        {37, 12, 5}, {100, 31, 6}, {400, 109, 7}, {1000, 250, 8}
    };
    TempDir temp;
    for (const auto& c : cases) {
        const auto names = variables(c.n);
        const auto actual = temp.path / ("actual-" + std::to_string(c.n));
        const auto expected = temp.path / ("expected-" + std::to_string(c.n));
        std::mt19937_64 rng(42), expectedRng(42);
        // Deliberately leave more files than this pool should receive.
        writeBlocks(variables(11), 128, 4, actual.string(), "thread_", rng);
        rng.seed(42);
        const auto plan = writeInitialBlocks(names, actual.string(), true, rng);
        writeBlocks(names, c.m, c.k, expected.string(), "thread_", expectedRng);
        check(subsetCount(c.n, 0.5) == c.m && plan.initBlocks == 0 &&
                  plan.threadBlocks == c.m && plan.k == c.k,
              "blockified count follows the pool; subset size is unchanged");
        check(snapshot(actual) == snapshot(expected) && rng == expectedRng,
              "initial sampling has exactly the requested draws and no stale files");
    }
    check(subsetCount(0, 9.0) == 0 && subsetCount(1, 0.5) == 1 &&
              subsetCount(100, 0.0) == 1 && subsetCount(11, 0.25) == 2,
          "empty pools yield zero; nonempty pools retain a minimum of one and configured scaling");
    check(subsetSize(1, 1.6) == 1 && subsetSize(2, 1.6) == 2,
          "the blockified upper clamp still allows the full pool");
}

std::vector<Snapshot> laterRounds(unsigned cores, int jobs, int seed, bool mixed) {
    testHardwareCores = cores;
    const auto options = optionsFor(jobs, seed, true);
    std::mt19937_64 rng(options.getInt("seed"));
    TempDir temp;
    std::vector<Snapshot> result;
    const auto full = variables(400);
    // Controlled shrinking pools isolate sampling from greedy MSA's separate
    // scheduling sensitivity. An empty MSA explicitly falls back to full.
    for (const int size : {300, 37, 2, 1, 0}) {
        const auto msa = variables(size);
        const auto& pool = msa.empty() ? full : msa;
        const int count = subsetCount(pool.size(), options.getDouble("block_size"));
        const int k = subsetSize(pool.size(), options.getDouble("k_size"));
        const auto dir = temp.path / std::to_string(size);
        if (mixed && !msa.empty()) {
            const int msaCount = count / 2;
            writeBlocks(msa, msaCount, k, dir.string(), "thread_", rng);
            writeBlocks(full, count - msaCount,
                        subsetSize(full.size(), options.getDouble("k_size")),
                        dir.string(), "thread_", rng, msaCount);
        } else {
            writeBlocks(pool, count, k, dir.string(), "thread_", rng);
        }
        check(snapshot(dir).size() == static_cast<std::size_t>(count),
              "later rounds and mixed splits write the complete requested count");
        if (size == 0) check(count == 54, "empty MSA falls back to the full candidate pool");
        result.push_back(snapshot(dir));
    }
    return result;
}

void testLaterRoundIndependence() {
    for (const bool mixed : {false, true}) {
        const auto expected = laterRounds(1, 1, 42, mixed);
        for (const unsigned cores : {0u, 1u, 16u, 64u, 128u})
            for (const int jobs : {1, 4, 16})
                check(laterRounds(cores, jobs, 42, mixed) == expected,
                      "later MSA/random collections do not depend on cores or workers");
        check(laterRounds(128, 16, 7, mixed) != expected,
              "later rounds still use the seeded RNG stream");
    }
}

}  // namespace

int main() {
    testCountsAndSizes();
    testSeedIndependence();
    testReusedDirectory();
    testBlockifiedCountsAndSizes();
    testLaterRoundIndependence();
    if (failures) return 1;
    std::cout << "all block sampling tests passed\n";
    return 0;
}
