// 批跑门闩单测：全灭档 / 剔坏留好档语义、位置无关、翻边整表对调。
#include "heatgrid/batch_gate.hpp"

#include <cstdlib>
#include <iostream>
#include <vector>

using heatgrid::BatchVerdict;
using heatgrid::gate_batch;
using heatgrid::MODE_ALLRED;
using heatgrid::MODE_CUTBAD;

static int failures = 0;

static void check(bool cond, const std::string& what) {
  if (!cond) {
    std::cerr << "FAIL: " << what << "\n";
    ++failures;
  }
}

static std::vector<bool> marks(const std::string& s) {
  std::vector<bool> out;
  for (char c : s) out.push_back(c == '1');
  return out;
}

int main() {
  // 三场全好：两档集合一致，均含三场
  {
    auto good = marks("111");
    BatchVerdict a = gate_batch(good, MODE_ALLRED);
    BatchVerdict c = gate_batch(good, MODE_CUTBAD);
    check(a.ok && c.ok, "all-good 两档 ok");
    check(a.passed.size() == 3 && c.passed.size() == 3, "all-good 两档各留三场");
  }

  // 两好一坏，坏在尾
  {
    auto m = marks("110");
    BatchVerdict a = gate_batch(m, MODE_ALLRED);
    BatchVerdict c = gate_batch(m, MODE_CUTBAD);
    check(!a.ok && a.passed.empty(), "allred 两好一坏(坏尾)：集合必须为空");
    check(!c.ok && c.passed.size() == 2, "cutbad 两好一坏(坏尾)：只留两好场");
    check(c.passed[0] == "0" && c.passed[1] == "1", "cutbad 留下的是前两好场");
  }

  // 两好一坏，坏在首：好场不得因坏场位置被踢
  {
    auto m = marks("011");
    BatchVerdict a = gate_batch(m, MODE_ALLRED);
    BatchVerdict c = gate_batch(m, MODE_CUTBAD);
    check(!a.ok && a.passed.empty(), "allred 两好一坏(坏首)：集合必须为空");
    check(c.passed.size() == 2, "cutbad 两好一坏(坏首)：仍留两好场");
    check(c.passed[0] == "1" && c.passed[1] == "2", "cutbad 留下的是后两好场");
  }

  // 一好两坏，坏在尾两笔
  {
    auto m = marks("100");
    BatchVerdict a = gate_batch(m, MODE_ALLRED);
    BatchVerdict c = gate_batch(m, MODE_CUTBAD);
    check(a.passed.empty(), "allred 一好两坏：集合为空");
    check(c.passed.size() == 1 && c.passed[0] == "0", "cutbad 一好两坏：只留真正过帽的好场");
  }

  // 一好两坏，唯一好场在首（坏场占尾）—— 同夹具位置对照
  {
    auto m = marks("100");
    BatchVerdict c = gate_batch(m, MODE_CUTBAD);
    check(c.passed.size() == 1 && c.passed[0] == "0", "cutbad 好场在首不被位置踢掉");
  }

  // 全坏：两档集合皆空
  {
    auto m = marks("000");
    check(gate_batch(m, MODE_ALLRED).passed.empty(), "allred 全坏：空集");
    check(gate_batch(m, MODE_CUTBAD).passed.empty(), "cutbad 全坏：空集");
  }

  // 翻边：同一组 marks，换听边后有效集合整表对调（非空 <-> 空）
  {
    auto m = marks("110");
    BatchVerdict a = gate_batch(m, MODE_ALLRED);
    BatchVerdict c = gate_batch(m, MODE_CUTBAD);
    check(a.passed.empty() && c.passed.size() == 2, "翻边：空集与两好场整表对调");
  }

  // 空批次：无坏场，两档皆 ok、空集
  {
    std::vector<bool> empty;
    BatchVerdict a = gate_batch(empty, MODE_ALLRED);
    BatchVerdict c = gate_batch(empty, MODE_CUTBAD);
    check(a.ok && c.ok && a.passed.empty() && c.passed.empty(), "空批次语义");
  }

  // 非法听边必须报错，不许静默落某一档
  {
    auto m = marks("111");
    bool threw = false;
    try {
      (void)gate_batch(m, 99);
    } catch (const std::invalid_argument&) {
      threw = true;
    }
    check(threw, "非法 mode 抛 invalid_argument");
  }

  if (failures == 0) {
    std::cout << "batch_gate tests: all passed\n";
    return EXIT_SUCCESS;
  }
  std::cerr << "batch_gate tests: " << failures << " failure(s)\n";
  return EXIT_FAILURE;
}
