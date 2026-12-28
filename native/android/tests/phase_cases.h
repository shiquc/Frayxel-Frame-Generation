#pragma once
#include "frayxel_rt.h"
#include <limits>

// Nonuniform, including pairs entirely to the left/right of a scene cut.
inline constexpr FxRtPhases phaseCases[]{
    {1, {0.375f}}, {2, {0.13f, 0.42f}}, {3, {0.53f, 0.62f, 0.98f}},
    {4, {0.09f, 0.21f, 0.5f, 0.73f}}, {5, {0.03f, 0.19f, 0.38f, 0.71f, 0.91f}},
    {2, {0.5f, 0.81f}}, {2, {0.17f, 0.5f}}, {3, {0.27f, 0.5f, 0.67f}},
    {5, {0.14f, 0.5f, 0.65f, 0.8f, 0.91f}}
};
inline constexpr FxRtPhases invalidCases[]{
    {1, {0}}, {1, {1}}, {1, {-0.1f}}, {1, {1.1f}},
    {2, {0.2f, 0.2f}}, {2, {0.7f, 0.3f}}, {6, {}},
    {1, {std::numeric_limits<float>::infinity()}},
    {1, {std::numeric_limits<float>::quiet_NaN()}}
};
