"""Verify the HUD's visible texture mapping and right-edge filtering footprint."""
from pathlib import Path
import sys


def check(root: Path):
    picture = (root / "libs/JSystem/src/J2DGraph/J2DPicture.cpp").read_text(encoding="utf-8")
    header = (root / "libs/JSystem/include/JSystem/J2DGraph/J2DPicture.h").read_text(encoding="utf-8")
    hud = (root / "src/d/d_meter_map.cpp").read_text(encoding="utf-8")
    assert header.count("void drawWithRightGuard(") == 1
    assert hud.count("mMapJ2DPicture->drawWithRightGuard(") == 1
    assert "rainfall::render::isMirrored(), false, false, true);" in hud
    assert "drawWithRightGuard(x, y, width, height, mirrorX, mirrorY, rotate90, false);" in picture
    code = picture.split("void J2DPicture::drawWithRightGuard(")[1].split("void J2DPicture::drawOut(")[0]
    assert code.index("endExplicitDims") < code.index("if (trimRight && !rotate90)")
    assert "if (mirrorX) leftEdge = width / 256.0f;" in code
    assert "else rightEdge -= width / 256.0f;" in code
    assert "if (uv.x == 256) uv.x = 255;" in code
    for edge in ("leftEdge", "rightEdge"):
        for y in ("0.0f", "height"):
            assert code.count(f"GXPosition3f32({edge}, {y}, 0.0f);") == 1
    # Match Rainfall's 16:9 viewport and integer destination size at 2160p.
    game_w = int(448 * 16 / 9)
    render_w = int(game_w * (2160 / 448))
    for width in (96, 144, 216):
        texels = int(width * (render_w / game_w))
        for mirror in (False, True):
            left, right = (width / 256, width) if mirror else (0, width * 255 / 256)
            u0, u1 = (255 / 256, 0) if mirror else (0, 255 / 256)
            # Every surviving position keeps its original UV, even in mirror mode.
            for t in (0, 0.25, 0.5, 0.75, 1):
                pixel_x = left + t * (right - left)
                uv = u0 + t * (u1 - u0)
                assert uv == (1 - pixel_x / width if mirror else pixel_x / width)
                # Both bilinear taps stay below the final texel.
                assert (uv * texels - 0.5) // 1 + 1 < texels - 1
    print("2160p HUD right-edge filtering and mirrored mapping passed for 96, 144 and 216.")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
