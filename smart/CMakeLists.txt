# The SMART build. The flex prefix and generated file names must match exactly
# or the VCD parser symbols will not link.

find_package(FLEX REQUIRED)
find_package(BISON REQUIRED)
find_package(Threads REQUIRED)

if(SMART_EXTERNAL_HWCBMC)
    # The pinned static package supplies matching headers, archives and CLI.
    set(CVC5_ROOT "${CMAKE_SOURCE_DIR}/.deps/cvc5-1.4.2" CACHE PATH
        "cvc5 1.4.2 static installation")
    get_filename_component(CVC5_ROOT "${CVC5_ROOT}" ABSOLUTE)
    set(CVC5_EXECUTABLE "${CVC5_ROOT}/bin/cvc5")
    execute_process(COMMAND "${CVC5_EXECUTABLE}" --version
        RESULT_VARIABLE CVC5_VERSION_RESULT OUTPUT_VARIABLE CVC5_VERSION_TEXT)
    if(NOT CVC5_VERSION_RESULT STREQUAL "0" OR
       NOT CVC5_VERSION_TEXT MATCHES "^cvc5 1[.]4[.]2( |$)")
        message(FATAL_ERROR "Expected cvc5 1.4.2 under ${CVC5_ROOT}. Run 'make deps' or set CVC5_ROOT.")
    endif()

    set(CVC5_LIB_DIR "${CVC5_ROOT}/lib")
    if(NOT EXISTS "${CVC5_LIB_DIR}/libcvc5.a")
        set(CVC5_LIB_DIR "${CVC5_ROOT}/lib64")
    endif()
    set(CVC5_STATIC_LIBS)
    foreach(dep cvc5parser cvc5 cadical picpolyxx picpoly mpfr gmpxx gmp)
        set(archive "${CVC5_LIB_DIR}/lib${dep}.a")
        if(NOT EXISTS "${archive}")
            message(FATAL_ERROR "Missing cvc5 static dependency ${archive}")
        endif()
        list(APPEND CVC5_STATIC_LIBS "${archive}")
    endforeach()
    if(NOT EXISTS "${CVC5_ROOT}/include/cvc5/cvc5_parser.h")
        message(FATAL_ERROR "Missing cvc5 headers under ${CVC5_ROOT}/include")
    endif()

    set(CVC5_INCLUDE_DIR "${CVC5_ROOT}/include")
else()
    # libcvc5: the solver behind SyGuS (WP6) and the MUS/minimiser (WP5). Point
    # CVC5_ROOT at an install prefix (otherTools/cvc5 by default, which is what
    # install.sh builds).
    set(CVC5_ROOT "${CMAKE_SOURCE_DIR}/otherTools/cvc5" CACHE PATH
        "cvc5 install prefix (headers + static libs)")
    find_path(CVC5_INCLUDE_DIR cvc5/cvc5.h HINTS ${CVC5_ROOT}/include)
    find_library(CVC5_LIBRARY cvc5 HINTS ${CVC5_ROOT}/lib64 ${CVC5_ROOT}/lib)
    find_library(CVC5_PARSER_LIBRARY cvc5parser HINTS ${CVC5_ROOT}/lib64 ${CVC5_ROOT}/lib)
    if(NOT CVC5_INCLUDE_DIR OR NOT CVC5_LIBRARY OR NOT CVC5_PARSER_LIBRARY)
        message(FATAL_ERROR
            "libcvc5 not found under ${CVC5_ROOT}. Build it once with "
            "tools/build-cvc5.sh, or pass -DCVC5_ROOT=<prefix>.")
    endif()

    # The static build pulls its own dependencies in; list them explicitly since
    # the install ships no CMake usage requirements for them.
    foreach(dep cadical picpolyxx picpoly gmpxx gmp)
        find_library(CVC5_DEP_${dep} ${dep} HINTS ${CVC5_ROOT}/lib64 ${CVC5_ROOT}/lib)
        if(CVC5_DEP_${dep})
            list(APPEND CVC5_DEPS ${CVC5_DEP_${dep}})
        endif()
    endforeach()
    set(CVC5_STATIC_LIBS
        ${CVC5_PARSER_LIBRARY} ${CVC5_LIBRARY} ${CVC5_DEPS})

    set(CVC5_EXECUTABLE "${CVC5_ROOT}/bin/cvc5")
endif()

add_library(cvc5_api INTERFACE)
target_include_directories(cvc5_api INTERFACE "${CVC5_INCLUDE_DIR}")
target_compile_definitions(cvc5_api INTERFACE SMART_CVC5_PATH="${CVC5_EXECUTABLE}")
target_link_libraries(cvc5_api INTERFACE ${CVC5_STATIC_LIBS})

