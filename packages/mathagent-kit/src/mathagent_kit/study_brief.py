"""Questions to be answered by the researcher, separate from user preferences.

Never synthesize a law, prior, threshold or unobservable measurement to fill in
a questionnaire. Existing design fields cover three of the ten questions.
"""
from __future__ import annotations

QUESTIONS = {
    "object":"研究对象、决策者与系统边界是什么？",
    "states":"哪些量真的变化，哪些是决策或自由变量，随什么变化？",
    "observed":"哪些量可以直接读到？代理量与目标量有何差别？",
    "unknowns":"哪些参数要估计，什么数据能把它们区分开？",
    "laws":"哪一步来自定义或定律，变量通过什么数学关系相连？",
    "assumption":"剩下哪一步依赖经验假设？",
    "constraints":"哪条物理、逻辑、时间或资源条件不可破坏，如何复算？",
    "omissions":"忽略了什么？按量纲、尺度、误差界或题面限定给出理由。",
    "falsifier":"哪种可观察现象或反例最能推翻假设？",
    "adequacy":"以什么误差、可行性或逻辑条件判定已经足够，何时停止增加复杂度？",
}
MECHANISM = {
    "balance":"从控制体和储量推出收支关系。非守恒系统写明生成、损失或状态转移。",
    "constitutive":"用什么关系闭合通量、速率或个体响应？写明量纲、符号与适用条件。",
    "evolution":"把关系代回得到控制方程、更新律或稳态方程，核对未知数和方程数。",
    "conditions":"初始、边界、接口与观测条件如何给定？缺项如何影响唯一性？",
}
REUSED=frozenset(("observed","assumption","falsifier"))


def guide():
    return dict(questions=QUESTIONS,mechanism=MECHANISM,
                reuse=sorted(REUSED),location="MODEL_DESIGN.json → qN → reasoning",
                instructions="前三个复用字段沿用题号下的原字段。其余写入 reasoning。机理和动力学另在 reasoning.physics 中写四步。"
                             "固定量与无待估参数也要说明理由。先从题目和数据作答，只有外部要求不明才问用户。")


def required(answers, sub, row):
    plan=answers.get("subproblem_plans",{}).get(sub,{})
    return (bool(answers.get("model_depth")) or answers.get("model_preference")=="innovation"
            or plan.get("contribution")=="ablation" or "reasoning" in row)


def read(row):
    from .inquiry import _text
    record=row.get("reasoning")
    if not isinstance(record,dict):
        raise ValueError("先完成问题十问。把尚未回答的七项写入 reasoning，已有 observed、assumption、falsifier 沿用。")
    values={}
    for field,question in QUESTIONS.items():
        try:
            values[field]=_text(row if field in REUSED else record,field)
        except ValueError as e:
            raise ValueError(f"补全 {field}。{question}") from e
    if set(record)-((set(QUESTIONS)-REUSED)|{"physics"}):
        raise ValueError("请核对 reasoning 字段，避免为同一假设填写两个版本。")
    if len(set(values.values()))<len(QUESTIONS):
        raise ValueError("十问有逐字重复的回答，请分别说明实测、待估、约束和判据。")
    if row["paradigm"] in ("mechanism","dynamics") or "physics" in record:
        chain=record.get("physics",{})
        if not isinstance(chain,dict) or set(chain)!=set(MECHANISM):
            raise ValueError("机理推导要写明 reasoning.physics 的 balance、constitutive、evolution、conditions。")
        physical={key:_text(chain,key) for key in MECHANISM}
        if len(set(physical.values()))!=len(MECHANISM):
            raise ValueError("分别说明收支、闭合、演化和初边值条件。")
        values["physics"]=physical
    return values
