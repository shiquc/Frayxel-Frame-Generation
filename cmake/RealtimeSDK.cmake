include(CMakePackageConfigHelpers)
set(sdk_config lib/cmake/Frayxel)
install(TARGETS frayxel_gpu frayxel_headers EXPORT FrayxelTargets
    RUNTIME DESTINATION bin/x64 ARCHIVE DESTINATION lib/x64)
install(EXPORT FrayxelTargets NAMESPACE Frayxel:: DESTINATION ${sdk_config})
configure_package_config_file(cmake/FrayxelConfig.cmake.in
    "${CMAKE_CURRENT_BINARY_DIR}/FrayxelConfig.cmake" INSTALL_DESTINATION ${sdk_config})
write_basic_package_version_file("${CMAKE_CURRENT_BINARY_DIR}/FrayxelConfigVersion.cmake"
    VERSION "${PROJECT_VERSION}" COMPATIBILITY SameMinorVersion)
install(FILES "${CMAKE_CURRENT_BINARY_DIR}/FrayxelConfig.cmake"
    "${CMAKE_CURRENT_BINARY_DIR}/FrayxelConfigVersion.cmake" DESTINATION ${sdk_config})
install(FILES native/frayxel.h native/frayxel_rt_d3d11.h DESTINATION include)
install(FILES frayxel/motion.json DESTINATION models)
install(FILES docs/integration.md DESTINATION docs)
install(FILES samples/realtime_d3d11/CMakeLists.txt samples/realtime_d3d11/main.cpp
    DESTINATION samples/realtime_d3d11)
configure_file(cmake/Manifest.cmake.in "${CMAKE_CURRENT_BINARY_DIR}/Manifest.cmake" @ONLY)
install(SCRIPT "${CMAKE_CURRENT_BINARY_DIR}/Manifest.cmake")
