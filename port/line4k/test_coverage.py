"""Run with python port/line4k/test_coverage.py cr after install.py.

Check map fill coverage in a pixel-center model of the pinned SDL renderer.
This exercises internal render sizes, independent of the display refresh rate.
"""
from pathlib import Path
import re
import sys


def check(root: Path):
    rf = root / "pc/external/rainfall"
    gpu = (rf / "src/rainfall/render/sdl/gpu_pipeline_sdl.cpp").read_text(encoding="utf-8")
    policy = (rf / "include/rainfall/render/common/efb_copy_policy.h").read_text(encoding="utf-8")
    assert "out->w = (int)(srcW * scX);" in policy and "out->h = (int)(srcH * scY);" in policy
    assert "floorf((cmd.scissor.x + cmd.scissor.w) * scaleX + 0.5f)" in gpu
    assert "floorf((cmd.scissor.y + cmd.scissor.h) * scaleY + 0.5f)" in gpu
    source = (root / "src/d/d_map_path.cpp").read_text(encoding="utf-8")
    block = source.split("void dRenderingFDAmap_c::preRenderingMap() {")[1].split(
        "void dRenderingFDAmap_c::postRenderingMap()")[0]
    before, after = block.split("    drawBack();")
    assert "GXSetViewport(mapFillOffset, mapFillOffset, mTexWidth, mTexHeight, 0.0f, 1.0f);" in before
    assert "GXSetScissor(0, 0, mTexWidth, mTexHeight);" in before
    assert "GXSetViewport(0.0f, 0.0f, mTexWidth, mTexHeight, 0.0f, 1.0f);" in after
    raster = 1.0 / float(re.search(r"kGxRasterOffset = 1.0f / ([0-9.]+)f;", gpu)[1])
    fill = 1.0 / float(re.search(r"mapFillOffset = 1.0f / ([0-9.]+)f;", before)[1])
    checks = gaps = 0
    for base, limit in ((608, 7680), (448, 4320)):
        for pixels in range(base, limit + 1):
            scale = pixels / base
            for size in (96, 144, 216):
                extent = size * scale
                copied = int(extent)
                scissor = int(extent + 0.5)
                last = copied - 0.5
                if extent - raster * scale <= last:
                    gaps += 1
                origin = (fill - raster) * scale
                assert origin <= 0.5 and origin + extent > last and scissor >= copied, (base, pixels, size)
                checks += 1
    assert gaps > 0
    print(f"Map background covered {checks} copy-axis cases. Original viewport missed {gaps} trailing edges.")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
