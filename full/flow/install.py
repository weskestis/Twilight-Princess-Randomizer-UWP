"""Bridge the message loader and the static native flow dispatch tables."""
from pathlib import Path

def patch(filename, decl, changes):
    p=Path("cr/src/d")/filename
    s=p.read_text(encoding="utf-8")
    for old,new in changes:
        if s.count(old)!=1: raise RuntimeError(f"Unexpected anchor in {p}: {old}")
        s=s.replace(old,new)
    p.write_text(decl+s,encoding="utf-8")

patch("d_msg_object.cpp",'''extern void* cr_flow_resource(void*,int);
extern int cr_flow_group(unsigned,int);
extern int cr_flow_actor_group(int,int);
extern unsigned cr_flow_message(unsigned,int);
''',[
    ("mpMsgRes = dMeter2Info_getMsgResource();",
     "mpMsgRes = cr_flow_resource(dMeter2Info_getMsgResource(),0);"),
    ("mpMsgDt = dMeter2Info_getStageMsgResource();",
     "mpMsgDt = cr_flow_resource(dMeter2Info_getStageMsgResource(),param_1);"),
    ("changeGroup(param_0 >= 3000 ? (s16)0 : s_groupID);",
     "changeGroup(cr_flow_actor_group(param_0,param_0 >= 3000 ? (s16)0 : s_groupID));"),
    ("    return messageGroup;","    return cr_flow_group(param_0,messageGroup);"),
    ("u32 dMsgObject_c::getRevoMessageIndex(u32 param_1) {",
     """u32 dMsgObject_c::getRevoMessageIndex(u32 param_1) {
    param_1=cr_flow_message(param_1,param_1>5000?s_groupID:0);""")
])

