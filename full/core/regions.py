"""Adapt 1.0.6 save flag numbering to Courage Reborn's native field accessors."""
from pathlib import Path
def apply(text):
    head = 'void onRegionFlag(int i_stageNo, int i_no) {'
    pos = text.index(head)
    end = text.index('\n}',pos)+2
    if 'regionFlags[offset] |=' not in text[pos:end]:
        raise ValueError('Unexpected region flag writer in upstream tools.cpp')
    return text[:pos]+head+"""
    // The startflags table counts from the MSB of each GameCube save word.
    // The first seven fields are 32-bit. The final two are single bytes.
    if (i_stageNo < 0 || i_stageNo >= 32 || i_no < 0 || i_no >= 240) return;
    auto& bits = dComIfGs_getSaveData()->getSave(i_stageNo).getBit();
    if (i_no < 64)       bits.onTbox(i_no ^ 31);
    else if (i_no < 192) bits.onSwitch((i_no - 64) ^ 31);
    else if (i_no < 224) bits.onItem((i_no - 192) ^ 31);
    else if (i_no < 232) bits.setKeyNum(static_cast<u8>(bits.getKeyNum() | (0x80u >> (i_no & 7))));
    else                 bits.onDungeonItem((i_no - 232) ^ 7);
}"""+text[end:]
if __name__=='__main__':
    p=Path('crgen/dusklight-randomizer/src/tools.cpp')
    p.write_text(apply(p.read_text(encoding='utf8')),encoding='utf8')
