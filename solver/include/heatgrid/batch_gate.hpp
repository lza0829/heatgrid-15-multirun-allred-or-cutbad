#pragma once
#include <string>
#include <vector>
namespace heatgrid {

// 批跑听边：两档互斥
//   MODE_ALLRED  —— 全灭：任一场未过帽，有效过关集合为空（好场也不得留在集合里）
//   MODE_CUTBAD  —— 剔坏留好：坏场排除，好场只要自身过帽就必须留在有效集合里
constexpr int MODE_ALLRED = 1;
constexpr int MODE_CUTBAD = 2;

struct BatchVerdict {
  bool ok{false};
  std::vector<std::string> passed;
  std::string summary;
};

BatchVerdict gate_batch(const std::vector<bool>& scenario_ok, int mode);
}  // namespace heatgrid
