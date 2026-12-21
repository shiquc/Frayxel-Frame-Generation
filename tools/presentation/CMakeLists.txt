cmake_minimum_required(VERSION 3.20)
project(FrayxelPresentation LANGUAGES CXX)
find_package(Frayxel CONFIG REQUIRED COMPONENTS D3D11)
add_executable(present main.cpp)
target_compile_features(present PRIVATE cxx_std_17)
target_compile_definitions(present PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN UNICODE _UNICODE)
target_link_libraries(present PRIVATE Frayxel::D3D11 d3d11 dxgi winmm)
add_custom_command(TARGET present POST_BUILD COMMAND ${CMAKE_COMMAND} -E copy_if_different
    "$<TARGET_FILE:Frayxel::D3D11>" "$<TARGET_FILE_DIR:present>" VERBATIM)
