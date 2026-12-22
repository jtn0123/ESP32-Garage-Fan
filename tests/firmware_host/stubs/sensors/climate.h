#pragma once
namespace climate {
inline void refresh_inside() {}
inline float garage_c = 25, yard_c = 20;  // a test may make it winter
inline float inside_c() { return garage_c; }
inline float outside_c_fresh() { return yard_c; }
}  // namespace climate
