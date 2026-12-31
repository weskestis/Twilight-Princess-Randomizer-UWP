from pathlib import Path
p=Path('cr/pc/src/main_pc.cpp')
s=p.read_text(encoding='utf8')
def edit(a,b):
 global s
 if s.count(a)!=1:raise ValueError(f'main_pc.cpp: {a!r} found {s.count(a)} times')
 s=s.replace(a,b)
a='if (!cr::uwp::prepareFolders()) return 1;'
edit(a,a+'\n        if (!cr_start()) return 1;')
a='    cr::rf::initCard();'
edit(a,'''    if(const char* directory=cr_savepath()){
        Config::paths.save_folder.value=directory;
        Config::paths.active_save.value="gczelda2";
        std::filesystem::create_directories(cr::uwp::localFolder()/directory);
    }
'''+a)
edit('                tp_tick();','                tp_tick();\n                cr_update();')
p.write_text('extern int cr_start();\nextern const char* cr_savepath();\nextern void cr_update();\n'+s,encoding='utf8')
