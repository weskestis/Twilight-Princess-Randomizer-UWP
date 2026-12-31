"""Align the map's palette background with its unshifted Xbox GPU copy."""
from pathlib import Path
import sys


def patch(root: Path):
    pipeline = root / "pc/external/rainfall/src/rainfall/render/sdl/gpu_pipeline_sdl.cpp"
    backend = pipeline.read_text(encoding="utf-8")
    for anchor in ("static const float kGxRasterOffset = 1.0f / 12.0f;",
                   "(cmd.viewport.x - kGxRasterOffset) * scaleX",
                   "(cmd.viewport.y - kGxRasterOffset) * scaleY"):
        if backend.count(anchor) != 1:
            raise RuntimeError("Recheck the Rainfall map raster offset before applying this patch")

    path = root / "src/d/d_map_path.cpp"
    source = path.read_text(encoding="utf-8")
    start = source.index("void dRenderingFDAmap_c::preRenderingMap() {")
    end = source.index("void dRenderingFDAmap_c::postRenderingMap()", start)
    block = source[start:end]
    viewport = "    GXSetViewport(0.0f, 0.0f, mTexWidth, mTexHeight, 0.0f, 1.0f);"
    fill = "    drawBack();"
    if "constexpr f32 mapFillOffset" in block:
        return
    if block.count(viewport) != 1 or block.count(fill) != 1 or block.index(viewport) > block.index(fill):
        raise RuntimeError("Unexpected map background draw sequence")
    # Only the solid fill needs to cover every copied pixel. Keep the viewport
    # used by all visible map paths, icons and the player marker unchanged.
    block = block.replace(viewport, """    // Rainfall subtracts kGxRasterOffset from the viewport but copies the
    // palette indices from (0, 0). Align the fill so the last column and row
    // receive the map background index even at high internal resolutions.
    constexpr f32 mapFillOffset = 1.0f / 12.0f;
    GXSetViewport(mapFillOffset, mapFillOffset, mTexWidth, mTexHeight, 0.0f, 1.0f);""")
    block = block.replace(fill, fill + "\n" + viewport)
    path.write_text(source[:start] + block + source[end:], encoding="utf-8", newline="\n")


if __name__ == "__main__":
    patch(Path(sys.argv[1]))
