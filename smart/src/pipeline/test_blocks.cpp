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
#include <vector>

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
        const auto plan = writeInitialBlocks(names, dir.string(), false, 128, rng);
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

Options optionsFor(int jobs, int seed) {
    std::vector<std::string> args = {
        "smart", "design.sv", "--no-blockified", "--jobs", std::to_string(jobs),
        "--seed", std::to_string(seed), "--block-size", "9", "--k-size", "9"
    };
    std::vector<char*> argv;
    for (auto& arg : args) argv.push_back(arg.data());
    Options options;
    options.parseCommandLine(static_cast<int>(argv.size()), argv.data());
    options.validate();
    return options;
}

std::vector<Snapshot> latencies(int cores, int jobs, int seed) {
    const auto options = optionsFor(jobs, seed);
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
                                             options.getBool("blockified"), cores, rng);
        check(plan.initBlocks == 74 && plan.threadBlocks == 0 && plan.k == 6,
              "every latency obeys the one-shot policy despite sizing overrides");
        result.push_back(snapshot(dir));
    }
    return result;
}

void testSeedIndependence() {
    const auto expected = latencies(1, 1, 42);
    for (const int cores : {0, 1, 16, 128})
        for (const int jobs : {1, 4, 16})
            check(latencies(cores, jobs, 42) == expected,
                  "same seed gives byte-identical subsets at every latency");
    check(expected[0] != expected[1] && expected[1] != expected[2],
          "latencies advance the RNG stream instead of repeating the first batch");
    check(latencies(16, 1, 7) != expected, "a different seed changes the subsets");
}

void testReusedDirectory() {
    TempDir temp;
    const auto reused = temp.path / "reused";
    const auto fresh = temp.path / "fresh";
    std::mt19937_64 previous(7), rng(42), freshRng(42);
    writeInitialBlocks(variables(100), reused.string(), true, 128, previous);
    writeBlocks(variables(100), 200, 5, reused.string(), "Init_", previous);
    const auto plan = writeInitialBlocks(variables(11), reused.string(), false, 128, rng);
    writeInitialBlocks(variables(11), fresh.string(), false, 1, freshRng);
    check(plan.initBlocks == 22 && snapshot(reused).size() == 22,
          "reusing a workdir discards old thread and excess Init files");
    check(snapshot(reused) == snapshot(fresh) && rng == freshRng,
          "a reused directory yields the same draw and RNG state as a fresh one");
    for (const int n : {0, 1}) {
        writeBlocks(variables(11), 10, 5, reused.string(), "thread_", rng);
        const auto empty = writeInitialBlocks(variables(n), reused.string(), false, 128, rng);
        check(empty.initBlocks == 0 && empty.threadBlocks == 0 &&
                  fs::is_directory(reused) && snapshot(reused).empty(),
              "a degenerate pool leaves an empty iterable directory, no stale subsets");
    }
}

void testBlockifiedUnchanged() {
    TempDir temp;
    for (const int n : {1, 11, 400}) {
        for (const int cores : {1, 16, 128}) {
            const auto names = variables(n);
            const auto suffix = std::to_string(n) + "-" + std::to_string(cores);
            const auto actual = temp.path / ("actual-" + suffix);
            const auto legacy = temp.path / ("legacy-" + suffix);
            std::mt19937_64 rng(42), legacyRng(42);
            const auto plan = writeInitialBlocks(names, actual.string(), true, cores, rng);
            // Frozen legacy initial policy: literal 1.6/0.5, hardware floor,
            // and exactly one thread_* batch with no preceding RNG draws.
            const int k = n == 1 ? 1 : n == 11 ? 4 : 7;
            const int count = std::max(cores, n == 1 ? 0 : n == 11 ? 4 : 109);
            writeBlocks(names, count, k, legacy.string(), "thread_", legacyRng);
            check(plan.initBlocks == 0 && plan.initSubsetSize == 0 &&
                      plan.threadBlocks == count && plan.k == k,
                  "blockified count and size remain unchanged");
            check(snapshot(actual) == snapshot(legacy) && rng == legacyRng,
                  "blockified subsets and subsequent RNG state remain unchanged");
        }
    }
    check(subsetCount(400, 0.5, 128) == 128 &&
              subsetCount(400, 0.5, 1) == 109 &&
              subsetCount(11, 0.25, 1) == 2,
          "later blockified rounds retain configured scaling and the core floor");
    check(subsetSize(1, 1.6) == 1 && subsetSize(2, 1.6) == 2,
          "the blockified upper clamp still allows the full pool");
}
}  // namespace

int main() {
    testCountsAndSizes();
    testSeedIndependence();
    testReusedDirectory();
    testBlockifiedUnchanged();
    if (failures) return 1;
    std::cout << "all block sampling tests passed\n";
    return 0;
}
