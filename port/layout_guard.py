"""Keep a failed menu mount out of file selection and log scene transitions."""
from pathlib import Path
import sys

def patch(root):
    def edit(file, before, after):
        p = Path(root) / file
        content = p.read_text(encoding='utf-8')
        if content.count(before) != 1:
            raise RuntimeError('Unexpected source in ' + file + ' for ' + before[:50])
        p.write_text(content.replace(before, after), encoding='utf-8')

    main = 'pc/src/main_pc.cpp'
    anchor = 'extern "C" bool s_turboInput;'
    edit(main, anchor, anchor + r'''

#include <atomic>
static std::atomic<bool> cr_layout_failed{false};
void failStartup(cr::platform::IPlatform&, const std::string&);
void cr_layout_status(bool loaded) {
    if (!loaded) {
        if (!cr_layout_failed.exchange(true))
            std::fprintf(stderr, "Menu archive failed to mount: /res/Layout/main2D.arc\n");
        return;
    }
    std::fprintf(stderr, "Menu archive mounted: /res/Layout/main2D.arc\n");
}
void cr_file_select_status(bool ready) {
    std::fprintf(stderr, "File selection %s\n", ready ? "initialized" : "loading");
}
''')
    anchor = 'while (rainfall::renderer::processEvents() && !exitRequested()) {'
    edit(main, anchor, anchor + '''
            if (cr_layout_failed.load()) {
                failStartup(platform, "Cannot load the main2D.arc menu graphics. "
                    "See LocalState/logs/game-session.log for the disc reader error.");
                return;
            }''')

    logo = 'src/d/d_s_logo.cpp'
    anchor = 'void dScnLogo_c::dvdWaitDraw() {'
    edit(logo, anchor, 'extern void cr_layout_status(bool);\n' + anchor + '''
    if (!mpMain2DCommand) {
        cr_layout_status(false);
        return;
    }''')
    # The DVD command also marks itself complete when mount() returns null.
    # Inspect its result only after the original sync barrier has completed.
    anchor = '''            && preLoad_dyl())
        {
            mDoRst::setLogoScnFlag(0);'''
    edit(logo, anchor, '''            && preLoad_dyl())
        {
            if (!mpMain2DCommand->getArchive()) {
                cr_layout_status(false);
                return;
            }
            cr_layout_status(true);
            mDoRst::setLogoScnFlag(0);''')

    scene = 'src/d/d_s_name.cpp'
    anchor = 's32 dScnName_c::create() {'
    edit(scene, anchor, 'extern void cr_file_select_status(bool);\n' + anchor)
    anchor = '        dFs_c = new dFile_select_c(resInfo->getArchive());'
    edit(scene, anchor, '        cr_file_select_status(false);\n' + anchor)
    anchor = '        mProc = dScnName_PROC_FileSelectOpen;'
    edit(scene, anchor, anchor+'\n        cr_file_select_status(true);')

if __name__ == '__main__':
    patch(sys.argv[1])
