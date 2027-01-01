cmake_minimum_required(VERSION 3.22)
project("osllm" LANGUAGES C CXX)

set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)

# llama.cpp скачивается при сборке (см. .github/workflows/android.yml) в папку llama.cpp рядом
set(LLAMA_SRC ${CMAKE_CURRENT_LIST_DIR}/llama.cpp)

if(ANDROID_ABI STREQUAL "arm64-v8a")
    set(GGML_CPU_ARM_ARCH "armv8.2-a+dotprod+fp16" CACHE STRING "" FORCE)
    set(GGML_CPU_KLEIDIAI OFF CACHE BOOL "" FORCE)
    set(GGML_OPENMP ON CACHE BOOL "" FORCE)
else()
    # x86_64 — только для проверок на эмуляторе
    set(GGML_OPENMP OFF CACHE BOOL "" FORCE)
    foreach(f GGML_AVX GGML_AVX2 GGML_FMA GGML_F16C)
        set(${f} ON CACHE BOOL "" FORCE)
    endforeach()
endif()

add_subdirectory(${LLAMA_SRC} build-llama EXCLUDE_FROM_ALL)

add_library(osllm SHARED llm_jni.cpp)
target_include_directories(osllm PRIVATE ${LLAMA_SRC}/include ${LLAMA_SRC}/common ${LLAMA_SRC}/ggml/include)
target_link_libraries(osllm llama llama-common android log)
