cmake_minimum_required(VERSION 3.21)
project(opinionated LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)
set(CMAKE_AUTORCC ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

find_package(Qt6 REQUIRED COMPONENTS Core Gui Network Qml Quick QuickControls2 DBus Sql Test)

# Everything but main.cpp, shared by the app and the tests, so each source
# compiles once and a new file in src/ needs no line here.
file(GLOB opinionated_sources CONFIGURE_DEPENDS src/*.cpp src/*.h)
list(REMOVE_ITEM opinionated_sources ${CMAKE_SOURCE_DIR}/src/main.cpp)
add_library(opinionated_core STATIC ${opinionated_sources})
target_include_directories(opinionated_core PUBLIC src)
target_link_libraries(opinionated_core PUBLIC
  Qt6::Core Qt6::Gui Qt6::Network Qt6::Qml Qt6::Quick Qt6::QuickControls2 Qt6::DBus Qt6::Sql)
target_compile_options(opinionated_core PUBLIC -Wall -Wextra)

add_executable(opinionated src/main.cpp src/resources.qrc)
target_link_libraries(opinionated PRIVATE opinionated_core)

# The tests load the real Main.qml, so they carry the resources too.
enable_testing()
add_executable(opinionated_tests tests/opinionated_tests.cpp src/resources.qrc)
target_link_libraries(opinionated_tests PRIVATE opinionated_core Qt6::Test)
add_test(NAME opinionated_tests COMMAND opinionated_tests)
set_tests_properties(opinionated_tests PROPERTIES ENVIRONMENT QT_QPA_PLATFORM=offscreen)

# `cmake --install build --prefix ~/.local` puts the app in the launcher
# before it is packaged; a package installs the same files under /usr.
include(GNUInstallDirs)
install(TARGETS opinionated RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR})
install(FILES share/opinionated.desktop DESTINATION ${CMAKE_INSTALL_DATADIR}/applications)
install(FILES share/opinionated.svg DESTINATION ${CMAKE_INSTALL_DATADIR}/icons/hicolor/scalable/apps)
install(FILES LICENSE DESTINATION ${CMAKE_INSTALL_DATADIR}/licenses/opinionated)
