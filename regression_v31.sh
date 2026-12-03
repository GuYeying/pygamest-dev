#!/usr/bin/env bash
# 桌面回归矩阵：v3.1 全显式批次（20s/案例，双判据）
# 案例路径以 examples/ 为根；2026-12-02 对齐目录重组后的真实位置
# （test_examples / probe_tests / leak_tests），此前全部按 examples/ 根拼路径
# 已整体失效。PY 可用环境变量覆盖（默认 debug 解释器）。
cd /d/Projects/Rust/pygame-rs-dev
PY="${PY:-./target/debug/python.exe}"
PYABS="$(cd "$(dirname "$PY")" && pwd)/$(basename "$PY")"
PASS=(); FAIL=(); DEMO=()
run_case() {
  local name="$1" expect="$2" dur="${3:-20}"
  local slug="${name//\//_}"
  local dir; dir="$(dirname "examples/$name")"
  ( cd "$dir" && exec "$PYABS" "$(basename "$name")" ) > "/tmp/reg_$slug.log" 2>&1 &
  local pid=$!
  sleep "$dur"
  kill $pid 2>/dev/null; wait $pid 2>/dev/null
  local log="/tmp/reg_$slug.log"
  if grep -qE "panicked|Validation Error|ModuleNotFoundError|ImportError|thread '" "$log"; then
    FAIL+=("$name(panic)"); echo "[FAIL-panic] $name"
  elif [ "$expect" = "1" ]; then
    if grep -qE "SUMMARY PASS|汇总: 全部通过|ALL PASS|\[OK\]" "$log"; then
      PASS+=("$name"); echo "[PASS] $name"
    else
      FAIL+=("$name(no-summary)"); echo "[FAIL] $name — $(grep -E 'FAIL|SUMMARY|汇总|异常|Error' "$log" | tail -2)"
    fi
  else
    DEMO+=("$name"); echo "[demo-ok] $name"
  fi
}
run_case test_examples/fluid2d_test.py 1
run_case test_examples/fluid_test.py 1
run_case test_examples/cube_rotate.py 1
run_case test_examples/math_test.py 1
run_case test_examples/font_test.py 1
run_case test_examples/gfxdraw_test.py 0
run_case test_examples/render_unify_demo.py 0
run_case test_examples/mesh_builder_demo.py 1
run_case test_examples/gfx3d_demo.py 0
run_case test_examples/center_origin_demo.py 0
run_case test_examples/blit_transform_demo.py 0
run_case test_examples/custom_pipeline_demo.py 0
run_case probe_tests/compute_probe.py 0
run_case leak_tests/leak_e_writes.py 0
run_case leak_tests/leak_f_render.py 0
run_case leak_tests/leak_i_gfx3d.py 0
run_case test_examples/egui.py 0 22
run_case test_examples/fluid3d_game.py 0
# —— 动画与流体补测（纯视觉演示，只判 panic）——
run_case test_examples/spine_full_test.py 1
run_case test_examples/ozz_full_test.py 1
run_case test_examples/live2d_full_test.py 1
run_case test_examples/fluid_pipeline_test.py 0
run_case test_examples/fluid2d_debug_calib.py 0
run_case test_examples/water_pool.py 0
echo "=== 汇总: PASS=${#PASS[@]} demo=${#DEMO[@]} FAIL=${#FAIL[@]} ==="
printf '%s\n' "${FAIL[@]}"
