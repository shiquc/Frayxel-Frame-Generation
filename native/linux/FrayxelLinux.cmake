if(TARGET Frayxel::Vulkan)
    return()
endif()
if(NOT CMAKE_SYSTEM_NAME STREQUAL "Linux" OR NOT CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86_64|amd64|AMD64)$"
   OR NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
    message(FATAL_ERROR "Use a Linux x86_64 target")
endif()
find_package(Vulkan REQUIRED)
add_library(Frayxel::Vulkan SHARED IMPORTED GLOBAL)
set_target_properties(Frayxel::Vulkan PROPERTIES
    IMPORTED_LOCATION "${CMAKE_CURRENT_LIST_DIR}/lib/libfrayxel_vk.so.0"
    IMPORTED_SONAME libfrayxel_vk.so.0
    INTERFACE_INCLUDE_DIRECTORIES "${CMAKE_CURRENT_LIST_DIR}/include"
    INTERFACE_LINK_LIBRARIES Vulkan::Vulkan)
