// Offline shader smoke test. Build the same HLSL as the runtime, no disc needed.
#include "shader_gen_common.h"
#include <fstream>
#include <iostream>

using namespace rainfall::shader;

static void output(const char* file, const std::string& source) {
    std::ofstream out(file, std::ios::binary);
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out << source;
    out.close();
    std::cout << file << "  " << source.size() << " bytes\n";
}

int main() {
    constexpr int draws = rainfall::gpu::kMaxDrawInstances;
    BootstrapTarget boot{Lang::Hlsl, draws, false, false, true};
    DepthToIA8Target depth{Lang::Hlsl, false, true};
    output("boot.vs", bootstrapVertex(boot));
    output("boot.ps", bootstrapFragment(boot));
    output("depth.vs", depthToIA8Vertex(depth));
    output("depth.ps", depthToIA8Fragment(depth));
    output("bloom.vs", bloomBlurVertex(Lang::Hlsl));
    output("bloom.ps", bloomBlurFragment(Lang::Hlsl));

    Config cfg{};
    cfg.numTevStages = 1;
    auto& stage = cfg.tevStages[0];
    stage.color = {GX_CC_ZERO, GX_CC_TEXC, GX_CC_RASC, GX_CC_ZERO, GX_TEV_ADD, 0, 0, 1, 0};
    stage.alpha = {GX_CA_ZERO, GX_CA_TEXA, GX_CA_RASA, GX_CA_ZERO, GX_TEV_ADD, 0, 0, 1, 0};
    cfg.numTexGens = 1;
    cfg.texGens[0] = {GX_TG_MTX2x4, GX_TG_TEX0, GX_IDENTITY, 0, GX_PTIDENTITY};
    cfg.texEnabled = 1;
    cfg.texFormats[0] = GX_TF_RGBA8;
    cfg.swapTable[0] = {GX_CH_RED, GX_CH_GREEN, GX_CH_BLUE, GX_CH_ALPHA};
    cfg.numColorChans = 1;
    cfg.vtxAttrMask = kVtxClr0;
    cfg.colorChans[0].matSrc = GX_SRC_VTX;
    stage.channelId = GX_COLOR0A0;
    int samplers = 0;
    Target target{Lang::Hlsl, false, true, draws, false};
    output("texture.vs", vertexShader(cfg, target));
    output("texture.ps", fragmentShader(cfg, target, &samplers));
    if (samplers != 1) return 1;
    cfg.useBones = 1;
    cfg.fogType = GX_FOG_PERSP_LIN;
    cfg.colorChans[0] = {1, GX_SRC_VTX, GX_SRC_VTX, 3, GX_DF_CLAMP, GX_AF_NONE};
    output("lit.vs", vertexShader(cfg, target));
    output("lit.ps", fragmentShader(cfg, target, &samplers));
    cfg.texFormats[0] = GX_TF_C8;
    cfg.texIndexedSampling = 1;
    cfg.texIndexedLinear = 1;
    output("palette.ps", fragmentShader(cfg, target, &samplers));
    return 0;
}
