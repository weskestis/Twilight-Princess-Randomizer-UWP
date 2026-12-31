"""Trim only the HUD map's rightmost UV step and the matching piece of geometry."""
from pathlib import Path
import sys


def once(source, old, new):
    if source.count(old) != 1:
        raise RuntimeError(f"Unexpected HUD source: {old[:80]}")
    return source.replace(old, new)


def guard(root: Path):
    header = root / "libs/JSystem/include/JSystem/J2DGraph/J2DPicture.h"
    picture = root / "libs/JSystem/src/J2DGraph/J2DPicture.cpp"
    hud = root / "src/d/d_meter_map.cpp"
    h, p, m = (f.read_text(encoding="utf-8") for f in (header, picture, hud))
    if "void drawWithRightGuard(" in h and "void J2DPicture::drawWithRightGuard(" in p and "mMapJ2DPicture->drawWithRightGuard(" in m:
        return

    decl = "    virtual void draw(f32, f32, f32, f32, bool, bool, bool);"
    h = once(h, decl, decl + "\n    void drawWithRightGuard(f32, f32, f32, f32, bool, bool, bool, bool);")
    start = p.index("void J2DPicture::draw(f32 x, f32 y, f32 width, f32 height, bool mirrorX, bool mirrorY,")
    end = p.index("void J2DPicture::drawOut(", start)
    block = p[start:end]
    block = once(block, "bool rotate90) {", """bool rotate90) {
    drawWithRightGuard(x, y, width, height, mirrorX, mirrorY, rotate90, false);
}

void J2DPicture::drawWithRightGuard(f32 x, f32 y, f32 width, f32 height, bool mirrorX,
                                   bool mirrorY, bool rotate90, bool trimRight) {""")
    begin = "        GXBegin(GX_QUADS, GX_VTXFMT0, 4);"
    block = once(block, begin, """        // One 8.8 UV step excludes the final filtered column of the HUD map.
        // Move the matching vertices by the same fraction after interpolation
        // so the path, player marker and mirrored map retain their positions.
        f32 leftEdge = 0.0f;
        f32 rightEdge = width;
        if (trimRight && !rotate90) {
            if (mirrorX) leftEdge = width / 256.0f;
            else rightEdge -= width / 256.0f;
            for (auto& uv : coords) {
                if (uv.x == 256) uv.x = 255;
            }
        }

""" + begin)
    for x, edge in (("0.0f", "leftEdge"), ("width", "rightEdge")):
        for y in ("0.0f", "height"):
            block = once(block, f"GXPosition3f32({x}, {y}, 0.0f);", f"GXPosition3f32({edge}, {y}, 0.0f);")
    p = p[:start] + block + p[end:]
    start = m.index("            mMapJ2DPicture->draw(x, drawPosY + cr::render::viewport::mHUDMapY")
    end = m.index("            cr::render::viewport::end();", start)
    block = once(m[start:end], "mMapJ2DPicture->draw(", "mMapJ2DPicture->drawWithRightGuard(")
    block = once(block, "rainfall::render::isMirrored(), false, false);", "rainfall::render::isMirrored(), false, false, true);")
    m = m[:start] + block + m[end:]
    for file, source in ((header, h), (picture, p), (hud, m)):
        file.write_text(source, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    guard(Path(sys.argv[1]))
