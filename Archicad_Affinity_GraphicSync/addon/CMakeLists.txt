cmake_minimum_required (VERSION 3.19)

# As ferramentas CMake e o DevKit são da Graphisoft e não estão neste repositório:
#   https://github.com/GRAPHISOFT/archicad-addon-cmake-tools
#   https://github.com/GRAPHISOFT/archicad-api-devkit/releases
set (GS_ADDON_TOOLS_DIR "$ENV{GS_ADDON_TOOLS_DIR}" CACHE PATH "Pasta de archicad-addon-cmake-tools.")
set (AC_API_DEVKIT_DIR "$ENV{AC_API_DEVKIT_DIR}" CACHE PATH "Pasta Support do API DevKit.")
# Só serve para compilar objetos GDL, que este Add-On não tem; vazio faria falhar o CompileResources.py.
set (LP_XML_CONVERTER_FOLDER "nao-usado" CACHE STRING "Pasta do LP_XMLConverter.")
set (AC_VERSION 30)
set (AC_ADDON_FOR_DISTRIBUTION OFF CACHE BOOL "")

if (NOT EXISTS "${GS_ADDON_TOOLS_DIR}/CMakeCommon.cmake")
	message (FATAL_ERROR "Defina GS_ADDON_TOOLS_DIR com a pasta de archicad-addon-cmake-tools.")
endif ()
include ("${GS_ADDON_TOOLS_DIR}/CMakeCommon.cmake")

SetGlobalCompilerDefinitions (${AC_VERSION})
ReadConfigJson ()
set (AC_ADDON_LANGUAGE "${addOnDefaultLanguage}" CACHE STRING "Add-On language code.")

project (${addOnName}-${AC_VERSION})

GenerateAddOnProject (CMakeTarget ${AC_VERSION} "${AC_API_DEVKIT_DIR}" Src . ${AC_ADDON_LANGUAGE} ${addOnDefaultLanguage} "")

# Identifica o código compilado (hash do git); sem ele, o programa compara o ficheiro inteiro.
if (GS_ADDON_STAMP MATCHES "^[0-9a-f]+$")
	target_compile_definitions (CMakeTarget PRIVATE "GS_ADDON_STAMP=\"${GS_ADDON_STAMP}\"")
endif ()

# Os textos em português estão em UTF-8 no código.
if (MSVC)
	target_compile_options (CMakeTarget PRIVATE /utf-8)
endif ()
