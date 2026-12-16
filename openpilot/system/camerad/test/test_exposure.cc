#include <algorithm>
#include <vector>

#include "common/tests/native_test.h"
#include "system/camerad/cameras/camera_common.h"
#include "system/camerad/cameras/nv12_info.h"

static void test_exposure() {
  constexpr int width = 1928, height = 1208;
  const auto [stride, y_height, uv_height, size] = get_nv12_info(width, height);
  CHECK(stride > width);

  // Poison the padding and give the bottom-right patch a distinct brightness.
  std::vector<uint8_t> pixels(size, 255);
  VisionBuf frame;
  frame.addr = pixels.data();
  frame.len = size;
  frame.init_yuv(width, height, stride, stride * y_height);
  CameraBuf camera;
  camera.cur_yuv_buf = &frame;
  camera.out_img_width = width;
  camera.out_img_height = height;
  const Rect patch = {width - 64, height - 64, 64, 64};
  for (int y = 0; y < height; ++y) {
    uint8_t *row = frame.y + y * stride;
    std::fill_n(row, width, 32);
    if (y >= patch.y) std::fill_n(row + patch.x, patch.w, 128);
  }
  CHECK(calculate_exposure_value(&camera, patch, 2, 2) == 128.0f / 256);
  CHECK(calculate_exposure_value(&camera, patch, 2, 4) == 128.0f / 256);
  CHECK(calculate_exposure_value(&camera, {0, 0, width, height}, 2, 2) == 32.0f / 256);
}

int main() {
  return run_native_test(test_exposure);
}
