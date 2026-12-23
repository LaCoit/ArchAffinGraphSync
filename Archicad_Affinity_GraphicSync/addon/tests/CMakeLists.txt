# Testes do código que não depende da API do Archicad. Correm em qualquer sistema:
#   cmake -S tests -B build-tests && cmake --build build-tests && ctest --test-dir build-tests
cmake_minimum_required (VERSION 3.19)
project (GraphicSyncCoreTests CXX)

enable_testing ()
add_executable (CoreTests
	CoreTests.cpp
	../Src/Core/JobContract.cpp
	../Src/Core/Staging.cpp
)
target_include_directories (CoreTests PRIVATE ../Src/Core)
set_target_properties (CoreTests PROPERTIES CXX_STANDARD 17 CXX_STANDARD_REQUIRED ON CXX_EXTENSIONS OFF)
if (MSVC)
	target_compile_options (CoreTests PRIVATE /W4 /WX /utf-8 /EHsc)
else ()
	target_compile_options (CoreTests PRIVATE -Wall -Wextra -Werror)
endif ()
add_test (NAME CoreTests COMMAND CoreTests)