patch("d_msg_flow.cpp",'''extern unsigned cr_flow_query(unsigned,unsigned,unsigned);
extern int cr_flow_event(unsigned,const unsigned char*);
// FLW1 is already in host order. Widen offsets before adding branch
// results so an invalid index cannot wrap into another conversation.
static bool cr_flow_valid(const unsigned char* table, unsigned index) {
    return table && index < (table[8] | (unsigned(table[9]) << 8));
}
static unsigned short cr_flow_edge(const unsigned char* table, const unsigned short* edges, unsigned index) {
    return table && edges && index < (table[10] | (unsigned(table[11]) << 8)) ? edges[index] : 0xffff;
}
''',[
    # Bound each uninterrupted pass through the native interpreter. Yielding
    # for text input, a choice or a timer starts a fresh pass on the next tick.
    ("while (proc_status != 0 && field_0x26 == 0) {",
     """unsigned crSteps = 0;
    while (proc_status != 0 && field_0x26 == 0) {
        if (++crSteps > 4096 || !cr_flow_valid(mFlow_p,mNodeIdx)) {
            setNodeIndex(0xffff,i_talkPartners);
            return 0;
        }"""),
    ("while ((nodeIdx != 0xFFFF && !var_r27) && !var_r25) {",
     """unsigned crSteps = 0;
    while ((nodeIdx != 0xFFFF && !var_r27) && !var_r25) {
        if (++crSteps > 4096 || !cr_flow_valid(mFlow_p,nodeIdx)) break;"""),
    ("JUT_ASSERT(1323, FALSE);","setNodeIndex(0xffff,i_talkPartners);"),
    ("JUT_ASSERT(362, FALSE);","var_r25 = TRUE;"),
    ("if (i_nodeIdx == 0xFFFF) {",
     """if (!cr_flow_valid(mFlow_p,i_nodeIdx)) i_nodeIdx = 0xffff;
    if (i_nodeIdx == 0xFFFF) {"""),
    ("JUT_ASSERT(1051, 0xFFFF != aNextNodeIndex);",
     """if (!cr_flow_valid(mFlow_p,aNextNodeIndex)) {
                setNodeIndex(0xffff,i_talkPartners);
                return 0;
            }"""),
    ("JUT_ASSERT(1077, FALSE);","setNodeIndex(0xffff,i_talkPartners);"),
    # A vanished message actor must not be dereferenced during a retry.
    ("JUT_ASSERT(806, NULL != aMsg_p);","if (!aMsg_p) mMsg = fpcM_ERROR_PROCESS_ID_e;"),
    *[(f"JUT_ASSERT({line}, NULL != aMsg_p);",
       "if (!aMsg_p) { mMsg=fpcM_ERROR_PROCESS_ID_e; setNodeIndex(0xffff,NULL); return 0; }")
      for line in (944,1007)],
    *[(f"JUT_ASSERT({line}, NULL != aMsg_p);","if (!aMsg_p) return 0xffff;")
      for line in (1668,2751,2789)],
    ("JUT_ASSERT(742, NULL != aMsgRes_p);","if (!aMsgRes_p) return NULL;"),
    ("JUT_ASSERT(777, NULL != mLabelInfo_p);","if (!mLabelInfo_p) return 0xffff;"),
    *[(f"JUT_ASSERT({line}, NULL != mFlow_p);",
       "if (!mFlow_p) { setNodeIndex(0xffff,i_talkPartners); return; }")
      for line in (121,680)],
    *[(f"JUT_ASSERT({line}, NULL != mLabelInfo_p);",
       "if (!mLabelInfo_p) { setNodeIndex(0xffff,i_talkPartners); return; }")
      for line in (125,684)],
    ("var_r29 = param_2;",
     """if (!inf_p || param_2->msg_index >= inf_p[4] || i_flowNode_p->msg_index >= inf_p[4]) {
        setNodeIndex(0xffff,NULL);
        return 0;
    }
    var_r29 = param_2;"""),
    ('inf_p = (u16*)getMsgDataBlock("INF1");\n    msg_no =',
     '''inf_p = (u16*)getMsgDataBlock("INF1");
    if (!inf_p || var_r29->msg_index >= inf_p[4]) {
        setNodeIndex(0xffff,NULL);
        return 0;
    }
    msg_no ='''),
    ("u16 query_ret = (this->*mQueryList[branch_node->query_idx])",
     """if (var_r25) break;
            u16 query_ret = branch_node->query_idx>=53 ?
                cr_flow_query(branch_node->query_idx,branch_node->param,branch_node->field_0x1) :
                (this->*mQueryList[branch_node->query_idx])"""),
    ("u16 spE = branch_node->next_node_idx + query_ret;","unsigned spE = unsigned(branch_node->next_node_idx) + query_ret;"),
    ("nodeIdx = mFlowIdxTBL[spE];","nodeIdx = cr_flow_edge(mFlow_p,mFlowIdxTBL,spE);"),
    ("nodeIdx = mFlowIdxTBL[event_node->next_node_idx];",
     "nodeIdx = cr_flow_edge(mFlow_p,mFlowIdxTBL,event_node->next_node_idx);"),
    ("u16 proc_status = (this->*mQueryList[node->query_idx])",
     """u16 proc_status = node->query_idx>=53 ?
        cr_flow_query(node->query_idx,node->param,node->field_0x1) :
        (this->*mQueryList[node->query_idx])"""),
    ("u16 var_r28 = node->next_node_idx + proc_status;","unsigned var_r28 = unsigned(node->next_node_idx) + proc_status;"),
    ("setNodeIndex(mFlowIdxTBL[var_r28], i_talkPartners);",
     "setNodeIndex(cr_flow_edge(mFlow_p,mFlowIdxTBL,var_r28), i_talkPartners);"),
    ("int proc_status = (this->*mEventList[node->event_idx])",
     """int proc_status = node->event_idx>=43 ? cr_flow_event(node->event_idx,node->params) :
        (this->*mEventList[node->event_idx])"""),
    *[(anchor+"\n        setNodeIndex(mFlowIdxTBL[node->next_node_idx], i_talkPartners);",
       anchor+"\n        setNodeIndex(cr_flow_edge(mFlow_p,mFlowIdxTBL,node->next_node_idx), i_talkPartners);")
      for anchor in ("getParam(&mEventId, &field_0x30, node->params);","default:")],
    ("mesg_flow_node* var_r26 = &mFlowNodeTBL[flowNode_p->next_node_idx].message;",
     """if (field_0x26) return 1;
            mesg_flow_node* var_r26 = &mFlowNodeTBL[flowNode_p->next_node_idx].message;""")
])
