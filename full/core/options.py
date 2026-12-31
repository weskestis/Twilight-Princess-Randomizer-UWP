"""Bind the generator's gameplay assumptions without persisting changes to ordinary saves."""
from pathlib import Path
def replace(path,changes,decl):
    p=Path('cr/src/d')/path
    text=p.read_text(encoding='utf-8')
    for a,b in changes:
        if text.count(a)!=1:raise ValueError('Unknown CR revision for '+path+' '+a)
        text=text.replace(a,b)
    p.write_text(decl+'\n'+text,encoding='utf-8')
decl='extern bool cr_transform_anywhere();'
calls=['fopAcIt_Judge((fopAcIt_JudgeFunc)daMidna_searchNpc, &'+var+')' for var in ('tmp','far')]
replace('actor/d_a_midna.cpp',[(call,'(!cr_transform_anywhere() && '+call+')') for call in calls],decl)
a='strcmp("F_SP116", dComIfGp_getStartStageName()) == 0 && dComIfGs_isSaveDunSwitch(60)'
replace('d_msg_flow.cpp',[(a,'!cr_transform_anywhere() && '+a)],decl)
replace('d_save.cpp',[(f'case {tier}:\n            return {original};',f'case {tier}:\n            return cr_big_wallet() ? {bigger} : {original};') for tier,original,bigger in [('WALLET',300,500),('BIG_WALLET',600,1000),('GIANT_WALLET',1000,2000)]],'extern bool cr_big_wallet();')
a='''std::clamp(
                    Config::enhancements.damage_taken_multiplier.value,
                    0.5f,
                    4.0f
                )'''
# Only change damage for this game session. No writes to regular settings.
replace('actor/d_a_alink_damage.inc',[(a,'cr_damage('+a+')')],'extern float cr_damage(float);')