set(SMART_SRC ${CMAKE_CURRENT_SOURCE_DIR}/src)
set(SMART_GENERATED ${CMAKE_CURRENT_BINARY_DIR}/generated)
file(MAKE_DIRECTORY ${SMART_GENERATED})

# --- VCD parser (flex/bison) ------------------------------------------------
# `-P VCDParser` and the .hpp names are load-bearing: VCDScanner.l includes
# "VCDParser.hpp" and the grammar declares `%define api.prefix {VCDParser}`.
bison_target(VCDParser
    ${SMART_SRC}/parser/VCDParser.ypp
    ${SMART_GENERATED}/VCDParser.cpp
    DEFINES_FILE ${SMART_GENERATED}/VCDParser.hpp
    COMPILE_FLAGS "-v")

flex_target(VCDScanner
    ${SMART_SRC}/parser/VCDScanner.l
    ${SMART_GENERATED}/VCDScanner.cpp
    DEFINES_FILE ${SMART_GENERATED}/VCDScanner.hpp
    COMPILE_FLAGS "-P VCDParser")

add_flex_bison_dependency(VCDScanner VCDParser)

# --- the reusable core ------------------------------------------------------
file(GLOB SMART_CORE_SOURCES
    ${SMART_SRC}/parser/*.cpp
    ${SMART_SRC}/tracer/*.cpp
    ${SMART_SRC}/helper/*.cpp
    ${SMART_SRC}/sygus/*.cpp)
# Tests live next to the code they test, and these four directories are picked
# up by wildcard. Without this a test_*.cpp added under one of them is linked
# into the library with its own main() and the build fails on the second one.
list(FILTER SMART_CORE_SOURCES EXCLUDE REGEX "/test_[^/]*\\.cpp$")

add_library(smart_ebmc STATIC ${SMART_SRC}/helper/Ebmc.cpp)
target_compile_definitions(smart_ebmc PRIVATE SMART_EBMC_PATH="${HWCBMC_EBMC}")
target_link_libraries(smart_ebmc PUBLIC Threads::Threads)
list(FILTER SMART_CORE_SOURCES EXCLUDE REGEX "/Ebmc\\.cpp$")

add_library(smart_core STATIC
    ${SMART_CORE_SOURCES}
    ${SMART_SRC}/smart.cpp          # runSmartBlock(): one block, one process
    ${BISON_VCDParser_OUTPUTS}
    ${FLEX_VCDScanner_OUTPUTS})

target_include_directories(smart_core PUBLIC
    ${SMART_SRC}
    ${SMART_SRC}/parser
    ${SMART_SRC}/tracer
    ${SMART_SRC}/helper
    ${SMART_SRC}/sygus
    ${SMART_GENERATED}
    ${NLOHMANN_INCLUDE_DIR})

target_link_libraries(smart_core PUBLIC Threads::Threads cvc5_api smart_ebmc)

# --- frontend ---------------------------------------------------------------
# SVModule is the frozen regex ORACLE and the ModuleInfo contract (WP2-regex);
# HwcbmcFrontend (WP2) fills the same struct from hw-cbmc.
add_library(smart_frontend STATIC ${SMART_SRC}/frontend/SVModule.cpp)
target_include_directories(smart_frontend PUBLIC ${SMART_SRC}/frontend)

# --- executables ------------------------------------------------------------
# smart.out: the single-block worker, kept as its own binary for debugging.
# The block logic itself lives in smart_core as runSmartBlock().
add_executable(smart_out ${SMART_SRC}/smart_main.cpp)
set_target_properties(smart_out PROPERTIES OUTPUT_NAME smart.out)
# smart_emit: runSmartBlock() resolves the file declaring the inject module
# through emit::fileDeclaringModule (smart.cpp:128). The `smart` binary already
# linked it; smart.out did not, so `cmake --build build` failed at link since
# e31e679 while ctest stayed green (no suite builds smart.out).
target_link_libraries(smart_out PRIVATE smart_core smart_pipeline smart_emit)

# Standalone frontend dump + spec tests (WP2-regex evidence, kept green).
add_executable(frontend_dump ${SMART_SRC}/frontend/frontend_dump.cpp)
target_link_libraries(frontend_dump PRIVATE smart_frontend)

add_executable(test_svmodule ${SMART_SRC}/frontend/test_svmodule.cpp)
target_link_libraries(test_svmodule PRIVATE smart_frontend)

# --- the hw-cbmc-backed frontend (WP2) --------------------------------------
# hw-cbmc itself is built once by install.sh / tools/build-hw-cbmc.sh;
# the custom target only re-runs if its libraries are missing, so linking
# against it costs a plain `all` build nothing.
if(SMART_EXTERNAL_HWCBMC)
    set(SMART_HWCBMC_FRONTEND HwcbmcFrontend.cpp)
else()
    set(SMART_HWCBMC_FRONTEND HwcbmcFrontendLegacy.cpp)
endif()
add_library(smart_hwcbmc_frontend STATIC
    ${SMART_SRC}/frontend/${SMART_HWCBMC_FRONTEND})
target_link_libraries(smart_hwcbmc_frontend PUBLIC smart_frontend hwcbmc_frontend PRIVATE smart_ebmc)

add_executable(hwcbmc_dump ${SMART_SRC}/frontend/hwcbmc_dump.cpp)
target_link_libraries(hwcbmc_dump PRIVATE smart_hwcbmc_frontend)

# --- simgen (WP3): Verilator by default; optional Icarus backend -------------
add_library(smart_simgen STATIC
    ${SMART_SRC}/simgen/Harness.cpp
    ${SMART_SRC}/simgen/Verilator.cpp
    ${SMART_SRC}/simgen/Fuzz.cpp)
target_include_directories(smart_simgen PUBLIC ${SMART_SRC}/simgen)
target_link_libraries(smart_simgen PUBLIC smart_frontend)

add_executable(simgen_run ${SMART_SRC}/simgen/simgen_run.cpp)
target_link_libraries(simgen_run PRIVATE smart_simgen smart_hwcbmc_frontend)

add_executable(test_verilator_state ${SMART_SRC}/simgen/test_verilator_state.cpp)
target_link_libraries(test_verilator_state PRIVATE smart_simgen)

# --- pipeline (WP4): options/config, workdir, orchestration ----------------
# Options is separate from the rest of the pipeline because smart_core needs it
# too (a block reads the same config), and smart_core must not depend on the
# orchestration it is orchestrated by.
add_library(smart_pipeline STATIC ${SMART_SRC}/pipeline/Options.cpp)
target_include_directories(smart_pipeline PUBLIC
    ${SMART_SRC}/pipeline
    ${NLOHMANN_INCLUDE_DIR})

target_link_libraries(smart_core PUBLIC smart_pipeline)

add_executable(test_options ${SMART_SRC}/pipeline/test_options.cpp)
target_link_libraries(test_options PRIVATE smart_pipeline)

# --- mus (WP5): MSA/MUS + the assertion minimiser, on libcvc5 ---------------
add_library(smart_mus STATIC ${SMART_SRC}/mus/Mus.cpp)
target_include_directories(smart_mus PUBLIC ${SMART_SRC}/mus)
target_link_libraries(smart_mus PUBLIC cvc5_api)

add_executable(test_mus ${SMART_SRC}/mus/test_mus.cpp)
target_link_libraries(test_mus PRIVATE smart_mus)

add_executable(mus_bench ${SMART_SRC}/mus/mus_bench.cpp)
target_link_libraries(mus_bench PRIVATE smart_mus)

# --- emit (WP7): final EBMC gate + the file the user gets -------------------
add_library(smart_emit STATIC ${SMART_SRC}/emit/AssertionWriter.cpp)
target_include_directories(smart_emit PUBLIC ${SMART_SRC}/emit)
target_link_libraries(smart_emit PUBLIC smart_ebmc)

add_executable(test_emit ${SMART_SRC}/emit/test_emit.cpp)
target_link_libraries(test_emit PRIVATE smart_emit)

# --- the smart binary -------------------------------------------------------
# THE product. It belongs in `all`: a plain `cmake --build build` must produce
# the tool, not everything except the tool.
add_executable(smart
    ${SMART_SRC}/main.cpp
    ${SMART_SRC}/pipeline/Pipeline.cpp
    ${SMART_SRC}/pipeline/BlockRunner.cpp
    ${SMART_SRC}/pipeline/Blocks.cpp
    ${SMART_SRC}/pipeline/WorkDir.cpp)
target_link_libraries(smart PRIVATE
    smart_core smart_pipeline smart_simgen smart_emit smart_mus
    smart_hwcbmc_frontend)
# The product sits at the top of the build tree, not among the dev tools.
set_target_properties(smart PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR})

# WP3 acceptance instrument: what the pipeline's OWN trace loader sees in a
# VCD. Builds without hw-cbmc, so it stays in `all`.
add_executable(vcd_signals ${SMART_SRC}/simgen/vcd_signals.cpp)
target_link_libraries(vcd_signals PRIVATE smart_core)

# Which VCD scopes become candidate variables, and under what name. Blocks.cpp
# is compiled in directly because it belongs to the `smart` executable rather
# than to a library, and candidateVariables() is the entry point the pipeline
# actually calls.
add_executable(test_trace
    ${SMART_SRC}/tracer/test_trace.cpp
    ${SMART_SRC}/pipeline/Blocks.cpp)
target_link_libraries(test_trace PRIVATE smart_core)

add_executable(test_blocks
    ${SMART_SRC}/pipeline/test_blocks.cpp
    ${SMART_SRC}/pipeline/Blocks.cpp)
target_link_libraries(test_blocks PRIVATE smart_core)
# GNU linker's test-only wrapper lets the suite vary the hardware query used
# by Options::defaultJobs without changing production worker scheduling.
target_link_options(test_blocks PRIVATE
    "-Wl,--wrap=_ZNSt6thread20hardware_concurrencyEv")

add_executable(test_smt_parser ${SMART_SRC}/parser/test_smt_parser.cpp)
target_link_libraries(test_smt_parser PRIVATE smart_core)

add_executable(test_bv_predicates ${SMART_SRC}/sygus/test_bv_predicates.cpp)
target_link_libraries(test_bv_predicates PRIVATE smart_core)
target_compile_definitions(test_bv_predicates PRIVATE
    SMART_TEST_SOURCE_DIR="${CMAKE_CURRENT_SOURCE_DIR}")

# WP2A link spike: proves the hw-cbmc frontend links and exposes what
# ModuleInfo needs. Kept as the minimal reproducer if linking ever breaks.
if(NOT SMART_EXTERNAL_HWCBMC)
    add_executable(hwcbmc_spike EXCLUDE_FROM_ALL ${SMART_SRC}/frontend/hwcbmc_spike.cpp)
    target_link_libraries(hwcbmc_spike PRIVATE hwcbmc_frontend)
endif()

enable_testing()
# These read benchmark sources by relative path, so they must run from the
# repository root, not from the build tree.
add_test(NAME svmodule COMMAND test_svmodule
         WORKING_DIRECTORY ${CMAKE_SOURCE_DIR})
add_test(NAME options COMMAND test_options
         WORKING_DIRECTORY ${CMAKE_SOURCE_DIR})
add_test(NAME emit COMMAND test_emit)
add_test(NAME mus COMMAND test_mus)
add_test(NAME trace COMMAND test_trace)
add_test(NAME blocks COMMAND test_blocks)
add_test(NAME smt_parser COMMAND test_smt_parser)
add_test(NAME bv_predicates COMMAND test_bv_predicates)
add_test(NAME verilator_state COMMAND test_verilator_state)

# The legacy benchmark generator is not in the product pipeline, but it is
# still shipped and has self-contained regression tests.
find_package(Python3 COMPONENTS Interpreter)
if(Python3_Interpreter_FOUND)
    add_test(NAME gen_bench
             COMMAND ${Python3_EXECUTABLE} -B
                     ${SMART_SRC}/python/test_gen_bench.py
             WORKING_DIRECTORY ${CMAKE_SOURCE_DIR})
    add_test(NAME bv_ab_plumbing
             COMMAND ${Python3_EXECUTABLE} -B
                     ${CMAKE_SOURCE_DIR}/tools/experiments/test_bv_ab.py)
endif()

# Also called by Crisp's test-smart integration suite.
add_executable(test_smart_ebmc ${SMART_SRC}/helper/test_smart_ebmc.cpp)
target_link_libraries(test_smart_ebmc PRIVATE smart_core smart_emit)
set_target_properties(test_smart_ebmc PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR})

file(MAKE_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/ebmc-tests")
foreach(checker IN ITEMS named legacy)
    set(checker_arg)
    if(checker STREQUAL "legacy")
        set(checker_arg legacy)
    endif()
    set(scope_fixture "${CMAKE_CURRENT_BINARY_DIR}/ebmc-tests/${checker}.sv")
    configure_file("${SMART_SRC}/helper/testdata/ebmc-scopes.sv" "${scope_fixture}" COPYONLY)
    add_test(NAME ebmc_${checker} COMMAND test_smart_ebmc "${scope_fixture}"
        "${CMAKE_CURRENT_BINARY_DIR}/ebmc-tests/${checker}.vcd" ${checker_arg})
    set_tests_properties(ebmc_${checker} PROPERTIES TIMEOUT 30)
endforeach()
