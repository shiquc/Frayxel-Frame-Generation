include_guard(GLOBAL)
if(NOT ANDROID OR NOT ANDROID_ABI MATCHES "^(arm64-v8a|x86_64)$" OR ANDROID_PLATFORM MATCHES "^(android-)?([0-9]|1[0-9]|2[0-8])$")
    message(FATAL_ERROR "Frayxel needs Android API 29+ on arm64-v8a or x86_64")
endif()
set(_fxlib "${CMAKE_CURRENT_LIST_DIR}/jniLibs/${ANDROID_ABI}/libfrayxel_vk.so")
if(NOT EXISTS "${_fxlib}")
    message(FATAL_ERROR "Missing ${_fxlib}")
endif()
add_library(Frayxel::Vulkan SHARED IMPORTED GLOBAL)
set_target_properties(Frayxel::Vulkan PROPERTIES
    IMPORTED_LOCATION "${_fxlib}" IMPORTED_SONAME "libfrayxel_vk.so"
    INTERFACE_INCLUDE_DIRECTORIES "${CMAKE_CURRENT_LIST_DIR}/include"
    INTERFACE_LINK_LIBRARIES vulkan)
unset(_fxlib)
