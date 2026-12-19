include(CMakePackageConfigHelpers)
set(sdk_config lib/cmake/Frayxel)
configure_package_config_file(cmake/FrayxelConfig.cmake.in
    "${CMAKE_CURRENT_BINARY_DIR}/FrayxelConfig.cmake" INSTALL_DESTINATION ${sdk_config})
write_basic_package_version_file("${CMAKE_CURRENT_BINARY_DIR}/FrayxelConfigVersion.cmake"
    VERSION "${PROJECT_VERSION}" COMPATIBILITY SameMinorVersion)
configure_file(cmake/Manifest.cmake.in "${CMAKE_CURRENT_BINARY_DIR}/Manifest.cmake" @ONLY)

# A component can be installed on its own into an empty directory.
function(frayxel_component backend target)
    if(NOT TARGET ${target})
        return()
    endif()
    set_target_properties(${target} PROPERTIES EXPORT_NAME ${backend})
    if(NOT TARGET Frayxel::${backend})
        add_library(Frayxel::${backend} ALIAS ${target})
    endif()
    install(TARGETS ${target} EXPORT Frayxel${backend}Targets
        RUNTIME DESTINATION bin/x64 COMPONENT ${backend}
        ARCHIVE DESTINATION lib/x64 COMPONENT ${backend})
    install(EXPORT Frayxel${backend}Targets NAMESPACE Frayxel:: DESTINATION ${sdk_config} COMPONENT ${backend})
    install(FILES "${CMAKE_CURRENT_BINARY_DIR}/FrayxelConfig.cmake"
        "${CMAKE_CURRENT_BINARY_DIR}/FrayxelConfigVersion.cmake" DESTINATION ${sdk_config} COMPONENT ${backend})
    install(FILES native/frayxel.h native/frayxel_rt.h ${ARGN} DESTINATION include COMPONENT ${backend})
    install(FILES LICENSE DESTINATION . COMPONENT ${backend})
    install(FILES docs/integration.md DESTINATION docs COMPONENT ${backend})
    if(backend STREQUAL "D3D11")
        install(FILES frayxel/motion.json DESTINATION models COMPONENT ${backend})
        install(FILES samples/realtime_d3d11/CMakeLists.txt samples/realtime_d3d11/main.cpp
            DESTINATION samples/realtime_d3d11 COMPONENT ${backend})
    else()
        set(sample samples/realtime_native)
        if(backend STREQUAL "D3D12")
            set(host host12.h)
        else()
            set(host host_vk.h)
        endif()
        install(FILES ${sample}/CMakeLists.txt ${sample}/main.cpp ${sample}/host.h ${sample}/${host}
            DESTINATION ${sample} COMPONENT ${backend})
    endif()
    install(SCRIPT "${CMAKE_CURRENT_BINARY_DIR}/Manifest.cmake" COMPONENT ${backend})
endfunction()
frayxel_component(D3D11 frayxel_gpu native/frayxel_rt_d3d11.h)
frayxel_component(D3D12 frayxel_d3d12 native/frayxel_d3d12.h native/frayxel_rt_d3d12.h)
frayxel_component(Vulkan frayxel_vk native/frayxel_vk.h native/frayxel_rt_vk.h)
