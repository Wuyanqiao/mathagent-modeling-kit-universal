"""Read-only language suggestions. Rules protect subject terms in the same clause."""
from __future__ import annotations

import re

# A diagnostic asks the author for the intended mathematical object, never edits a sentence.
SUGGEST = {
    "口径": "指出指标定义、样本范围、分母和时间窗，必要时列出单位。",
    "核验": "说明检验的对象与数值依据，如守恒误差、残差或约束余量。",
    "复算": "说明独立求解方法及两次结果的差异。",
    "对账": "说明比较的总量、误差及容许范围。",
    "一致性检验": "写明所检验的性质及统计量，如量纲、守恒误差、拟合偏差或求解精度。",
    "账本": "指明所列参数、方案或实验记录。",
    "台账": "注明表中所列参数及其来源，或列出各次实验的条件和结果。",
    "回执": "注明实测条件、有效试验次数和结果。",
    "兜底": "给出缺省假设、启动条件及其对结论的影响。",
    "回填": "说明插补所用数据和估计规则，区分观测与估计。",
    "打通": "说明前一模型的输出如何改变后一模型的输入。",
    "链路": "解释变量之间的传递机制或依赖关系。",
    "闭环": "给出反馈量、更新方程和停止条件。",
    "流水线": "按实际计算顺序说明数学步骤。",
    "门禁": "说明判据、阈值及未满足的条件。",
    "实验账簿": "直接比较各次实验的条件、样本量与误差。",
    "execution ledger": "Report the samples, estimator, error and comparison condition.",
    "fallback mechanism": "Specify the triggering condition and the alternative estimator.",
    "audit trail": "Identify the measured quantity, source and uncertainty.",
    "pipeline passed": "Report the relevant residuals and bounds.",
}
SAFE = {
    "一致性检验": r"(?:层次分析(?:法)?|AHP|判断矩阵|成对比较矩阵|Kendall(?:'s)?|肯德尔|一致性比例|协调系数|"
                 r"\b(?:CR|CI)\s*[=<＞＜]|评分者间|观察者间|组内相关系数|Kappa|卡帕|测量者间|重测信度)",
    "闭环": r"闭环(?:控制|系统|反馈|传递|增益|极点|稳定|辨识|调节|响应|带宽|物流|供应链|回收|跟踪)|"
           r"开环[^，。；\n]{0,8}闭环|(?:反馈|控制|供应链|物流)闭环",
    "链路": r"(?:通信|无线|有线|传输|光纤?|卫星|数据|上行|下行|物理|逻辑|网络|信号|路由|光学|量子)链路|"
           r"链路(?:预算|层|质量|容量|状态|损耗|增益|聚合|余量|预测|可靠性)",
    "口径": r"(?:大|小|等效|天线|望远镜|光学|管道|管路|管|入瞳|镜头|主镜|有效|孔|雷达|合成孔|炮弹|火炮)口径|"
           r"口径(?:为|约|达|=)?\s*\d+(?:\.\d+)?\s*(?:毫?米|厘米|mm|cm|m\b)",
    "流水线": r"(?:CPU|指令|处理器|超标量|装配|生产|图形|并行|加工|工厂|车间)\s*流水线|"
             r"流水线(?:级|并行|处理器|作业|冒险|停顿|技术|调度|节拍|工位)",
    "台账": r"(?:管理|设备|资产|安全|环境|排污|物资|财务|行政)台账",
    "账本": r"(?:分布式|交易|会计|区块链|财务)账本",
    "复算": r"(?:费用|成本|造价|距离|收益|残差|目标(?:函数)?值|工程量|总量|独立|手工|逐项)复算(?:一致|结果|误差|差异|值|偏差|所得|得出)",
    "回填": r"(?:土方|矿井|采空区|基坑|混凝土|沟槽)回填|回填(?:土|区|料|层|工程|量|密度)",
    "回执": r"(?:通信|消息|交易|电子|签收|数据包)回执|回执(?:率|包|丢失|时延)",
    "核验": r"(?:人脸|生物特征|身份|票证|证件)核验",
    "对账": r"(?:银行|会计|支付|跨行|财务)对账",
    "打通": r"打通(?:隧道|道路|巷道|航道)",
    "门禁": r"门禁(?:系统|设备|记录|卡|数据|传感器|事件|识别|控制)",
    "兜底": r"(?:民生|社会保障|政策|保障性|社会救助)兜底|兜底(?:保障|补贴|救助)",
    "audit trail": r"(?:financial|clinical|banking|transaction)\s+audit trail",
}
_TERMS = re.compile("|".join(map(re.escape, sorted(SUGGEST,key=len,reverse=True))),re.I)
_COMMANDS = re.compile(r"\\(?:label|cite\w*|url|ref|eqref|includegraphics|bibliography|pageref)(?:\[[^]]*\])?\{[^}]*\}|"
                       r"\\verb(\W).*?\1|\x60[^\x60]*\x60")


def review(line, previous=""):
    text = _COMMANDS.sub(" ",line)
    result = {}
    for clause in re.split(r"[。；；;！!？?\n]|\.(?=\s)",text):
        for match in _TERMS.finditer(clause):
            word = match[0].casefold()
            if word in SAFE:
                left = max(0,match.start()-48)
                local = clause[left:match.end()+40]
                if word == "一致性检验":
                    if re.search(SAFE[word],local,re.I):
                        continue
                    if (not line[:match.start()].strip() or len(line[:match.start()]) < 20) and re.search(
                            SAFE[word], previous[-60:], re.I) and not re.search("开发|返修|交付|代码|报表",clause):
                        continue
                elif any(m.start() <= match.start() and m.end() >= match.end()
                         for m in re.finditer(SAFE[word],clause,re.I)):
                    continue
            result[word] = result.get(word,0)+1
    return [{"term":term,"count":count,"suggestion":SUGGEST[term]} for term,count in result.items()]
