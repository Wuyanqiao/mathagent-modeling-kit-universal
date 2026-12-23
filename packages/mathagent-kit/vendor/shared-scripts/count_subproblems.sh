#!/usr/bin/env bash
# count_subproblems.sh —— 统一的"子问题数量"计数器（单一权威口径）
#
# 背景：赛题有几个子问题(Q1/Q2/...)是贯穿 建模→编程→论文 全链的核心契约。
# 历史 bug：comp-modeling / comp-code / comp-paper-zh 各自用不同正则数，口径漂移：
#   - 有的按"标题行"数(准)、有的按"全文出现次数"数(虚高) → 两个口径比大小恒误报
#   - 有的正则漏了阿拉伯数字("问题1"数不出来) → 漏问不告警
# 统一口径：只数"顶层标题行"里的子问题声明，同时支持 中文数字 / 阿拉伯数字 / Problem N。
#
# 用法：
#   bash _utils/count_subproblems.sh <file.md>
# 输出：一个整数（该文件里声明的子问题数，去重后）。文件不存在则输出 0。
#   bash _utils/count_subproblems.sh --ids <file.md>
# 输出：标题里出现的问题编号，按数值从小到大、空格分隔（如 "1 3"）；文件不存在或一个都没有则输出空行。
#   用户只做其中几问（CLAUDE.md 有 <!-- MH_PROBLEM_SCOPE=1,3 -->）时，各步按范围编号逐个核对，不比个数。
#
# 判定规则（一行命中一个子问题，按编号去重）：
#   ^## 问题一 / ^### 问题二 / ^## 问题1 / ^## Problem 1 / ^## Question 3 等
#   —— 必须是 Markdown 标题行(以 # 开头)，避免正文里"针对问题一……"被误计。

mode=count
if [ "$1" = "--ids" ]; then
    mode=ids
    shift
fi
f="$1"
if [ -z "$f" ] || [ ! -f "$f" ]; then
    if [ "$mode" = ids ]; then echo ""; else echo 0; fi
    exit 0
fi

# ⛔ 强制 UTF-8 locale：很多运行环境 LANG 为空，grep/sed 会按单字节处理 UTF-8 中文，
# 导致"问题一/问题二/问题三"的中文数字被截成相同字节前缀而误判去重。设 UTF-8 后按字符处理。
export LC_ALL=C.UTF-8 2>/dev/null || true
export LANG=C.UTF-8 2>/dev/null || true

# 判定规则：只看 Markdown 标题行(以 # 开头)里声明的子问题，避免正文"针对问题一…"被误计。
# 不用"中文数字字符类"(按字节易错)，改为匹配「标题行中出现 问题/Problem/Question + 紧跟的编号」，
# 用「整个标题行去重」来数唯一子问题数——同一子问题即使拆成多个小节标题也只算一次。
#
# 具体：抓取形如  ^##[#] ... 问题<编号>  的标题行，提取到"问题X"这个 token 后去重计数。
# - 中文："问题" 后跟任意一个中文数字或阿拉伯数字
# - 英文：Problem / Question 后跟数字
# ⛔ 编号按数值去重：旧版按原字面去重，「问题一」与「问题1」混用时一题算两题；
#    「第一问」「任务一」「Q1」「Task 1」这类标题又完全数不到（计 0 → 下游覆盖核对整段跳过）。
count=$(awk -v mode="$mode" '
    function cn2num(s,    i, c, n, total, tens, has_ten) {
        if (s ~ /^[0-9]+$/) return s + 0
        total = 0; tens = 0; has_ten = 0
        n = length(s)
        for (i = 1; i <= n; i++) {
            c = substr(s, i, 1)
            if (c == "十") { tens = (total == 0 ? 1 : total); total = 0; has_ten = 1 }
            else if (c in D) { total = D[c] }
        }
        return has_ten ? tens * 10 + total : total
    }
    BEGIN {
        D["一"]=1; D["二"]=2; D["两"]=2; D["三"]=3; D["四"]=4; D["五"]=5
        D["六"]=6; D["七"]=7; D["八"]=8; D["九"]=9
    }
    # 只处理标题行(以一至六个 # 开头)
    /^#{1,6}[[:space:]]/ {
        line = $0
        low = tolower(line)
        num = ""
        if (match(line, /问题[一二两三四五六七八九十0-9]+/)) {
            num = substr(line, RSTART + 2, RLENGTH - 2)
        } else if (match(line, /第[一二两三四五六七八九十0-9]+问/)) {
            num = substr(line, RSTART + 1, RLENGTH - 2)
        } else if (match(line, /任务[一二两三四五六七八九十0-9]+/)) {
            num = substr(line, RSTART + 2, RLENGTH - 2)
        } else if (match(low, /(problem|question|task)[ ]*[0-9]+/)) {
            num = substr(low, RSTART, RLENGTH)
            gsub(/[^0-9]/, "", num)
        } else if (match(line, /(^|[^A-Za-z])Q[ ]*[0-9]+/)) {
            num = substr(line, RSTART, RLENGTH)
            gsub(/[^0-9]/, "", num)
        }
        if (num != "") {
            v = cn2num(num)
            if (v > 0) seen[v] = 1
        }
    }
    END {
        if (mode == "ids") {
            out = ""
            for (v = 1; v <= 99; v++) if (v in seen) out = out (out == "" ? "" : " ") v
            print out
        } else {
            print length(seen)
        }
    }
' "$f" 2>/dev/null)

if [ "$mode" = ids ]; then echo "$count"; else echo "${count:-0}"; fi
