cmake_minimum_required(VERSION 3.16)
project(SteamNFCDesktop VERSION 2.0.0 LANGUAGES NONE)

find_package(Python3 3.10 REQUIRED COMPONENTS Interpreter)
message(STATUS "Python: ${Python3_EXECUTABLE}")

set(VENV_DIR "${CMAKE_SOURCE_DIR}/.venv")
if(WIN32)
  set(VP "${VENV_DIR}/Scripts/python.exe")
  set(VI "${VENV_DIR}/Scripts/pip.exe")
else()
  set(VP "${VENV_DIR}/bin/python")
  set(VI "${VENV_DIR}/bin/pip")
endif()

add_custom_target(venv
  COMMAND ${Python3_EXECUTABLE} -m venv "${VENV_DIR}"
  COMMENT "Creating virtual environment")

add_custom_target(install_deps
  COMMAND "${VI}" install --upgrade pip
  COMMAND "${VI}" install -r "${CMAKE_SOURCE_DIR}/requirements.txt"
  DEPENDS venv
  WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
  COMMENT "Installing dependencies")

add_custom_target(run
  COMMAND "${VP}" "${CMAKE_SOURCE_DIR}/src/main.py"
  DEPENDS install_deps
  WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
  COMMENT "Running Steam NFC Launcher Desktop")

add_custom_target(dist
  COMMAND "${VI}" install pyinstaller
  COMMAND "${VP}" -m PyInstaller
    --noconfirm --onefile --windowed
    --name "SteamNFCLauncher"
    --hidden-import pystray._win32
    --hidden-import PIL._tkinter_finder
    --hidden-import qrcode.image.pil
    --hidden-import websockets
    --distpath "${CMAKE_BINARY_DIR}/dist"
    --workpath "${CMAKE_BINARY_DIR}/build"
    --specpath "${CMAKE_BINARY_DIR}"
    "${CMAKE_SOURCE_DIR}/src/main.py"
  DEPENDS install_deps
  WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
  COMMENT "Building standalone executable")

add_custom_target(clean_all
  COMMAND ${CMAKE_COMMAND} -E remove_directory "${VENV_DIR}"
  COMMAND ${CMAKE_COMMAND} -E remove_directory "${CMAKE_BINARY_DIR}"
  COMMENT "Cleaning build artefacts")

message(STATUS "Targets: venv | install_deps | run | dist | clean_all")
