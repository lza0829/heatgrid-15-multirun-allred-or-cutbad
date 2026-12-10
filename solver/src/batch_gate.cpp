#include "heatgrid/batch_gate.hpp"

#include <stdexcept>

namespace heatgrid {

BatchVerdict gate_batch(const std::vector<bool>& scenario_ok, int mode) {
  const bool allred = mode == MODE_ALLRED;
  if (!allred && mode != MODE_CUTBAD) {
    throw std::invalid_argument("unknown batch gate mode: " + std::to_string(mode));
  }

  BatchVerdict v;
  bool any_bad = false;
  for (size_t i = 0; i < scenario_ok.size(); ++i) {
    if (scenario_ok[i]) {
      // cutbad：好场一律保留；allred：先记下，若存在坏场则整表清空
      v.passed.push_back(std::to_string(i));
    } else {
      any_bad = true;
    }
  }

  if (allred) {
    // 全灭档：任一场帽内未过，有效过关集合必须为空
    if (any_bad) v.passed.clear();
    v.ok = !any_bad;
    v.summary = any_bad ? "全灭档：存在坏场，有效过关集合清空"
                        : "全灭档：三场全过，集合保留";
  } else {
    // 剔坏留好档：坏场排除，好场保留；无坏场时与全灭档结果相同
    v.ok = !any_bad;
    v.summary = any_bad ? "剔坏留好档：坏场已剔除，好场保留在有效集合"
                        : "剔坏留好档：无坏场，好场全保留";
  }
  return v;
}

}  // namespace heatgrid
