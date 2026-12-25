"""Browser tests for the Ryanzzy cost library website (ryantey2003).

Run from the repository root:  python3 -m unittest discover -s tests -v
Needs:  pip3 install cryptography playwright  &&  python3 -m playwright install chromium

The tests build their own encrypted test data with a test password in a temporary folder; they never read the real data/.
"""
import base64
import functools
import gzip
import hashlib
import http.server
import json
import os
import re
import shutil
import tempfile
import threading
import unittest
import urllib.parse
import zipfile

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT2003 = "ryantey2003"
PASSWORD = "test-Password-2026"
GUEST, GUEST_NAME = "tst2-abcd-efgh-jkmn", "测试访客"
DAYS = ["2026-12-%02d" % d for d in (1, 2, 3, 4, 7, 8, 9, 10, 11, 14, 15, 16)]


def bom_product():
    """A bill of materials (invented numbers): 1,000 Wh a set, one item that follows SMM, two with a price of their own."""
    u, dp = "元/Wh 不含税", lambda *x: [["储能!" + i, 1] for i in x] + [["储能!GAP", -1]]
    ed = lambda k, f, x0, yv, ids, **more: dict({"k": "储能!" + k, "f": f, "x0": x0, "e": 1, "yv": yv, "m": "储能!" + ids[0], "dp": dp(*ids), "d": "2026-12-11"}, **more)
    kp = lambda n, v, i, **more: dict({"n": n, "v": v, "u": u, "d": "2026-12-11", "id": "储能!" + i, "c5": -0.01, "c5d": "2026-12-04"}, **more)
    box, cab = ["C2", "G1", "DC"], ["C3", "G2", "DC", "S1"]
    rows = [{"g": "电池", "n": "电池合计", "c": 0.6, "d": -0.01, "b": 1, "id": "储能!G1"},
            {"g": "电池", "n": "测试电芯", "p": 0.5, "q": 1000, "qu": "Wh", "c": 0.5, "d": -0.01, "a": 1, "id": "储能!C1", "pid": "储能!PP1", "s": "SMM 测试电芯价 ÷ 1.13", "sT": "SMM 测试电芯价；原表 0.6 × 1.13 元/Wh"},
            {"g": "电池", "n": "价格系数（测试）", "c": 1, "k": 1, "ed": ed("K1", "c", 1, 0.5, ["C1", "G1", "DC"], lim=[0.1, 10], px=["储能!PP1", 0.5])},
            {"g": "电池", "n": "测试箱体", "p": 50, "q": 2, "qu": "件", "c": 0.1, "d": 0, "a": 0, "id": "储能!C2", "ed": ed("Q2", "q", 2, 0.1, box), "ep": ed("P2", "p", 50, 0.1, box)},
            {"g": "舱体", "n": "舱体合计", "c": 0.0002, "d": 0, "b": 1, "id": "储能!G2"},
            {"g": "舱体", "n": "其中：测试小计（1 项）", "c": 0.0002, "d": 0, "k": 1, "m": 1, "id": "储能!S1"},
            {"g": "舱体", "n": "测试标签", "p": 0.2, "q": 1, "qu": "套", "c": 0.0002, "d": 0, "a": 0, "id": "储能!C3", "ed": ed("Q3", "q", 1, 0.0002, cab), "ep": ed("P3", "p", 0.2, 0.0002, cab)},
            {"g": "汇总", "n": "直流侧总成本（设备材料）", "c": 0.6002, "d": -0.01, "b": 1, "id": "储能!DC"},
            {"g": "汇总", "n": "折含税（× 1.13）", "nT": "折不含税（÷ 1.13）", "c": 0.678226, "k": 1, "aid": "储能!DC", "am": 1.13}]
    first = [{"g": "电池", "n": "电池合计", "c": 0.7, "b": 1}, {"g": "电池", "n": "测试电芯", "p": 0.6, "q": 1000, "qu": "Wh", "c": 0.6, "a": 1, "s": "测试规格"},
             {"g": "汇总", "n": "直流侧总成本（设备材料）", "c": 0.7, "b": 1}]
    head = {"ph": "单价（元）", "qh": "数量", "m": 1000, "mh": "每套（元）"}
    return {"k": "bom", "n": "测试直流舱", "unit": u, "vat": 1.13, "src": "模型", "tree": "#/k/test-ex/cell", "treeT": "#/k/test/cell", "blocks": [
        {"t": "kpi", "items": [kp("直流侧总成本（设备材料）", 0.6002, "DC", tax=1.13), {"n": "SMM 价格（测试直流舱）", "v": 0.6005, "u": u, "d": "2026-12-11", "tax": 1.13}, kp("价格 − 设备材料成本", 0.0003, "GAP", np=1)]},
        {"t": "line", "n": "成本和价格（测试）", "u": u, "f": "周", "s": [{"n": "直流侧总成本", "p": [["2026-12-04", 0.6102], ["2026-12-11", 0.6002]]},
                                                                            {"n": "测试价（折不含税）", "nT": "测试价（含税）", "p": [["2026-12-04", 0.62], ["2026-12-11", 0.6005]]}], "note": "说明：不含税。", "noteT": "说明：含税。"},
        {"t": "break", "n": "成本拆分（测试，2026-12-11）", "u": u, "bars": 1, "dl": "较 2026-12-04", "tabs": [
            dict({"n": "最新（测试）", "rows": rows, "fold": "t"}, **head), dict({"n": "原表（测试）", "nT": "原表（测试，× 1.13）", "rows": first, "fold": "t0", "plain": 1, "sh": "规格"}, **head)]}]}


def cell_product():
    """A cell (invented numbers): usage ÷ utilisation × price, one material that follows SMM, one typed price, one cost of the factory."""
    u, a = "元/Wh 不含税", lambda i: "储能!" + i
    dp = lambda i, g, cash=1: [[a(i), 1], [a(g), 1], [a("CELL"), 1], [a("CELLGAP"), -1]] + ([[a("CELLCASH"), 1]] if cash else [])
    ed = lambda k, f, x0, yv, i, g, e=1, cash=1, **more: dict({"k": a(k), "f": f, "x0": x0, "e": e, "yv": yv, "m": a(i), "dp": dp(i, g, cash), "d": "2026-12-11"}, **more)
    kp = lambda n, v, i: {"n": n, "v": v, "u": u, "d": "2026-12-11", "id": a(i), "tax": 1.13}
    rows = [{"g": "正极", "n": "正极合计", "c": 0.12, "d": 0, "b": 1, "id": a("H1")},
            {"g": "正极", "n": "测试正极", "p": 40000, "pu": "/t", "q": 2000, "qu": "t/GWh", "c": 0.1, "d": 0, "a": 1, "id": a("MC1"), "s": "SMM 测试价", "ed": ed("M1", "q", 2000, 0.1, "MC1", "H1")},
            {"g": "正极", "n": "测试正极利用率", "q": 80, "qu": "%", "k": 1, "ed": ed("U1", "q", 80, 0.1, "MC1", "H1", -1, lim=[50, 100])},
            {"g": "正极", "n": "测试导电剂", "p": 100000, "pu": "/t", "q": 200, "qu": "t/GWh", "c": 0.02, "d": 0, "a": 0, "id": a("MC8"), "s": "来源甲", "ed": ed("M8", "q", 200, 0.02, "MC8", "H1"), "ep": ed("N8", "p", 100000, 0.02, "MC8", "H1")},
            {"g": "制造费用", "n": "制造费用合计", "c": 0.04, "d": 0, "b": 1, "id": a("H2")},
            {"g": "制造费用", "n": "折旧", "p": 0.04, "pu": "/Wh", "c": 0.04, "d": 0, "a": 0, "id": a("MC15"), "s": "来源甲", "ep": ed("N15", "p", 0.04, 0.04, "MC15", "H2", cash=0)},
            {"g": "汇总", "n": "完全成本", "c": 0.16, "d": 0, "b": 1, "id": a("CELL")}, {"g": "汇总", "n": "现金成本", "c": 0.12, "d": 0, "b": 1, "id": a("CELLCASH")}]
    said = [{"g": "正极", "n": "正极合计", "c": 0.11, "b": 1}, {"g": "正极", "n": "测试正极", "p": 44000, "pu": "/t", "q": 2000, "qu": "t/GWh", "c": 0.11, "s": "测试原话"}, {"g": "正极", "n": "测试正极利用率", "q": 80, "qu": "%", "k": 1},
            {"g": "汇总", "n": "完全成本（逐项相加）", "c": 0.11, "b": 1}, {"g": "汇总", "n": "口头估的总数", "c": 0.1, "k": 1, "s": "测试原话二"}]
    head = {"ph": "单价（元）", "pct": 1, "open": 1}
    return {"k": "cell", "n": "测试大电芯", "unit": u, "vat": 1.13, "src": "模型", "blocks": [
        {"t": "kpi", "items": [kp("完全成本", 0.16, "CELL"), kp("现金成本", 0.12, "CELLCASH"), {"n": "SMM 价格（测试电芯）", "v": 0.15, "u": u, "d": "2026-12-11", "tax": 1.13}, dict(kp("利润（价格 − 成本）", -0.01, "CELLGAP"), tax=None)]},
        {"t": "line", "n": "成本和价格（测试）", "u": u, "f": "日", "s": [{"n": "完全成本", "p": [["2026-12-04", 0.17], ["2026-12-11", 0.16]]}, {"n": "SMM 价格（测试电芯）", "p": [["2026-12-04", 0.15], ["2026-12-11", 0.15]]}]},
        {"t": "break", "n": "成本拆分（测试电芯，2026-12-11）", "u": u, "bars": 1, "dl": "较 2026-12-04", "tabs": [
            dict({"n": "最新（测试）", "rows": rows, "fold": "c"}, **head), dict({"n": "另一种价格（测试）", "rows": said, "fold": "c0", "plain": 1, "sh": "说明"}, **head)]}]}


BOM_PRODUCT = bom_product()
CELL_PRODUCT = cell_product()
BOM2 = dict(BOM_PRODUCT, k="bom2", n="测试整套系统", vat=None, unit="元/Wh", blocks=[{"t": "kpi", "items": [{"n": "完全成本", "v": 0.7, "u": "元/Wh", "d": "2026-12-11"},
    {"n": "其中直流侧", "v": 0.5, "u": "元/Wh", "d": "2026-12-11", "sub": {"n": "其中电芯", "v": 0.35, "id": "储能!C1"}}]},
                                                                             {"t": "break", "n": "成本拆分（测试）", "u": "元/Wh", "bars": 1, "tabs": [{"n": "测试", "m": 1000, "mh": "每套（元）", "rows": [{"n": "直流舱合计", "c": 0.7, "b": 1, "s": "明细和修改在「直流舱」页", "to": "#/p/system/bom"}, {"g": "汇总", "n": "完全成本", "c": 0.7, "b": 1}]}]}])
DOC = {
    "generator": RT2003 + "-cost-library", "updated": "2026-12-16", "model": "光伏成本模型", "applied": {"工作表6!E35": "2026-12-23T03:00:00.000Z"},
    "sites": {"research": "https://ryanzy21.github.io/ryanzzy-research/", "trade": "https://ryanzy21.github.io/ryanzzy-trade/", "cost": "https://ryanzy21.github.io/ryanzzy-cost/"},
    "products": [{"id": "module", "zh": "组件", "node": "pv:module", "chain": "pv", "hs": ["854143"], "fin": [], "x": "module"},
                 {"id": "silicon", "zh": "工业硅", "node": "pv:silicon", "chain": "pv", "hs": [], "fin": [], "x": "silicon"},
                 {"id": "inverter", "zh": "逆变器", "node": "pv:bos", "chain": "pv", "hs": ["850440"], "fin": ["逆变器"], "x": "inverter"},
                 {"id": "system", "zh": "储能系统", "node": "ess:system", "chain": "ess", "hs": [], "fin": [], "x": "", "trade": False}],
    "inputs": [{"col": "B", "code": "SMM-T-1", "n": "测试多晶硅指数", "u": "元/千克", "last": {"d": "2026-12-16", "v": 35.6}, "smm": "2026-12-16", "p": [[d, 35 + i * 0.05] for i, d in enumerate(DAYS)]},
               {"col": "C", "code": "SMM-T-2", "n": "测试银浆", "u": "元/千克", "last": {"d": "2026-12-16", "v": 9800}, "smm": "2026-12-14", "held": ["2026-12-15", "2026-12-16"], "p": [[d, 9800] for d in DAYS]},
               {"code": "SMM-T-3", "n": "测试周价", "u": "元/Wh", "last": {"d": "2026-12-11", "v": 0.34}, "smm": "2026-12-11", "p": [["2026-11-%02d" % d, 0.4] for d in (6, 13, 20, 27)] + [["2026-12-04", 0.35], ["2026-12-11", 0.34]]}],
    "segments": [
        {"k": "silicon", "n": "工业硅", "chain": "pv", "node": "pv:silicon", "products": [
            {"k": "553", "n": "553# 工业硅成本（测试）", "unit": "元/吨", "src": "SMM", "lead": "测试：月度成本。",
             "blocks": [{"t": "kpi", "items": [{"n": "全国平均成本", "v": 9355.7, "u": "元/吨", "d": "2026-10", "c5": -0.4, "c5d": "2026-09"}]},
                        {"t": "line", "n": "553# 平均成本（测试）", "u": "元/吨", "f": "月", "s": [{"n": "全国", "p": [["2026-08", 9400], ["2026-09", 9356.1], ["2026-10", 9355.7]]}]}]}]},
        {"k": "wafer", "n": "硅片", "chain": "pv", "node": "pv:wafer", "products": [
            {"k": "n-183", "n": "N型 183 硅片（测试）", "unit": "元/片", "src": "模型", "lead": "测试",
             "blocks": [{"t": "kpi", "items": [{"n": "完全成本", "v": 0.977, "u": "元/片", "d": "2026-12-16", "smm": {"v": 0.99, "d": "2026-12-16", "diff": -0.013}}, {"n": "现金成本", "v": 0.769, "u": "元/片", "d": "2026-12-16"}]},
                        {"t": "line", "n": "完全成本与售价（183，元/片）", "u": "元/片", "f": "日", "s": [{"n": "完全成本", "p": [[d, 0.98 - i * 0.001] for i, d in enumerate(DAYS)]}, {"n": "SMM 售价（不含税）", "p": [[d, 0.72] for d in DAYS]}, {"n": "现金成本", "p": [[d, 0.77] for d in DAYS]}]},
                        {"t": "line", "n": "利润率", "u": "%", "f": "日", "s": [{"n": "利润率", "p": [[d, -26 + i] for i, d in enumerate(DAYS)]}]},
                        {"t": "break", "n": "成本拆分（非一体化 183，2026-12-16）", "u": "元/片", "bars": 1, "tabs": [{"n": "硅片表", "rows": [
                            {"g": "方棒环节非硅成本", "n": "方棒环节合计", "c": 0.37, "b": 1}, {"g": "方棒环节非硅成本", "n": "电力", "p": "0.33", "q": 0.274, "c": 0.09, "a": 0},
                            {"g": "", "n": "单片用量（g/片）", "c": 20, "k": 1, "a": 0, "id": "参数!E39", "ed": {"k": "参数!E39", "f": "c", "x0": 20, "e": 1, "yv": 1, "dp": [["硅片!AU9", 0.5], ["硅片!F9", 0.5]], "d": "2026-12-16"}},
                            {"g": "", "n": "投料", "c": 0.5, "a": 1, "ids": ["硅片!AU9", "参数!E48"]},
                            {"g": "汇总", "n": "完全成本", "c": 0.977, "b": 1, "id": "硅片!F9"}, {"g": "汇总", "n": "现金成本", "c": 0.769, "b": 1},
                            {"g": "汇总", "n": "完全成本（含税）", "c": 1.104, "b": 1, "aid": "硅片!F9", "am": 1.13}]}]},
                        {"t": "kpi", "n": "日度模型（TOPCon 183 硅片，元/W）", "items": [{"n": "总成本", "v": 0.1307, "u": "元/W", "d": "2026-12-16", "smm": {"v": 0.1305, "d": "2026-12-15", "diff": 0.0002}}, {"n": "现金成本", "v": 0.1027, "u": "元/W", "d": "2026-12-16"}, {"n": "SMM 价格", "v": 0.1006, "u": "元/W", "d": "2026-12-16"}, {"n": "利润", "v": -0.0301, "u": "元/W", "d": "2026-12-16"}]},
                        {"t": "line", "n": "TOPCon 183 硅片：总成本与 SMM 价格（日度模型）", "u": "元/W", "f": "日", "s": [{"n": "总成本", "p": [[d, 0.13] for d in DAYS]}, {"n": "SMM 价格", "p": [[d, 0.1] for d in DAYS]}]},
                        {"t": "line", "n": "TOPCon 183 硅片：利润（价格 − 总成本）", "u": "元/W", "f": "日", "s": [{"n": "利润", "p": [[d, -0.03] for d in DAYS]}]},
                        {"t": "break", "n": "成本拆分（TOPCon 183 硅片，2026-12-16）", "u": "元/W", "bars": 1, "tabs": [{"n": "日度模型", "rows": [{"n": "硅料成本", "c": 0.05, "a": 1}, {"n": "硅片总成本", "c": 0.1307, "b": 1}]}]}]},
            {"k": "n-210", "n": "N型 210 硅片（测试）", "unit": "元/W", "src": "模型", "lead": "测试：两条线。",
             "blocks": [{"t": "kpi", "items": [{"n": "总成本", "v": 0.14, "u": "元/W", "d": "2026-12-16"}]},
                        {"t": "line", "n": "测试 210 硅片：和 SMM 发布的成本比（日度模型）", "u": "元/W", "f": "日", "s": [
                            {"n": "我们的模型", "p": [["2026-12-14", 0.16], ["2026-12-15", 0.15], ["2026-12-16", 0.14]]}, {"n": "SMM 发布", "p": [["2026-12-15", 0.16], ["2026-12-16", 0.15]]}]}]}]},
        {"k": "cell", "n": "电池片", "chain": "pv", "node": "pv:cell", "products": [
            {"k": "bc", "n": "BC 电池片（测试）", "unit": "元/W", "src": "模型", "blocks": [{"t": "break", "n": "结构表 · BC 电池片段（本周价格）", "u": "元/W", "tabs": [{"n": "测试", "rows": [
                {"g": "测试硅片", "n": "硅片成本（元/W）", "c": 0.11, "b": 1}, {"g": "测试电池片", "n": "非硅成本（元/W）", "c": 0.2, "b": 1}, {"g": "测试电池片", "n": "测试试剂", "p": "0.5", "q": 0.4, "c": 0.2, "a": 0},
                {"g": "测试电池片", "n": "制造成本（元/W）", "c": 0.31, "b": 1, "id": "工作表6!M20"}]}]}]}]},
        {"k": "module", "n": "组件", "chain": "pv", "node": "pv:module", "products": [
            {"k": "topcon-183", "n": "TOPCon 183 组件（测试）", "unit": "元/W", "src": "模型", "lead": "测试：周度成本指数和日度模型。", "tree": "#/k/183/module",
             "blocks": [{"t": "kpi", "items": [{"n": "一体化（上周）", "v": 0.699, "u": "元/W", "d": "2026-12-11", "c5": -0.006, "c5d": "2026-12-04", "smm": {"v": 0.712, "d": "2026-12-11", "diff": -0.013}},
                                               {"n": "一体化（本周估算）", "v": 0.6881, "u": "元/W", "d": "2026-12-16", "live": 1, "id": "工作表10!N3", "cash": 0.6237}], "note": "测试说明"},
                        {"t": "line", "n": "总成本与价格（测试）", "u": "元/W", "f": "日", "s": [{"n": "总成本", "p": [[d, 0.63 - i * 0.001] for i, d in enumerate(DAYS)]},
                                                                                       {"n": "SMM 价格", "p": [[d, 0.6945] for d in DAYS]}]},
                        {"t": "break", "n": "结构表（测试）", "u": "元/W", "tabs": [
                            {"n": "一体化（测试）", "rows": [{"g": "N型183组件", "n": "铝边框（元/W）", "p": "22176.7", "q": 0.0039, "c": 0.0865, "a": 1, "s": "SMM 光伏边框", "id": "工作表9!F48",
                                                          "ed": {"k": "工作表9!E48", "f": "q", "x0": 0.0039, "e": 1, "yv": 0.0865, "dp": [["工作表9!F48", 1.0], ["工作表9!F59", 1.0], ["工作表10!N3", 1.0]]}},
                                                         {"g": "BC电池片", "n": "主栅银（元/W）", "p": "10596.4", "q": 30, "c": 0.0264, "a": 0, "id": "工作表6!F34",
                                                          "ed": {"k": "工作表6!E34", "f": "q", "x0": 30, "e": 1, "yv": 0.0264, "dp": [["工作表6!F34", 1.0]]}},
                                                         {"g": "BC电池片", "n": "副栅银（元/W）", "p": "9293.5", "q": 70, "c": 0.0496, "a": 0, "id": "工作表6!F35",
                                                          "ed": {"k": "工作表6!E35", "f": "q", "x0": 70, "e": 1, "yv": 0.0496, "dp": [["工作表6!F35", 1.0]]}},
                                                         {"g": "N型183组件", "n": "焊带（元/W）", "p": "100.07", "q": 0.00000123, "c": 0.033, "a": 0, "s": "调研"},
                                                         {"g": "N型183组件", "n": "单价（含税，元/W）", "c": 0.2615, "k": 1},
                                                         {"g": "N型183组件", "n": "组件完全成本（元/W）", "c": 0.69, "b": 1, "id": "工作表9!F59"},
                                                         {"g": "N型183组件", "n": "组件现金成本（元/W）", "c": 0.62, "b": 1, "aid": "工作表9!F59"}]},
                            {"n": "专业化（测试）", "rows": [{"g": "N型182组件", "n": "接线盒专业化测试", "c": 0.03, "a": 0}]}]},
                        {"t": "break", "n": "成本拆分（测试）", "u": "元/W", "bars": 1, "dl": "较 2026-12-15", "wl": "较 2026-12-09", "tabs": [{"n": "日度模型", "rows": [
                            {"n": "电池片", "p": "0.264", "pu": "元/W", "c": 0.26, "a": 1, "d": 0.002, "w": -0.01}, {"n": "人工", "c": 0.02, "a": 0, "d": 0.0, "w": 0.0}, {"n": "银浆", "p": "9800", "pu": "元/千克", "c": 0.08, "a": 1, "d": -0.001, "w": 0.003}, {"n": "总成本", "c": 0.36, "b": 1, "d": 0.001, "w": -0.007}]}]},
                        {"t": "table", "n": "本周编辑栏用的价格（测试）", "cols": ["价格", "本周", "上周", "变化", "来源"], "chg": [3],
                         "rows": [["测试硅料", 35.6, 35.95, -0.35, "SMM"], ["测试电价", 0.4, 0.4, 0.0, "手填"], ["测试银浆", 9809, 9500, 309, "SMM"]]},
                        {"t": "fall", "n": "从硅料到组件售价（测试）", "u": "元/W", "steps": [{"n": "硅料", "v": 0.053}, {"n": "硅片利润", "v": -0.031}, {"n": "组件材料与加工", "v": 0.67}], "total": {"n": "组件价格", "v": 0.6945}},
                        {"t": "table", "n": "各公司毛利率（测试）", "cols": ["公司", "代码", "毛利率 %"], "rows": [["测试组件A", "999001", 8.0], ["测试组件B", "999002", -12.34]], "link": {"col": 0, "code": 1}},
                        {"t": "table", "n": "分企业产能（测试）", "cols": ["企业", "产能（MWh/月）"], "rows": [["测试甲", 1000], ["测试乙", 950.0], ["测试丙", 66.0]]}]},
            {"k": "topcon-210", "n": "TOPCon 210 组件（测试）", "unit": "元/W", "src": "模型", "blocks": [
                {"t": "kpi", "items": [{"n": "产量加权（上周）", "v": 0.66, "u": "元/W", "d": "2026-12-11"}, {"n": "产量加权（本周估算）", "v": 0.65, "u": "元/W", "d": "2026-12-16", "live": 1}]},
                {"t": "kpi", "n": "日度模型（测试 210）", "items": [{"n": "总成本", "v": 0.61, "u": "元/W", "d": "2026-12-16", "c5": -0.01, "c5d": "2026-12-09"}, {"n": "SMM 价格", "v": 0.7, "u": "元/W", "d": "2026-12-16"}]}]}]},
        {"k": "system", "n": "储能系统", "chain": "ess", "node": "ess:system", "products": [BOM_PRODUCT, BOM2, CELL_PRODUCT]}]}


# the shared map (RZMAP in index.html), written out: the four blocks and their 环节 are one contract between the three libraries
SEGS = {"pv": ("光伏", ["工业硅", "多晶硅", "硅片", "电池片", "组件", "辅材", "逆变器与支架", "设备", "装机与项目", "贸易与政策"]),
        "ess": ("储能", ["锂矿", "锂盐", "正极", "负极", "电解液", "隔膜", "铜箔铝箔", "钠电材料", "电芯", "储能系统", "招标与项目", "装机与需求", "电池回收", "政策与市场"]),
        "power": ("电力", ["发电与消纳", "现货市场", "中长期与零售", "新能源机制电价", "分时电价", "容量与辅助服务", "绿电绿证", "海外电力市场"]),
        "aidc": ("AIDC", ["电力接入", "现场发电", "变压器与 SST", "UPS 与 800V 直流", "备电电池", "数据中心储能", "液冷", "机房与算力"])}


def doc_with_more():
    """DOC (invented numbers) with a TOPCon 210R module that has a long cost table, the listed companies of the module makers, and a segment the map
    does not know."""
    doc = json.loads(json.dumps(DOC)); mod = next(s for s in doc["segments"] if s["k"] == "module")
    rows = [{"n": "测试项%d" % i, "p": "%d" % (10 * i), "pu": "元/吨", "c": 0.01 * i, "a": i % 2, "d": 0.0} for i in range(1, 10)]
    mod["products"].append({"k": "topcon-210r", "n": "TOPCon 210R 组件（测试）", "unit": "元/W", "src": "模型", "blocks": [
        {"t": "kpi", "n": "日度模型（测试 210R）", "items": [{"n": "总成本", "v": 0.45, "u": "元/W", "d": "2026-12-16"}, {"n": "现金成本", "v": 0.43, "u": "元/W", "d": "2026-12-16"},
                                                           {"n": "SMM 价格", "v": 0.7, "u": "元/W", "d": "2026-12-15"}, {"n": "利润", "v": 0.25, "u": "元/W", "d": "2026-12-16"}]},
        {"t": "line", "n": "TOPCon 210R 组件：总成本与 SMM 价格（日度模型）", "u": "元/W", "f": "日", "s": [
            {"n": "总成本", "p": [[d, 0.56 - i * 0.01] for i, d in enumerate(DAYS)]}, {"n": "SMM 价格", "p": [[d, 0.7 + (i % 3) * 0.02] for i, d in enumerate(DAYS[:-1])]}]},
        {"t": "break", "n": "成本拆分（TOPCon 210R 组件，2026-12-16）", "u": "元/W", "bars": 1, "dl": "较 2026-12-15", "tabs": [{"n": "日度模型", "rows": rows + [{"n": "总成本", "c": 0.45, "b": 1, "d": 0.0}]}]}]})
    mod["products"].append({"k": "fin", "n": "上市公司毛利率", "unit": "%", "src": "财报", "blocks": [
        {"t": "kpi", "items": [{"n": "合计毛利率（年报）", "v": 11.0, "u": "%", "d": "2025", "c5": 2.0, "c5d": "2024"}, {"n": "合计毛利率（2026Q3 累计）", "v": 12.0, "u": "%", "d": "2026Q3"}]},
        {"t": "line", "n": "合计毛利率（测试）", "u": "%", "f": "年", "s": [{"n": "合计毛利率", "p": [["2023", 14], ["2024", 9], ["2025", 11]]}]},
        {"t": "table", "n": "各公司毛利率（测试）", "cols": ["公司", "代码", "毛利率 %"], "rows": [["测试公司%d" % i, "99900%d" % i, 20.0 - i] for i in range(1, 10)], "link": {"col": 0, "code": 1}}]})
    doc["segments"].append({"k": "newseg", "n": "测试新环节", "chain": "pv", "node": "pv:newseg", "products": [
        {"k": "x1", "n": "测试新产品", "unit": "元/吨", "src": "SMM", "blocks": [{"t": "kpi", "items": [{"n": "平均成本", "v": 1234, "u": "元/吨", "d": "2026-11"}]}]}]})
    fin = next(p for p in mod["products"] if p["k"] == "fin")   # the companies of a 环节 this library has no cost for
    doc["fins"] = {"pv:equip": json.loads(json.dumps(fin))}
    return doc


def b64(x):
    return base64.b64encode(x).decode()


def guest_slot(password, raw, name, last_day):
    salt, iv = os.urandom(16), os.urandom(12)
    kek = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000, 32)
    body = json.dumps({"k": b64(raw), "n": name, "x": last_day}, ensure_ascii=False).encode()
    return {"id": password[:4], "salt": b64(salt), "iv": b64(iv), "w": b64(AESGCM(kek).encrypt(iv, body, None))}


def make_data(folder, kid="testkid00001", doc=None):
    """data/ in the format tools/build_cost_lib_ryantey2003.py writes (private repo), with PASSWORD and one guest."""
    raw, salt, wrap_iv, iv = os.urandom(32), os.urandom(16), os.urandom(12), os.urandom(12)
    kek = hashlib.pbkdf2_hmac("sha256", PASSWORD.encode(), salt, 600000, 32)
    key = {"generator": RT2003 + "-research-site", "v": 1, "kid": kid, "kdf": "PBKDF2-SHA256", "iter": 600000,
           "salt": b64(salt), "wrapIv": b64(wrap_iv), "wrapped": b64(AESGCM(kek).encrypt(wrap_iv, raw, None)),
           "slots": [guest_slot(GUEST, raw, GUEST_NAME, "2099-12-31")]}
    plain = json.dumps(doc or DOC, ensure_ascii=False).encode()
    box = {"generator": RT2003 + "-cost-library", "v": 1, "kid": kid, "iv": b64(iv), "ct": b64(AESGCM(raw).encrypt(iv, gzip.compress(plain), None))}
    os.makedirs(os.path.join(folder, "data"), exist_ok=True)
    with open(os.path.join(folder, "data", "key_" + RT2003 + ".json"), "w") as f:
        json.dump(key, f)
    with open(os.path.join(folder, "data", "cost_" + RT2003 + ".enc"), "w") as f:
        json.dump(box, f)
    return raw


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Server:
    def __init__(self, folder):
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=folder))
        self.url = "http://127.0.0.1:%d/index.html" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class CostSiteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        shutil.copy(os.path.join(ROOT, "index.html"), cls.tmp)
        cls.raw = make_data(cls.tmp)
        cls.srv = Server(cls.tmp)
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.srv.close()
        shutil.rmtree(cls.tmp)

    def page(self, width=1440, height=900, ctx=None):
        p = ctx.new_page() if ctx else self.browser.new_page(viewport={"width": width, "height": height}, accept_downloads=True)
        p.errors = []
        p.on("pageerror", lambda e: p.errors.append(str(e)))
        return p

    def unlock(self, p, password=PASSWORD):
        p.fill("#pw", password)
        p.press("#pw", "Enter")
        p.wait_for_selector("#app:not([hidden])", timeout=15000)

    def more(self):
        """A server with doc_with_more() for one test."""
        tmp = tempfile.mkdtemp(); shutil.copy(os.path.join(ROOT, "index.html"), tmp); make_data(tmp, doc=doc_with_more()); srv = Server(tmp)
        self.addCleanup(shutil.rmtree, tmp); self.addCleanup(srv.close)
        return srv

    @staticmethod
    def folds(p):
        """the open folds of the directory"""
        return p.evaluate("[...document.querySelectorAll('#nav [data-nav]')].filter(d => !d.querySelector('.kids').hidden).map(d => d.dataset.nav)")

    def test_reads_data_from_the_knowledge_repository(self):
        """ryantey2003 · on ryanzy21.github.io the data and key come from /ryanzzy-research/data/ (the sync pushes there);
        this site's own data/ is only the fallback."""
        tmp = tempfile.mkdtemp()
        try:
            shutil.copy(os.path.join(ROOT, "index.html"), tmp)
            make_data(tmp)                                    # stale local copy, another key
            shared = os.path.join(tmp, "ryanzzy-research")
            os.makedirs(shared)
            global DOC
            old = DOC
            DOC = dict(old, updated="2026-12-17")
            try:
                make_data(shared, kid="sharedkid0001")        # the knowledge repository's copy
            finally:
                DOC = old
            srv = Server(tmp)
            try:
                p = self.page(); p.goto(srv.url); self.unlock(p)
                self.assertIn("2026-12-17", p.inner_text("#view"))
                self.assertEqual(json.loads(p.evaluate("sessionStorage.getItem('rz2003-session-key')"))["kid"], "sharedkid0001")
            finally:
                srv.close()
        finally:
            shutil.rmtree(tmp)

    def test_wrong_password(self):
        p = self.page(); p.goto(self.srv.url)
        p.fill("#pw", "wrong-password-xx"); p.press("#pw", "Enter"); p.wait_for_timeout(2500)
        self.assertIn("密码不对", p.inner_text("#lockMsg"))
        self.assertTrue(p.is_hidden("#app"))
        self.assertEqual(p.errors, [])

    def test_home_segments_and_libraries(self):
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        self.assertEqual(p.locator("#view tbody[data-seg]").count(), 5)   # home is one cost sheet, grouped by segment
        self.assertIn("2026-12-16", p.inner_text("#view"))
        # one line per product: cost, cash cost, SMM price, profit and profit ÷ cost, from the daily model where there is one
        self.assertEqual(p.locator("#view tr[data-prod=n-183] td").all_inner_texts()[1:9], ["0.1307\n0.9770 元/片", "▲0.0007", "0.1027", "0.1305\n12-15", "0.1006", "-0.0301", "-23.0%", "元/W"])   # SMM's own total is a day older, and says so
        self.assertIn("一体化 · 本周估算", p.inner_text("#view tr[data-prod=topcon-183]"))
        self.assertIn("日度 · 外购硅料", p.inner_text("#view tr[data-prod=n-183]"))   # every row says what its cost is made on
        self.assertIn("制造成本 · 本周价格", p.inner_text("#view tr[data-prod=bc]")); self.assertIn("按物料清单", p.inner_text("#view tr[data-prod='bom2']"))
        # a module with a daily model carries its weekly, output-weighted figure too: the basis of BC and HJT
        self.assertEqual(p.locator("#view tr[data-prod=topcon-210] td.c").inner_text().split("\n"), ["0.6100", "周度 0.6500"])
        # how much the cost moved in a week, red up and green down: a daily model from its own chart, the week's estimate against last week's
        # final figure, a monthly figure against the month before; a row that is not today's says which period it is
        cell = lambda k, i: p.locator("#view tr[data-prod='%s'] td" % k).nth(i)
        self.assertEqual([cell(k, 2).inner_text() for k in ("topcon-183", "553", "bom")], ["▼0.0109", "持平", "▼0.0100"])
        self.assertEqual(cell("n-183", 2).locator(".rz2003-up").count(), 1); self.assertEqual(cell("topcon-183", 2).locator(".rz2003-dn").count(), 1)
        self.assertEqual([cell(k, 9).inner_text() for k in ("n-183", "topcon-183", "553", "bom")], ["12-16", "12-16", "月度 10 月", "周度 12-11"])
        p.set_viewport_size({"width": 1440, "height": 420}); p.evaluate("window.scrollTo(0, 150)"); p.wait_for_timeout(200); y = p.evaluate("scrollY"); self.assertGreater(y, 0)
        p.click("#refreshBtn"); p.wait_for_timeout(1500)
        self.assertIn("已经是最新的", p.inner_text("#synced")); self.assertEqual(p.evaluate("scrollY"), y)   # refreshed where he was
        # this library's own look: the seal, the tab icon, its colour on the sidebar and the switcher
        self.assertEqual(p.inner_text("[data-ryantey2003=sign]").replace("\n", ""), "成成本库")
        self.assertIn("%E6%88%90", p.get_attribute("link[rel=icon]", "href"))
        self.assertTrue(p.title().startswith("成本库"))
        self.assertEqual(p.evaluate("getComputedStyle(document.querySelector('#side')).backgroundColor"), "rgb(59, 36, 20)")
        # a figure from 1,000 up has no decimals; anywhere on a row opens the product; a sub-label is one piece
        self.assertEqual(cell("553", 1).inner_text(), "9,356"); self.assertEqual(p.evaluate("getComputedStyle(document.querySelector('.rz2003-sheet td small')).whiteSpace"), "nowrap")
        cell("n-183", 5).click(); p.wait_for_timeout(300); self.assertIn("#/p/wafer/n-183", p.url)
        # a segment page leaves out the columns none of its products has; the overview keeps them all
        p.goto(self.srv.url + "#/p/silicon"); p.wait_for_timeout(300)
        self.assertEqual(p.locator(".rz2003-sheet thead th").all_inner_texts(), ["产品", "成本", "较一周前", "单位", "日期"])
        self.assertEqual(p.locator(".rz2003-sheet tr[data-prod] td").count(), 5); self.assertEqual(p.locator(".rz2003-sheet tr.sg").count(), 0)   # the page's title names the 环节
        p.goto(self.srv.url + "#/"); p.wait_for_timeout(300); self.assertEqual(p.locator(".rz2003-sheet thead th").count(), 10); self.assertEqual(p.get_attribute(".rz2003-sheet tr.sg th", "colspan"), "10")
        self.assertIn("1 个 SMM 当天未出价", p.inner_text("#view"))  # SMM-T-2: SMM's last price 12-14, the model 12-16
        libs = {a.get_attribute("data-lib"): a for a in p.locator("#libs a").all()}
        self.assertEqual(libs["research"].get_attribute("href"), "https://ryanzy21.github.io/ryanzzy-research/")
        self.assertEqual(libs["trade"].get_attribute("href"), "https://ryanzy21.github.io/ryanzzy-trade/")
        self.assertEqual(libs["cost"].get_attribute("aria-current"), "page")
        self.assertIsNone(libs["research"].get_attribute("target"))  # same tab: the unlocked key comes along
        self.assertEqual(p.errors, [])

    def test_session_key_survives_reload_and_lock_clears_it(self):
        ctx = self.browser.new_context()
        p = self.page(ctx=ctx); p.goto(self.srv.url); self.unlock(p)
        saved = json.loads(p.evaluate("sessionStorage.getItem('rz2003-session-key')"))
        self.assertEqual(saved["kid"], "testkid00001")
        self.assertIsNone(p.evaluate("localStorage.getItem('rz2003-research-key')"))  # "remember" not ticked
        p.reload(); p.wait_for_selector("#app:not([hidden])", timeout=15000)
        p.click("#lockBtn"); p.wait_for_timeout(1500)
        self.assertTrue(p.is_visible("#lock"))
        self.assertIsNone(p.evaluate("sessionStorage.getItem('rz2003-session-key')"))
        ctx.close()

    def test_remembered_key_from_knowledge_site(self):
        """A key the knowledge library remembered (same origin) opens this site too; a stale kid is dropped."""
        ctx = self.browser.new_context()
        p = self.page(ctx=ctx); p.goto(self.srv.url)
        p.evaluate("k => localStorage.setItem('rz2003-research-key', JSON.stringify({kid: 'testkid00001', k, s: 'owner', n: '', x: ''}))", b64(self.raw))
        p.reload(); p.wait_for_selector("#app:not([hidden])", timeout=15000)
        p.evaluate("sessionStorage.clear(); localStorage.setItem('rz2003-research-key', JSON.stringify({kid: 'old', k: 'AAAA', s: 'owner'}))")
        p.reload(); p.wait_for_timeout(2000)
        self.assertTrue(p.is_visible("#lock"))
        self.assertIsNone(p.evaluate("localStorage.getItem('rz2003-research-key')"))
        ctx.close()

    def test_guest_password(self):
        p = self.page(); p.goto(self.srv.url); self.unlock(p, GUEST)
        self.assertIn(GUEST_NAME, p.inner_text("#who"))

    def test_directory_has_four_parts(self):
        """ryantey2003 · Ryan, 2026-12-25: 首页，产业链（光伏 / 储能 / 电力 / AIDC，下面是全部环节，没有数据的也列出来），工具，其余的折进「其他」"""
        srv = self.more(); p = self.page(); p.goto(srv.url); self.unlock(p)
        tops = p.evaluate("""[...document.querySelectorAll('#nav > a > span, #nav > h4, #nav .row > a > span, #nav .row > button.rz2003-navmore > span')].map(x => x.textContent)""")
        self.assertEqual(tops, ["成本总表", "模型用的 SMM 价格", "产业链", "光伏", "储能", "电力", "AIDC", "工具", "组件成本拆解", "储能成本拆解", "其他"])
        self.assertEqual(self.folds(p), [])                                          # home: all closed, 其他 too
        kids = lambda k: p.evaluate("k => [...document.querySelectorAll('#nav [data-nav=' + k + '] a.kid')].map(a => [a.querySelector('span').textContent, a.classList.contains('off'), a.innerText.includes('暂无') || !!a.querySelector('small')])", k)
        has = {"pv": ["工业硅", "硅片", "电池片", "组件"], "ess": ["储能系统"], "power": [], "aidc": []}
        for k, (name, segs) in SEGS.items():                                         # every 环节 of the shared map, in its order; the empty ones greyed with 暂无
            self.assertEqual([x[0] for x in kids(k)], segs, name)
            self.assertEqual([x[0] for x in kids(k) if not x[1]], has[k], name); self.assertTrue(all(off == no for _, off, no in kids(k)), name)
            self.assertEqual(p.get_attribute("#nav [data-nav=%s] .row a" % k, "href"), "#/c/" + k)
        self.assertEqual(p.locator("#nav a.kid", has_text="TOPCon").count(), 0)      # products are on their 环节's page, not here
        # one fold at a time
        p.click(".rz2003-caret[data-fold=ess]"); self.assertEqual(self.folds(p), ["ess"])
        p.click(".rz2003-caret[data-fold=power]"); self.assertEqual(self.folds(p), ["power"])
        p.click(".rz2003-caret[data-fold=power]"); self.assertEqual(self.folds(p), [])
        # the block of the page on screen opens by itself and its 环节 is marked
        p.goto(srv.url + "#/p/system"); p.wait_for_timeout(300); self.assertEqual(self.folds(p), ["ess"]); self.assertEqual(p.inner_text("#nav a.kid[aria-current=page]"), "储能系统")
        p.goto(srv.url + "#/c/aidc"); p.wait_for_timeout(300); self.assertEqual(self.folds(p), ["aidc"]); self.assertIn("AIDC", p.inner_text("#nav .row a[aria-current=page]"))
        # 工具: the knowledge library's two cost trees, marked as its pages
        for name, h in (("组件成本拆解", "#/k"), ("储能成本拆解", "#/k/ess-314")):
            a = p.locator("#nav > a", has_text=name); self.assertEqual(a.get_attribute("href"), "https://ryanzy21.github.io/ryanzzy-research/" + h); self.assertIn("知识库", a.inner_text())
        # 其他: the listed companies' margins and the segment the map does not know; it stays open while he goes through them
        p.click(".rz2003-navmore"); self.assertEqual(self.folds(p), ["other"])
        self.assertEqual([(a.inner_text(), a.get_attribute("href")) for a in p.locator("#nav [data-nav=other] a.kid").all()], [("组件", "#/p/module/fin"), ("设备", "#/c/pv/" + urllib.parse.quote("设备")), ("测试新环节", "#/p/newseg")])
        p.click("#nav a[href='#/p/module/fin']"); p.wait_for_timeout(300); self.assertEqual(self.folds(p), ["other"]); self.assertEqual(p.inner_text("#view h1").strip(), "组件 · 上市公司毛利率")
        p.click("#nav a[href='#/p/newseg']"); p.wait_for_timeout(300); self.assertIn("1,234", p.inner_text("#view"))
        p.goto(srv.url + "#/"); p.wait_for_timeout(300); self.assertIn("1,234", p.inner_text("#view"))   # and in the cost sheet
        self.assertEqual(p.errors, [])

    def test_block_page_has_a_row_for_every_segment(self):
        """ryantey2003 · #/c/pv: one table, a row per 环节 in the map's order with its leading product's cost, week's move, cash cost, price and profit;
        暂无 where there is nothing; every row opens the 环节; Excel has the figure, its unit and its date in columns of their own"""
        srv = self.more(); p = self.page(); p.goto(srv.url); self.unlock(p)
        p.goto(srv.url + "#/c/pv"); p.wait_for_timeout(300)
        self.assertEqual(p.inner_text("#view h1").strip(), "光伏")
        tb = p.locator("[data-ryantey2003=block]")
        self.assertEqual(tb.locator("thead th").all_inner_texts(), ["环节", "产品", "成本", "较一周前", "现金成本", "SMM 价格", "利润"])
        self.assertEqual(tb.locator("tbody tr td:first-child b").all_inner_texts(), SEGS["pv"][1])
        self.assertEqual(tb.locator("tr.off td:first-child b").all_inner_texts(), ["多晶硅", "辅材", "逆变器与支架", "设备", "装机与项目", "贸易与政策"])
        self.assertTrue(all("暂无" in x for x in tb.locator("tr.off").all_inner_texts()))
        cells = lambda k: [x.strip() for x in tb.locator("tr[data-row=%s] td" % k).all_inner_texts()][1:]
        self.assertEqual([x.split("\n")[0] for x in cells("wafer")], ["N型 183 硅片（测试）", "0.1307", "▲0.0007", "0.1027", "0.1006", "-0.0301"])
        self.assertIn("元/W", cells("wafer")[1]); self.assertIn("利润率 -23.0%", cells("wafer")[5]); self.assertIn("12-16", cells("wafer")[0])
        # TOPCon 210R speaks for the module where there is one; a price of another day than the cost beside it says which
        self.assertEqual([x.split("\n")[0] for x in cells("module")], ["TOPCon 210R 组件（测试）", "0.4500", "▼0.0500", "0.4300", "0.7000", "+0.2500"])
        self.assertIn("12-15", cells("module")[4]); self.assertNotIn("12-1", cells("wafer")[4]); self.assertIn("共 3 个产品", cells("module")[0])
        with p.expect_download() as d:
            p.click(".rz2003-head [data-xl]")
        self.assertTrue(d.value.suggested_filename.endswith("_" + RT2003 + ".xlsx"))
        with zipfile.ZipFile(d.value.path()) as z:
            self.assertEqual(re.findall(r'<sheet name="([^"]+)"', z.read("xl/workbook.xml").decode())[:2], ["各环节", "全部产品"])
            sheet = z.read("xl/worksheets/sheet1.xml").decode()
        rows = [re.findall(r'<c r="([A-Z]+)\d+"[^>]*>(?:<is><t[^>]*>([^<]*)</t></is>|<v>([^<]*)</v>)</c>', x) for x in re.findall(r"<row .*?</row>", sheet, re.S)]
        head = {t1: c for c, t1, _ in rows[0]}; wafer = {c: t1 or v for c, t1, v in rows[3]}
        self.assertEqual([wafer[head[h]] for h in ("环节", "成本", "单位", "现金成本", "SMM 价格", "利润")], ["硅片", "0.1307", "元/W", "0.1027", "0.1006", "-0.0301"])
        self.assertEqual(float(wafer[head["日期"]]), 46372)                            # 2026-12-16 as a date, not a text
        self.assertEqual(len(rows), 1 + len(SEGS["pv"][1]))
        tb.locator("tr[data-row=wafer] td").nth(4).click(); p.wait_for_timeout(300); self.assertTrue(p.url.endswith("#/p/wafer"))
        p.go_back(); p.wait_for_timeout(300); tb.locator("tr.off td:first-child", has_text="设备").click(); p.wait_for_timeout(300)
        self.assertEqual(urllib.parse.unquote(p.url.split("#")[1]), "/c/pv/设备")
        # a block without any cost data: the same table, said in the line under the title, nothing to export
        p.goto(srv.url + "#/c/power"); p.wait_for_timeout(300)
        self.assertEqual(p.locator("[data-ryantey2003=block] tbody tr.off td:first-child b").all_inner_texts(), SEGS["power"][1])
        self.assertIn("成本库还没有电力的成本数据", p.inner_text("#view")); self.assertEqual(p.locator("#view [data-xl]").count(), 0)
        # home says so in one line each, with the way in
        p.goto(srv.url + "#/"); p.wait_for_timeout(300)
        self.assertEqual(p.locator("#view tbody[data-block]").evaluate_all("x => x.map(b => b.dataset.block)"), list(SEGS))
        self.assertIn("还没有成本数据", p.inner_text("#view tbody[data-block=power]")); self.assertEqual(p.locator("#view tbody[data-block=aidc] a[href='#/c/aidc']").count() > 0, True)
        self.assertEqual(p.errors, [])

    def test_listed_companies_where_there_is_no_cost(self):
        """ryantey2003 · a 环节 without cost data still shows its listed companies: on its page, in the block's table, in 其他 and in the quick find
        (as a 毛利率, never as a cost); nothing links to a page of their own, and the companies link on as everywhere"""
        srv = self.more(); p = self.page(); p.goto(srv.url); self.unlock(p); there = "#/c/pv/" + urllib.parse.quote("设备")
        p.goto(srv.url + "#/c/pv"); p.wait_for_timeout(300)
        self.assertIn("上市公司毛利率 12.0%（2026Q3）", p.inner_text("tr[data-row='pv:equip'], tr.off:has-text('设备')"))
        p.goto(srv.url + there); p.wait_for_timeout(300)
        self.assertIn("这个环节还没有成本数据", p.inner_text("#view")); self.assertIn("9 家", p.inner_text("#sec-fin .hd"))
        self.assertEqual(p.locator("#sec-fin tbody tr:visible").count(), 9); self.assertEqual(p.locator("#sec-fin [data-keep]").count(), 0)
        self.assertEqual(p.locator("#sec-fin a[href$='/fin'], #sec-fin [data-go]").count(), 0)
        self.assertIn(there, [a.get_attribute("href") if "%" in a.get_attribute("href") else urllib.parse.quote(a.get_attribute("href"), safe="#/:") for a in p.locator("[data-nav=other] a").all()])
        rows = p.evaluate("findTargets().filter(x => /毛利率/.test(JSON.stringify(x))).map(x => JSON.stringify(x))")
        self.assertTrue(any("设备" in x for x in rows)); self.assertTrue(rows and all("12.0%" in x and "成本 1" not in x for x in rows), rows)
        self.assertEqual(p.errors, [])

    def test_keyboard_stays_on_the_button(self):
        """ryantey2003 · switching the view of a product, a chart or opening a model price redraws the page; the focus stays on what was pressed"""
        p = self.page(); p.goto(self.srv.url); self.unlock(p); p.goto(self.srv.url + "#/p/wafer/n-183"); p.wait_for_timeout(300)
        for sel in ("[data-view]", "[data-ctab]"):
            b = p.locator(sel + ":visible").nth(1); t = b.inner_text(); b.focus(); p.keyboard.press("Enter"); p.wait_for_timeout(250)
            self.assertEqual(p.evaluate("document.activeElement.innerText"), t); self.assertEqual(p.evaluate("document.activeElement.getAttribute('aria-selected') || document.activeElement.getAttribute('aria-pressed')"), "true")
        p.goto(self.srv.url + "#/i"); p.wait_for_timeout(300); b = p.locator(".rz2003-rowbtn").first; b.focus(); p.keyboard.press("Enter"); p.wait_for_timeout(300)
        self.assertEqual(p.locator("#inputChart").count(), 1); self.assertEqual(b.get_attribute("aria-expanded"), "true")
        p.keyboard.press("Enter"); p.wait_for_timeout(200); self.assertEqual(p.locator("#inputChart").count(), 0); self.assertEqual(b.get_attribute("aria-expanded"), "false")
        self.assertEqual(p.errors, [])

    def test_empty_segment_and_old_addresses(self):
        """ryantey2003 · a 环节 without cost data is a short page with the way to the other libraries; addresses kept from before, and the other
        libraries' product names, land on the page that has the answer, and 后退 is not caught by the redirect"""
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        where = lambda: urllib.parse.unquote(p.url.split("#")[1])
        hrefs = lambda: [urllib.parse.unquote(a.get_attribute("href")) for a in p.locator("[data-ryantey2003=no-data] a").all()]
        know, trade = "https://ryanzy21.github.io/ryanzzy-research/#/n/", "https://ryanzy21.github.io/ryanzzy-trade/#/p/"
        for h, title, links in (("#/c/pv/" + urllib.parse.quote("设备"), "光伏 · 设备", [know + "pv:equip"]), ("#/c/aidc/" + urllib.parse.quote("液冷"), "AIDC · 液冷", [know + "aidc:cool"]),
                                ("#/c/ess/" + urllib.parse.quote("负极"), "储能 · 负极", [know + "ess:material/负极", trade + "material/负极"]),
                                ("#/p/poly", "光伏 · 多晶硅", [know + "pv:poly", trade + "poly"])):   # in the map, no data for it here yet
            p.goto(self.srv.url + h); p.wait_for_timeout(250)
            self.assertEqual(p.inner_text("#view h1").strip(), title); self.assertIn("这个环节还没有成本数据", p.inner_text("#view")); self.assertEqual(hrefs(), links)
            self.assertEqual(p.inner_text("#nav a.kid[aria-current=page] span"), title.split(" · ")[1])
            self.assertEqual(p.locator("#view table, #view svg[data-chart]").count(), 0)
        p.goto(self.srv.url + "#/i"); p.wait_for_timeout(250)
        for old, new in (("#/c/pv/" + urllib.parse.quote("组件"), "/p/module"), ("#/p/inverter", "/c/pv/逆变器与支架"), ("#/p/ore", "/c/ess/锂矿")):
            p.goto(self.srv.url + old); p.wait_for_timeout(300); self.assertEqual(where(), new)
            p.go_back(); p.wait_for_timeout(300); self.assertEqual(where(), "/i")      # one step back is the page before, not the old address
        p.goto(self.srv.url + "#/p/nothing"); p.wait_for_timeout(250); self.assertIn("找不到这个环节", p.inner_text("#view"))
        self.assertEqual(p.errors, [])

    def test_segment_page_sections(self):
        """ryantey2003 · 「光伏 · 组件」: what goes in and out, a row of buttons that stays in view, then products → charts → the leading product's cost
        items → listed companies; the first figures of each, the rest one click away in place and kept that way"""
        srv = self.more(); ctx = self.browser.new_context(viewport={"width": 1440, "height": 900}); p = self.page(ctx=ctx); p.goto(srv.url); self.unlock(p)
        p.goto(srv.url + "#/p/module"); p.wait_for_timeout(300)
        self.assertEqual(p.inner_text("#view h1").strip(), "光伏 · 组件"); self.assertIn("串焊 · 层压 → 组件 → 电站 · 出口", p.inner_text(".rz2003-head"))
        self.assertEqual([x.split()[0] for x in p.locator("[data-ryantey2003=sections] [data-jump]").all_inner_texts()], ["各产品成本", "走势", "成本细则", "上市公司毛利率"])
        self.assertEqual(p.locator("[data-ryantey2003=section] h2").all_inner_texts(), ["各产品成本", "走势", "成本细则", "上市公司毛利率"])
        self.assertEqual(p.locator("#sec-prod tr[data-prod]").count(), 3)
        # a small chart per product: rounded lines through the figures, at most four grid lines, the first and the last date
        minis = p.locator("[data-ryantey2003=mini]"); self.assertEqual(minis.count(), 2)   # 183 and 210R; 210 has no series in the data
        fig = minis.filter(has_text="210R"); self.assertIn("0.4500", fig.inner_text()); self.assertIn("SMM 价格 0.7000（12-15）", fig.inner_text())
        self.assertEqual(fig.locator("path.ln").count(), 2); self.assertTrue(all("C" in x.get_attribute("d") for x in fig.locator("path.ln").all()))
        self.assertLessEqual(fig.locator("line.gl").count(), 4); self.assertEqual(fig.locator("text.ax[text-anchor=middle]").all_text_contents(), ["12-01", "12-16"])
        p.locator("#sec-line").scroll_into_view_if_needed(); box = fig.locator("svg").bounding_box()
        p.mouse.move(box["x"] + box["width"] - 16, box["y"] + 60); p.wait_for_timeout(150)
        self.assertIn("0.4500", fig.locator(".rz2003-tip").inner_text()); self.assertIn("2026-12-16", fig.locator(".rz2003-tip").inner_text())   # the exact figure
        # the five biggest items and the total; all nine after a click, and after a reload
        names = lambda: [x for x in p.locator("#sec-item tbody tr:visible td:first-child").all_inner_texts()]
        self.assertEqual(names(), ["测试项5", "测试项6", "测试项7", "测试项8", "测试项9", "总成本"])
        self.assertEqual(p.inner_text("#sec-item [data-keep]"), "展开全部 9 项"); p.click("#sec-item [data-keep]"); p.wait_for_timeout(200)
        self.assertEqual(names(), ["测试项%d" % i for i in range(1, 10)] + ["总成本"])
        p.reload(); p.wait_for_selector("#app:not([hidden])"); p.wait_for_timeout(400); self.assertEqual(len(names()), 10)
        p.click("#sec-item [data-keep]"); p.wait_for_timeout(200); self.assertEqual(len(names()), 6)
        co = p.locator("#sec-fin tbody tr:visible"); self.assertEqual(co.count(), 6); p.click("#sec-fin [data-keep]"); p.wait_for_timeout(200); self.assertEqual(p.locator("#sec-fin tbody tr:visible").count(), 9)
        self.assertIn("展开全部", p.inner_text("#sec-item")); self.assertIn("12.0", p.inner_text("#sec-fin .rz2003-mini")); self.assertIn("2026Q3", p.inner_text("#sec-fin .rz2003-mini"))
        # a button brings its section right under the buttons, which stay under the top bar
        p.evaluate("window.scrollTo(0, 0)"); p.set_viewport_size({"width": 1440, "height": 500}); p.click("[data-jump=sec-item]"); p.wait_for_timeout(1000)
        nav, sec = p.locator("[data-ryantey2003=sections]").bounding_box(), p.locator("#sec-item").bounding_box()
        self.assertLess(abs(nav["y"] - p.locator(".rz2003-bar").bounding_box()["height"]), 2); self.assertTrue(-1 <= sec["y"] - nav["y"] - nav["height"] <= 30, (nav, sec))
        # a segment without a breakdown or companies has only the parts it has something for
        p.goto(srv.url + "#/p/silicon"); p.wait_for_timeout(300); self.assertEqual(p.locator("[data-ryantey2003=section] h2").all_inner_texts(), ["各产品成本", "走势"])
        self.assertEqual(p.errors, []); ctx.close()

    def test_lines_and_bars_are_rounded(self):
        """ryantey2003 · Ryan, 2026-12-25: 「折线图…圆润一点」. One curve in all three libraries: rounded, through every figure, never above or below them"""
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
        line = p.locator("svg[data-chart] path.ln").first
        self.assertIn("C", line.get_attribute("d")); self.assertEqual(p.evaluate("getComputedStyle(document.querySelector('svg[data-chart] path.ln')).strokeLinejoin"), "round")
        for h in ("#/p/wafer/n-183", "#/p/module", "#/p/system/bom"):
            p.goto(self.srv.url + h); p.wait_for_timeout(300); self.assertGreater(p.locator("svg path.ln").count(), 0, h)
        # the curve itself, on figures with a peak, a dip and a flat stretch: every point on it, nothing outside the span between two neighbours
        out = p.evaluate("""() => { const src = [...document.scripts].map(s => s.textContent).join(';'), a = src.indexOf('function rzCurve'), b = src.indexOf('function rzThin', a), f = new Function(src.slice(a, b) + ';return rzCurve;')();
          const pts = [[0, 50], [10, 20], [20, 20], [30, 80], [40, 10], [50, 40]], d = f(pts), el = document.createElementNS('http://www.w3.org/2000/svg', 'path'); el.setAttribute('d', d); let bad = 0; const n = el.getTotalLength(), hit = new Set();
          for (let i = 0; i <= 4000; i++) { const q = el.getPointAtLength(n * i / 4000), k = Math.min(4, Math.floor(q.x / 10 - 1e-6 < 0 ? 0 : q.x / 10 - 1e-6)), lo = Math.min(pts[k][1], pts[k + 1][1]), hi = Math.max(pts[k][1], pts[k + 1][1]); if (q.y < lo - .3 || q.y > hi + .3) bad++; pts.forEach((z, j) => { if (Math.hypot(z[0] - q.x, z[1] - q.y) < .3) hit.add(j); }); }
          return [bad, hit.size]; }""")
        self.assertEqual(out, [0, 6])
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
        fold = p.locator("details", has_text="从硅料到组件售价"); fold.locator("summary").click(); p.wait_for_timeout(300)
        self.assertTrue(all(float(x.get_attribute("rx")) > 0 for x in fold.locator("svg rect").all())); self.assertEqual(fold.locator("svg rect").count(), 4)
        self.assertEqual(p.errors, [])

    def test_segment_and_product_pages(self):
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/module"); p.wait_for_timeout(300)
        self.assertEqual(p.locator("#view tr[data-prod]").count(), 2)
        links = p.inner_html("[data-ryantey2003=sections] .go")
        self.assertIn('href="https://ryanzy21.github.io/ryanzzy-research/#/n/pv:module/price"', links); self.assertIn('ryanzzy-research/#/n/pv:module/cap"', links)
        self.assertIn('href="https://ryanzy21.github.io/ryanzzy-trade/#/p/module"', links)
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
        self.assertEqual(p.get_attribute("[data-ryantey2003=cost-tree]", "href"), "https://ryanzy21.github.io/ryanzzy-research/#/k/183/module")
        p.goto(self.srv.url + "#/p/module"); p.wait_for_timeout(300)
        p.click("#view tr[data-prod] a"); p.wait_for_timeout(400)
        self.assertIn("#/p/module/topcon-183", p.url)
        v = p.inner_text("#view")
        # key numbers first (a week's estimate and last week's final figure share one card), one chart, the cost details, the rest folded
        for t in ("本周估算", "上周定稿 0.6990（12-11）", "SMM 上周发布 0.7120，定稿低 0.0130", "现金成本 0.6237", "总成本与价格", "成本细则", "从硅料到组件售价（测试）"):
            self.assertIn(t, v)
        # the week's estimate against last week's final figure (0.6881 − 0.6990), not last week's own change (▼0.0060)
        self.assertEqual(p.inner_text("[data-ryantey2003=week-move]"), "较上周定稿 ▼0.0109")
        self.assertEqual(p.locator("[data-ryantey2003=week-move] .rz2003-dn").count(), 1)
        self.assertNotIn("0.0060", p.locator(".rz2003-kpi").first.inner_text())
        self.assertEqual(p.locator(".rz2003-chart svg path.ln").count(), 2)
        self.assertEqual(p.locator(".rz2003-tbl .rz2003-chip.auto").count(), 3)  # 铝边框 + 电池片 + 银浆
        # tabs: the second structure appears, the first hides
        self.assertTrue(p.is_hidden("text=接线盒专业化测试"))
        p.click("[data-tab$=':1']"); self.assertTrue(p.is_visible("text=接线盒专业化测试"))
        # bars only on the single-unit breakdown
        self.assertEqual(p.locator("[data-ryantey2003=breakdown]").nth(0).locator("td.bar").count(), 0)
        self.assertEqual(p.locator("[data-ryantey2003=breakdown]").nth(1).locator("td.bar").count(), 4)
        # rises red, falls green (Ryan: 涨价、跌价用颜色标注): the change column, row markers, the weekly price table
        bd = p.locator("[data-ryantey2003=breakdown]").nth(1)
        self.assertIn("较 2026-12-15", bd.inner_text())
        self.assertEqual(bd.locator("tr.up").count(), 2)   # 电池片 and 总成本 rose
        self.assertEqual(bd.locator("tr.dn").count(), 1)   # 银浆 fell
        self.assertIn("▼", bd.locator("tr.dn").inner_text())
        wk = p.locator("[data-ryantey2003=table]").first
        self.assertEqual(wk.locator("tr.dn").count(), 1); self.assertEqual(wk.locator("tr.up").count(), 1)
        self.assertEqual(wk.locator("tr.up .rz2003-up").count(), 1)
        # company names link to the knowledge library's financial statements
        self.assertEqual(p.get_attribute("text=测试组件A", "href"), "https://ryanzy21.github.io/ryanzzy-research/#/f/c/999001")
        # range buttons redraw the chart
        p.click("[data-range$=':90']"); self.assertEqual(p.locator(".rz2003-chart svg path.ln").count(), 2)
        # the directory lists 环节, not products: the block is open, the product's 环节 is marked; the products are a row of buttons on the page
        self.assertEqual(p.inner_text(".rz2003-nav a.kid[aria-current=true]"), "组件"); self.assertEqual(p.locator(".rz2003-nav a.kid", has_text="TOPCon").count(), 0)
        pills = p.locator("[data-ryantey2003=products] a")
        self.assertEqual(pills.all_inner_texts(), ["组件总表", "TOPCon 183 组件（测试）", "TOPCon 210 组件（测试）"]); self.assertEqual(pills.nth(1).get_attribute("aria-current"), "page")
        self.assertEqual(p.errors, [])

    def test_views_chart_tabs_and_marked_rows(self):
        """ryantey2003 · a product with a sheet per wafer and a daily model per W shows one at a time; charts are tabs;
        the full cost row is the darkest, cash cost next; lines end in their name and latest value"""
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/wafer/n-183"); p.wait_for_timeout(300)
        self.assertEqual([x.replace("\n", "") for x in p.locator("[data-view]").all_inner_texts()], ["硅片表元/片", "日度模型元/W"])
        vis = lambda sel: [x.inner_text() for x in p.locator(sel).all() if x.is_visible()]
        self.assertEqual([x.replace("\n", "") for x in vis(".rz2003-kpi .v")], ["0.9770元/片", "0.7690元/片"])
        self.assertEqual(vis("[data-ryantey2003=smm]"), ["SMM 12-16 发布 0.9900，模型低 0.0130"])   # SMM's day is the card's day
        self.assertEqual(vis("[data-ryantey2003=per-watt]"), ["折每瓦 0.1307 元/W（含税）"])   # the figure of the cost sheet he came from
        self.assertEqual(vis("[data-ctab]"), ["完全成本与售价", "利润率"])
        self.assertEqual(p.locator("svg[data-chart]:visible").count(), 1)
        self.assertEqual(p.locator("svg[data-chart] text.el:visible").all_text_contents(), ["完全成本 0.9690", "现金成本 0.7700", "SMM 售价（不含税） 0.7200"])
        self.assertEqual(p.locator("svg[data-chart] circle.ed:visible").count(), 3)   # a dot only at each line's end
        # cost blue, SMM price orange, cash cost green, in every chart
        self.assertEqual(p.evaluate("[...document.querySelectorAll('svg[data-chart] path.ln')].map(x => x.style.stroke)")[:3], ["var(--c1)", "var(--c2)", "var(--c3)"])
        self.assertEqual(p.locator("tr.key:visible td:first-child").all_inner_texts(), ["完全成本", "完全成本（含税）"]); self.assertEqual(p.inner_text("tr.cash:visible td:first-child"), "现金成本")
        self.assertEqual(p.locator("tr.gh:visible").count(), 1); self.assertNotIn("方棒环节非硅成本", p.inner_text("#view"))  # the subtotal is the heading
        p.click("[data-ctab$=':1']"); p.wait_for_timeout(200)
        self.assertEqual(p.locator("svg[data-chart] text.el:visible").all_text_contents(), ["-15.0"])
        p.click("[data-view$=':day']"); p.wait_for_timeout(200)
        self.assertEqual(vis(".rz2003-kpi .v")[0].replace("\n", ""), "0.1307元/W"); self.assertEqual(vis("[data-ctab]"), ["总成本与 SMM 价格", "利润"])
        # SMM's figure is a day older than the card (12-16): the model's number of SMM's own day is printed, and the gap is theirs
        self.assertEqual(vis("[data-ryantey2003=smm]"), ["SMM 12-15 发布 0.1305；同一天模型 0.1307，差 0.0002"])   # within 0.0005: no 高 / 低
        self.assertEqual(p.inner_text("tr.key:visible td:first-child"), "硅片总成本")
        p.goto(self.srv.url + "#/"); p.wait_for_timeout(200)   # the overview has SMM's figure next to the cost
        self.assertEqual([p.locator('[data-prod="%s"] td' % k).nth(4).inner_text() for k in ("n-183", "topcon-183")], ["0.1305\n12-15", "0.7120\n12-11"])
        self.assertEqual(p.errors, [])

    @staticmethod
    def cloud(edits):
        """A stand-in for the Worker that keeps the edits: (route handler, its store, the calls it got)."""
        store, calls = {"edits": dict(edits)}, []

        def api(route):
            req = route.request
            calls.append((req.method, req.url.split("/cost/")[1]))
            h = {"Access-Control-Allow-Origin": "*", "Content-Type": "application/json"}
            if req.url.endswith("/login"):
                ok = json.loads(req.post_data or "{}").get("password") == "admin-pw"
                return route.fulfill(status=200 if ok else 401, headers=h, body=json.dumps({"token": "9999999999.t", "exp": 9999999999} if ok else {"error": "管理密码不对。"}))
            if req.headers.get("authorization") != "Bearer 9999999999.t":
                return route.fulfill(status=401, headers=h, body="{}")
            if req.method == "POST":
                put = {k: v for k, v in json.loads(req.post_data)["set"].items() if v["v"] < 1e6}   # the Worker refuses some
                for k, v in put.items():
                    store["edits"][k] = dict(v, t="2026-12-23T04:%02d:00.000Z" % len(calls))
                return route.fulfill(status=200, headers=h, body=json.dumps(dict(store, saved=list(put))))
            return route.fulfill(status=200, headers=h, body=json.dumps(store))
        return api, store, calls

    def test_bill_of_materials(self):
        """ryantey2003 · a storage system: groups folded to subtotals, cost per set and share, the figure with VAT; Ryan
        changes a price, a quantity and the factor on an SMM price, and every total follows exactly."""
        api, store, calls = self.cloud({})
        ctx = self.browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        ctx.route("https://ryanzzy-mcp.rtrtayj.workers.dev/cost/**", api)
        p = self.page(ctx=ctx); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/system/bom"); p.wait_for_timeout(300)
        kpi = lambda i: p.locator(".rz2003-kpi").nth(i).inner_text()
        row = lambda n: p.locator("tr:visible", has=p.locator("td:first-child", has_text=n)).first
        cells = lambda n: [x.strip() for x in row(n).locator("td").all_inner_texts()]
        self.assertIn("0.6002", kpi(0)); self.assertIn("含税 0.6782", kpi(0)); self.assertIn("0.0003", kpi(2)); self.assertNotIn("\n含税", kpi(2))
        self.assertEqual(p.locator("#view a[data-lib=trade]").count(), 0)   # the trade library has no page for a storage system
        self.assertEqual(p.locator("tr.sub:visible").count(), 0)
        self.assertEqual(cells("电池合计")[3:6], ["0.6000", "600", "▼0.0100"]); self.assertIn("100%", cells("电池合计")[6]); self.assertIn("含 SMM 自动", cells("电池合计")[7])
        p.click("[data-foldg='t:电池']"); p.wait_for_timeout(200)
        self.assertEqual(p.locator("tr.sub:visible").count(), 3)
        self.assertEqual(p.get_attribute("[data-foldg='t:电池']", "aria-expanded"), "true")
        p.click("[data-foldall]"); p.wait_for_timeout(200)
        self.assertEqual(p.locator("tr.sub:visible").count(), 5)
        self.assertEqual(cells("测试标签")[1:5], ["0.2", "1套", "0.00020", "0"])
        self.assertEqual(cells("其中：测试小计")[3:5], ["0.00020", "0"]); self.assertEqual(cells("价格系数")[4], "")   # a subtotal has an amount per set, a factor has none
        p.click("[data-foldall]"); p.wait_for_timeout(200)
        self.assertEqual(p.locator("tr.sub:visible").count(), 0)
        p.evaluate("location.hash = '#/p/system'"); p.wait_for_timeout(300)
        self.assertIn("0.6005", p.inner_text("tr[data-prod=bom]")); self.assertNotIn("0.0003", p.inner_text("tr[data-prod=bom]"))   # np: not listed as a profit
        p.go_back(); p.wait_for_timeout(300)
        # the numbers of the original sheet, without inputs or source chips
        p.locator(".rz2003-tabs [data-tab]").nth(1).click(); p.wait_for_timeout(200)
        self.assertIn("0.7000", cells("直流侧总成本")[3]); self.assertEqual(p.locator(".rz2003-chip:visible").count(), 0)
        # editing, started from the read-only sheet: the tab with the inputs comes up, everything open, price and quantity both change, the item's cost is exactly price × quantity
        p.click("[data-edit]"); p.fill("#edPw", "admin-pw"); p.press("#edPw", "Enter"); p.wait_for_timeout(400)
        self.assertEqual(p.locator("tr.sub:visible").count(), 5)
        self.assertEqual(p.locator("input.rz2003-ed").count(), 5)
        def put(k, v):
            box = p.locator('input.rz2003-ed[data-ek="储能!%s"]' % k); box.fill(v); box.press("Enter"); p.wait_for_timeout(350)
        put("P2", "60"); put("Q2", "3")                     # 60 × 3 = 180 a set: +0.08 元/Wh
        self.assertEqual(cells("测试箱体")[3:6], ["0.1800", "180", "▲0.0800"])
        self.assertIn("单价已改 · 原 50", cells("测试箱体")[0]); self.assertIn("数量已改 · 原 2", cells("测试箱体")[0])
        self.assertIn("0.6802", kpi(0)); self.assertIn("含税 0.7686", kpi(0)); self.assertIn("-0.0797", kpi(2))
        put("K1", "90")                                     # a percentage typed into a factor
        self.assertIn("0.1 到 10", p.inner_text("#edState")); self.assertNotIn("储能!K1", store["edits"])
        put("K1", "0.9")                                    # the SMM price × 0.9: −0.05 元/Wh, the price shown follows
        self.assertEqual(cells("测试电芯")[1:4], ["0.45", "1,000Wh", "0.4500"])
        self.assertEqual(cells("电池合计")[3], "0.6300"); self.assertIn("0.6302", kpi(0))
        self.assertEqual({k: (e["v"], e["d"]) for k, e in store["edits"].items()}, {"储能!P2": (60, "2026-12-11"), "储能!Q2": (3, "2026-12-11"), "储能!K1": (0.9, "2026-12-11")})
        self.assertIn("单价", store["edits"]["储能!P2"]["n"])
        p.click("[data-undo='储能!P2']"); p.wait_for_timeout(350)
        self.assertEqual(cells("测试箱体")[3], "0.1500")      # 50 × 3
        p.click("[data-edit]"); p.wait_for_timeout(200)       # done: back to how the groups were left (folded, by hand)
        self.assertEqual(p.locator("tr.sub:visible").count(), 0)
        p.reload(); p.wait_for_selector("#app:not([hidden])"); p.wait_for_timeout(500)
        self.assertEqual(p.locator("tr.sub:visible").count(), 3)   # untouched: the group that holds a change is open
        self.assertIn("数量已改 · 原 2", cells("测试箱体")[0])
        p.click("[data-foldg='t:电池']"); p.wait_for_timeout(200)
        self.assertEqual(p.locator("tr.sub:visible").count(), 0)   # and can still be folded
        with p.expect_download() as d:
            p.locator(".rz2003-block", has=p.locator("table.bom")).locator("[data-xl]").first.click()
        with zipfile.ZipFile(d.value.path()) as z:
            text = "".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml"))
        for x in ("每套（元）", "单价（元）", "测试标签", "测试规格", "占比 %", "状态", "SMM 自动", "持稳"):
            self.assertIn(x, text)
        self.assertEqual(p.errors, [])
        ctx.close()

    def test_cell_by_usage_and_utilisation(self):
        """ryantey2003 · a cell item by item: groups open from the start, utilisation as a line of its own, typed
        prices, a second read-only tab; every change moves the full cost, the cash cost only without the write-off."""
        api, store, calls = self.cloud({})
        ctx = self.browser.new_context(viewport={"width": 1440, "height": 900})
        ctx.route("https://ryanzzy-mcp.rtrtayj.workers.dev/cost/**", api)
        p = self.page(ctx=ctx); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/system/cell"); p.wait_for_timeout(300)
        kpi = lambda i: p.locator(".rz2003-kpi").nth(i).inner_text()
        row = lambda n: p.locator("tr:visible", has=p.locator("td:first-child", has_text=n)).first
        cells = lambda n: [" ".join(x.split()) for x in row(n).locator("td").all_inner_texts()]
        self.assertEqual(p.locator("tr.sub:visible").count(), 4)                          # open without a click
        self.assertEqual(cells("测试正极")[1:4], ["40,000/t", "2,000t/GWh", "0.1000"])
        self.assertEqual(cells("测试正极利用率")[1:5], ["", "80.00%", "", ""])             # a utilisation has no cost of its own
        self.assertEqual(cells("折旧")[1:4], ["0.0400/Wh", "", "0.0400"]); self.assertIn("持稳", cells("折旧")[6])
        self.assertIn("75%", cells("正极合计")[5])
        p.click("[data-foldg='c:正极']"); p.wait_for_timeout(200)
        self.assertEqual(p.locator("tr.sub:visible").count(), 1)                          # folded by hand it stays folded
        p.click("[data-foldg='c:正极']"); p.wait_for_timeout(200)
        p.locator(".rz2003-tabs [data-tab]").nth(1).click(); p.wait_for_timeout(200)
        self.assertIn("测试原话", cells("测试正极")[-1]); self.assertEqual(cells("口头估的总数")[3], "0.1000"); self.assertEqual(p.locator(".rz2003-chip:visible").count(), 0)
        with p.expect_download() as d:                                                    # the units go along to Excel, the numbers stay numbers
            p.locator(".rz2003-block", has=p.locator("table.pct")).locator("[data-xl]").first.click()
        with zipfile.ZipFile(d.value.path()) as z:
            text = "".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml"))
        for x in ("价格单位", "元/t", "元/Wh", "t/GWh", "<v>40000</v>", "<v>2000</v>"):
            self.assertIn(x, text)
        self.assertEqual(p.inner_text("[data-edit]"), "改单耗 / 单价")
        p.click("[data-edit]"); p.fill("#edPw", "admin-pw"); p.press("#edPw", "Enter"); p.wait_for_timeout(400)
        self.assertEqual(p.locator("input.rz2003-ed").count(), 5)
        def put(k, v):
            box = p.locator('input.rz2003-ed[data-ek="储能!%s"]' % k); box.fill(v); box.press("Enter"); p.wait_for_timeout(350)
        put("U1", "0.9")                                    # a fraction typed where a percentage goes
        self.assertIn("利用率按 % 填，请输入 50 到 100", p.inner_text("#edState")); self.assertNotIn("储能!U1", store["edits"])
        put("U1", "100")                                    # 2000 t ÷ 100% instead of ÷ 80%
        self.assertEqual(cells("测试正极")[3], "0.0800"); self.assertIn("0.1400", kpi(0)); self.assertIn("0.1000", kpi(1)); self.assertIn("0.0100", kpi(3))
        put("M1", "2500")                                   # and more of it: 40,000 × 2,500 ÷ 100%
        self.assertEqual(cells("测试正极")[3], "0.1000"); self.assertIn("0.1600", kpi(0))
        put("N15", "0.01")                                  # the write-off is in the full cost only
        self.assertIn("0.1300", kpi(0)); self.assertIn("0.1200", kpi(1))
        self.assertIn("单价已改 · 原 0.04", cells("折旧")[0])
        put("M8", "100"); self.assertIn("单耗已改 · 原 200", cells("测试导电剂")[0])
        self.assertEqual(sorted(store["edits"]), ["储能!M1", "储能!M8", "储能!N15", "储能!U1"]); self.assertIn("单耗", store["edits"]["储能!M8"]["n"])
        p.locator('[data-tax="1"]').first.click(); p.wait_for_timeout(250)
        self.assertEqual(p.input_value('input[data-ek="储能!U1"]'), "100"); self.assertEqual(p.input_value('input[data-ek="储能!N15"]'), "0.0113")   # a percentage has no VAT, a cost has
        p.click("[data-edit]"); p.set_viewport_size({"width": 390, "height": 844}); p.wait_for_timeout(300)   # on a phone the cost is seen without scrolling sideways
        box = p.locator("table.pct").first.evaluate("t => { const c = t.querySelector('td.cv').getBoundingClientRect(), w = t.closest('.rz2003-tw').getBoundingClientRect(); return [c.right, w.right]; }")
        self.assertLessEqual(box[0], box[1])
        self.assertEqual(p.errors, [])
        ctx.close()

    def test_whole_system_names_the_cells_and_links_the_cabin(self):
        """ryantey2003 · the DC-side card says what the cells are and their share of the whole; the note's 「直流舱」 is a link; a
        phone keeps the share as a number without its bar"""
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/system/bom2"); p.wait_for_timeout(300)
        self.assertEqual(p.inner_text("[data-ryantey2003=part]"), "其中电芯 0.3500，占完全成本 50%")
        self.assertTrue(p.locator("td.bar span").first.is_visible())
        p.set_viewport_size({"width": 390, "height": 844}); p.wait_for_timeout(300)
        self.assertEqual(p.locator("td.bar").first.inner_text().strip(), "100%"); self.assertFalse(p.locator("td.bar span").first.is_visible())
        a = p.locator("tr td a", has_text="直流舱"); self.assertEqual(a.inner_text(), "「直流舱」"); a.click(); p.wait_for_timeout(300)
        self.assertIn("#/p/system/bom", p.url); self.assertEqual(p.errors, [])

    def test_with_and_without_vat(self):
        """ryantey2003 · the storage pages switch between 不含税 and 含税: every amount × 1.13, usage, factors and shares as they
        were; a price typed with VAT is kept without; remembered on this device; the solar pages have no switch."""
        api, store, calls = self.cloud({})
        ctx = self.browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        ctx.route("https://ryanzzy-mcp.rtrtayj.workers.dev/cost/**", api)
        p = self.page(ctx=ctx); p.goto(self.srv.url); self.unlock(p)
        pick = lambda i: (p.locator('[data-tax="%d"]' % i).first.click(), p.wait_for_timeout(250))
        kpi = lambda i: p.locator(".rz2003-kpi").nth(i).inner_text()
        row = lambda n: p.locator("tr:visible", has=p.locator("td:first-child", has_text=n)).first
        cells = lambda n: [x.strip() for x in row(n).locator("td").all_inner_texts()]
        line = lambda: p.inner_text("tr[data-prod=bom]")
        # the cost sheet: one switch, on the storage segment only; a solar row does not move
        self.assertEqual(p.locator("[data-ryantey2003=tax-switch]").count(), 1)
        self.assertEqual(p.locator("tbody[data-seg=system] [data-ryantey2003=tax-switch]").count(), 1)
        self.assertEqual(p.get_attribute('[data-tax="0"]', "aria-pressed"), "true")     # as the data are kept, until he picks
        solar = p.inner_text("tr[data-prod=topcon-183]")
        self.assertIn("元/Wh 不含税", line()); self.assertIn("0.6002", line()); self.assertIn("0.6005", line())
        pick(1)
        self.assertIn("元/Wh 含税", line()); self.assertIn("0.6782", line()); self.assertIn("0.6786", line()); self.assertNotIn("不含税", line())
        self.assertEqual(p.inner_text("tr[data-prod=topcon-183]"), solar)
        self.assertEqual(p.evaluate("document.activeElement.dataset.tax"), "1")
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
        self.assertEqual(p.locator("[data-ryantey2003=tax-switch]").count(), 0); self.assertIn("0.6881", p.inner_text("#view"))
        # the product page keeps the choice: figures, chart, breakdown
        p.goto(self.srv.url + "#/p/system/bom"); p.wait_for_timeout(300)
        tree = lambda: p.get_attribute("[data-ryantey2003=cost-tree]", "href").split("#")[1]
        self.assertEqual(tree(), "/k/test/cell"); pick(0); self.assertEqual(tree(), "/k/test-ex/cell"); pick(1)   # the cost tree of the same basis
        self.assertIn("0.6782", kpi(0)); self.assertIn("元/Wh 含税", kpi(0)); self.assertIn("▼0.0113", kpi(0)); self.assertIn("不含税 0.6002", kpi(0))
        chart = p.inner_text(".rz2003-cpanel")
        self.assertIn("0.6782", chart); self.assertIn("测试价（含税） 0.6786", chart); self.assertIn("说明：含税。", chart); self.assertNotIn("不含税", chart)
        p.click("[data-foldall]"); p.wait_for_timeout(200)
        self.assertEqual(cells("测试箱体")[1:6], ["56.5", "2件", "0.1130", "113", "0"])
        self.assertEqual(cells("测试电芯")[1:6], ["0.565", "1,000Wh", "0.5650", "565", "▼0.0113"]); self.assertIn("× 1.13 元/Wh", cells("测试电芯")[7])
        self.assertEqual(cells("价格系数")[3], "1.000")                                   # a factor is not an amount
        self.assertEqual(cells("折不含税（÷ 1.13）")[3:5], ["0.6002", "600"]); self.assertEqual(p.locator("tr", has_text="折含税").count(), 0)
        self.assertIn("83%", cells("测试电芯")[6])
        p.locator(".rz2003-tabs [data-tab]").nth(1).click(); p.wait_for_timeout(200)
        self.assertIn("× 1.13", p.inner_text(".rz2003-tabs [aria-selected=true]")); self.assertEqual(cells("直流侧总成本")[3:5], ["0.7910", "791"])
        pick(0)                                                                          # the open tab and the span of the chart stay
        self.assertEqual(p.inner_text(".rz2003-tabs [aria-selected=true]"), "原表（测试）"); self.assertEqual(cells("直流侧总成本")[3:5], ["0.7000", "700"])
        p.click("[data-range$=':90']"); pick(1)
        self.assertEqual(p.inner_text(".rz2003-range [aria-pressed=true]"), "3个月")
        # a price typed with VAT is kept without, everything else follows; the same in both views
        p.click("[data-edit]"); p.fill("#edPw", "admin-pw"); p.press("#edPw", "Enter"); p.wait_for_timeout(400)
        hint = lambda: p.inner_text("#edState")                                          # before anything is saved: about the boxes on screen
        self.assertIn("单价按含税填", hint())
        pick(0); self.assertIn("按回车", hint()); self.assertNotIn("单价按含税填", hint())
        pick(1); self.assertIn("单价按含税填", hint())
        p.evaluate("location.hash = '#/p/module/topcon-183'"); p.wait_for_timeout(300); self.assertIn("按回车", hint()); self.assertNotIn("单价按含税填", hint()); self.assertNotIn("从表上的日期起算", hint())
        p.go_back(); p.wait_for_timeout(300); self.assertIn("单价按含税填", hint())
        def put(k, v):
            box = p.locator('input.rz2003-ed[data-ek="储能!%s"]' % k); box.fill(v); box.press("Enter"); p.wait_for_timeout(350)
        self.assertEqual(p.input_value('input[data-ek="储能!P2"]'), "56.5")
        put("P2", "67.8")                                                                # 60 without VAT × 2 = 120 a set: +0.02 元/Wh
        self.assertAlmostEqual(store["edits"]["储能!P2"]["v"], 60, places=9); self.assertEqual(store["edits"]["储能!P2"]["was"], 50)
        self.assertEqual(cells("测试箱体")[3:6], ["0.1356", "136", "▲0.0226"]); self.assertIn("单价已改 · 原 56.5", cells("测试箱体")[0])
        self.assertIn("0.7008", kpi(0)); self.assertIn("不含税 0.6202", kpi(0)); self.assertIn("-0.0223", kpi(2))
        put("Q2", "3"); self.assertEqual(store["edits"]["储能!Q2"]["v"], 3); self.assertIn("数量已改 · 原 2", cells("测试箱体")[0])
        put("K1", "0.9"); self.assertEqual(store["edits"]["储能!K1"]["v"], 0.9)
        self.assertEqual(cells("测试电芯")[1:4], ["0.5085", "1,000Wh", "0.5085"])
        pick(0)
        self.assertEqual(p.input_value('input[data-ek="储能!P2"]'), "60"); self.assertEqual(cells("测试箱体")[3:5], ["0.1800", "180"]); self.assertEqual(cells("测试电芯")[1], "0.45")
        # typed and not confirmed, then straight to the switch with an ordinary click: saved on the basis it was typed in, and switched
        p.fill('input[data-ek="储能!P2"]', "55"); p.locator('[data-tax="1"]').click(delay=80); p.wait_for_timeout(350)
        self.assertEqual(store["edits"]["储能!P2"]["v"], 55); self.assertEqual(p.get_attribute('[data-tax="1"]', "aria-pressed"), "true"); self.assertEqual(p.input_value('input[data-ek="储能!P2"]'), "62.15")
        put("P2", "56.5")                                                       # the model's own number typed back: no change left
        self.assertEqual(store["edits"]["储能!P2"]["v"], 50); self.assertNotIn("单价已改", cells("测试箱体")[0])
        p.click("[data-edit]"); p.wait_for_timeout(200)
        # Excel in the basis on screen, the file name says which
        with p.expect_download() as d:
            p.locator(".rz2003-head [data-xl]").first.click()
        self.assertIn("（含税）", d.value.suggested_filename)
        with zipfile.ZipFile(d.value.path()) as z:
            text = "".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.endswith(".xml"))
        for x in ("元/Wh 含税", "测试价（含税）", "折不含税（÷ 1.13）", "<v>0.689526</v>", "<v>0.791</v>"):   # 0.6102 × 1.13, 0.7 × 1.13
            self.assertTrue(x in text, x)
        self.assertNotIn("元/Wh 不含税", text)
        p.reload(); p.wait_for_selector("#app:not([hidden])"); p.wait_for_timeout(500)   # remembered
        self.assertEqual(p.get_attribute('[data-tax="1"]', "aria-pressed"), "true"); self.assertIn("元/Wh 含税", kpi(0))
        self.assertEqual(p.errors, [])
        ctx.close()

    def test_edit_consumption(self):
        """ryantey2003 · Ryan (only on his own login) changes a 单耗 on the page: it is saved through the Worker
        (mocked here), the row, its subtotal and the week's estimate move at once, a reload brings it back from the
        cloud, 撤销 sets the model's number back, and a guest sees no editing at all."""
        # an edit the model already has (written at or after its time: DOC["applied"]) is not shown as pending
        api, store, calls = self.cloud({"工作表6!E35": {"v": 50, "t": "2026-12-23T03:00:00.000Z"}})
        ctx = self.browser.new_context(viewport={"width": 1440, "height": 900})
        ctx.route("https://ryanzzy-mcp.rtrtayj.workers.dev/cost/**", api)
        p = self.page(ctx=ctx); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
        est = lambda: p.locator(".rz2003-kpi").nth(0).locator(".v").inner_text()
        self.assertEqual(p.locator("input.rz2003-ed").count(), 0)
        p.click("[data-edit]"); self.assertEqual(p.input_value("#edLogin [autocomplete=username]"), "ryanzzy-cost-admin"); p.fill("#edPw", "wrong"); p.press("#edPw", "Enter"); p.wait_for_timeout(300)
        self.assertIn("管理密码不对", p.inner_text("#edState"))
        p.fill("#edPw", "admin-pw"); p.press("#edPw", "Enter"); p.wait_for_timeout(400)
        self.assertEqual(p.locator("input.rz2003-ed").count(), 3)
        self.assertIn("主栅约占 30%", p.inner_text("tr.hint"))
        self.assertIn("合计 100.0 mg/片，主栅占 30%", p.inner_text("tr.hint"))
        box = p.locator('input.rz2003-ed[data-ek="工作表9!E48"]'); box.fill("0.0042"); box.press("Enter"); p.wait_for_timeout(500)
        # Δ = 0.0865 × (0.0042 / 0.0039 − 1) = 0.006654: the row, the total and the week's estimate all move by it
        self.assertEqual(est().replace("元/W", "").strip(), "0.6948")
        self.assertIn("现金成本 0.6304", p.locator(".rz2003-kpi").nth(0).inner_text())   # cash moves with the full cost
        self.assertIn("0.6267", p.locator("[data-ryantey2003=breakdown]").first.inner_text())
        self.assertIn("已改 · 原 0.0039", p.inner_text("tr.ed"))
        self.assertIn("0.6967", p.locator("[data-ryantey2003=breakdown]").first.inner_text())
        self.assertIn("已保存到云端", p.inner_text("#edState"))
        self.assertEqual(store["edits"]["工作表9!E48"]["v"], 0.0042)
        self.assertEqual(store["edits"]["工作表9!E48"]["was"], 0.0039)
        self.assertIn(":", p.inner_text("#edState"))
        # a wafer-model input (「参数」): the item, the full cost and the full cost with VAT move together
        p.goto(self.srv.url + "#/p/wafer/n-183"); p.wait_for_timeout(300)
        box = p.locator('input.rz2003-ed[data-ek="参数!E39"]'); box.fill("22"); box.press("Enter"); p.wait_for_timeout(400)   # +10% → +0.05 元/片
        cv = lambda n: p.locator("tr", has=p.locator("td:first-child", has_text=n)).locator("td.cv:visible").first.inner_text()
        self.assertEqual([cv("投料"), p.locator("tr.key td.cv:visible").nth(0).inner_text(), p.locator("tr.key td.cv:visible").nth(1).inner_text()], ["0.5500", "1.027", "1.161"])
        self.assertEqual((store["edits"]["参数!E39"]["v"], store["edits"]["参数!E39"]["d"]), (22, "2026-12-16"))
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
        # the state line stays in view beside any cell; the browser keeps this password apart from the site's
        p.set_viewport_size({"width": 1440, "height": 420}); p.evaluate("window.scrollTo(0, 700)"); p.wait_for_timeout(250)
        bar, state = p.locator(".rz2003-bar").bounding_box(), p.locator("#edState").bounding_box()
        self.assertTrue(bar["height"] - 1 <= state["y"] <= bar["height"] + 40, state)
        head = p.evaluate("[...document.querySelectorAll('.rz2003-tw.fit thead th')].find(x => x.offsetParent).getBoundingClientRect().top")
        self.assertGreaterEqual(head, p.locator(".rz2003-edbar").bounding_box()["y"] + p.locator(".rz2003-edbar").bounding_box()["height"] - 2)
        self.assertIn("各产品共改过 3 处，其中 2 处等下一次 12:30 写进模型", p.inner_text(".rz2003-edbar .cnt"))   # one of the three is in the model already
        p.set_viewport_size({"width": 1440, "height": 900})
        # bad input is refused and nothing is saved
        n = len(calls); box = p.locator('input.rz2003-ed[data-ek="工作表6!E34"]'); box.fill("abc"); box.press("Enter"); p.wait_for_timeout(300)
        self.assertIn("大于 0", p.inner_text("#edState")); self.assertEqual(len(calls), n)
        self.assertEqual(p.locator("input.rz2003-ed.bad").count(), 1); p.wait_for_timeout(2000); self.assertEqual(p.locator("input.rz2003-ed.bad").count(), 0)   # which one, for two seconds
        box = p.locator('input.rz2003-ed[data-ek="工作表6!E34"]'); box.fill("0"); box.press("Enter"); p.wait_for_timeout(300)
        self.assertIn("大于 0", p.inner_text("#edState")); self.assertEqual(len(calls), n)
        # the server refuses one: said on the page, the old number is back, nothing is shown as edited
        box = p.locator('input.rz2003-ed[data-ek="工作表6!E34"]'); box.fill("2000000"); box.press("Enter"); p.wait_for_timeout(500)
        self.assertIn("没保存上", p.inner_text("#edState")); self.assertNotIn("工作表6!E34", store["edits"]); self.assertEqual(p.locator("input.rz2003-ed.bad").get_attribute("data-ek"), "工作表6!E34")
        self.assertEqual(p.locator('input.rz2003-ed[data-ek="工作表6!E34"]').input_value(), "30")
        # back from the cloud after a reload, shown without editing mode
        p.reload(); p.wait_for_selector("#app:not([hidden])"); p.wait_for_timeout(600)
        self.assertEqual(est().replace("元/W", "").strip(), "0.6948")
        self.assertEqual(p.locator(".rz2003-edinfo").count(), 1)
        # undo: back to the model's number
        p.click("[data-edit]"); p.wait_for_timeout(300); p.click("[data-undo='工作表9!E48']"); p.wait_for_timeout(500)
        self.assertEqual(est().replace("元/W", "").strip(), "0.6881")
        self.assertEqual(store["edits"]["工作表9!E48"]["v"], 0.0039)
        self.assertEqual(p.errors, [])
        ctx2 = self.browser.new_context(); ctx2.route("https://ryanzzy-mcp.rtrtayj.workers.dev/cost/**", api)
        q = self.page(ctx=ctx2); q.goto(self.srv.url); self.unlock(q, GUEST)
        q.goto(self.srv.url + "#/p/module/topcon-183"); q.wait_for_timeout(300)
        self.assertEqual(q.locator("[data-edit]").count(), 0)   # a guest: no editing
        ctx.close(); ctx2.close()

    def test_chart_hover(self):
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
        box = p.locator("svg[data-chart]").first.bounding_box()
        p.mouse.move(box["x"] + box["width"] * 0.98, box["y"] + box["height"] * 0.5); p.wait_for_timeout(100)
        tip = p.locator(".rz2003-tip").first
        self.assertTrue(tip.is_visible())
        self.assertIn("2026-12-16", tip.inner_text())

    def test_model_against_smm_has_a_difference_chart(self):
        """ryantey2003 · our model and SMM's figure lie on top of each other, so their difference is one more chart around a zero
        line, over the days both have; the readout of the two-line chart prints the difference too"""
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/wafer/n-210"); p.wait_for_timeout(300)
        self.assertEqual(p.locator("[data-ctab]").all_inner_texts(), ["和 SMM 发布的成本比", "模型 − SMM 的差"])
        box = p.locator("svg[data-chart]:visible").bounding_box()
        p.mouse.move(box["x"] + box["width"] * 0.95, box["y"] + box["height"] * 0.5); p.wait_for_timeout(100)
        tip = p.locator(".rz2003-tip:visible"); self.assertIn("差（模型 − SMM）", tip.inner_text().replace("\n", "")); self.assertIn("−0.0100", tip.inner_text())
        self.assertLess(tip.bounding_box()["y"], box["y"] + 40)                       # over the chart, not under it
        p.click("[data-ctab$=':1']"); p.wait_for_timeout(200)
        self.assertEqual(p.locator("svg[data-chart] text.el:visible").all_text_contents(), ["-0.0100"])
        self.assertIn("0.0000", p.locator("svg[data-chart] text.ax:visible").all_text_contents())   # every difference is negative, zero is still drawn
        i = p.locator("[data-xl]:visible").nth(1).get_attribute("data-xl")
        with p.expect_download() as dl:
            p.click("[data-xl='%s']" % i)
        z = zipfile.ZipFile(dl.value.path())
        self.assertEqual("".join(z.read(n).decode() for n in z.namelist() if n.startswith("xl/worksheets/")).count("<v>-0.01</v>"), 2)
        self.assertEqual(p.errors, [])

    def test_structure_table_only_page_has_a_key_number(self):
        """ryantey2003 · a cell with nothing but a structure table opens with its cost on a card; 制造成本 is the dark row there"""
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/cell/bc"); p.wait_for_timeout(300)
        self.assertEqual(p.locator(".rz2003-kpi").count(), 1)
        for t in ("制造成本", "本周价格", "0.3100", "元/W", "2026-12-16"):
            self.assertIn(t, p.inner_text(".rz2003-kpi"))
        self.assertEqual(p.locator("tr.key td:first-child").all_inner_texts(), ["制造成本（元/W）"])
        self.assertIn("BC 电池片段（本周价格） · 元/W", p.inner_text("[data-ryantey2003=breakdown] .u"))
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)   # with a full cost in the table nothing else is dark
        self.assertEqual(p.locator("tr.key:visible td:first-child").all_inner_texts(), ["组件完全成本（元/W）", "总成本"])
        self.assertEqual(p.errors, [])

    def test_which_input_moved_this_week(self):
        """ryantey2003 · the daily cost table has a week's change beside yesterday's and a switch that leaves the rows that moved;
        the weekly view lists the prices that moved right under the chart, the biggest first"""
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
        day = lambda: p.locator("[data-ryantey2003=breakdown]").nth(1)
        self.assertIn("较一周前（12-09）", day().locator("thead").inner_text())
        self.assertEqual(day().locator("tr", has_text="电池片").locator("td").nth(4).inner_text(), "▼0.0100")
        self.assertEqual(day().locator("tr.key td").nth(4).inner_text(), "▼0.0070")
        self.assertTrue(day().locator("tr", has_text="人工").is_visible())
        self.assertEqual(p.inner_text(".rz2003-only"), "只看有变化的（2）"); p.click(".rz2003-only"); p.wait_for_timeout(200)
        self.assertFalse(day().locator("tr", has_text="人工").is_visible()); self.assertTrue(day().locator("tr", has_text="银浆").is_visible())
        # the first structure table has no week in its data: no such column, nothing hidden
        self.assertNotIn("一周前", p.locator("[data-ryantey2003=breakdown]").first.locator("thead").first.inner_text())
        week = p.locator("[data-ryantey2003=table]").first
        self.assertIn("本周动了 2 个价格", week.inner_text())
        self.assertEqual(week.locator("tbody tr:visible td:first-child").all_inner_texts(), ["测试银浆", "测试硅料"])
        self.assertLess(week.bounding_box()["y"], p.locator("[data-ryantey2003=breakdown]").first.bounding_box()["y"])
        week.locator("text=展开没动的 1 个价格").click(); p.wait_for_timeout(200)
        self.assertEqual(p.locator("[data-ryantey2003=table]").first.locator("tbody tr:visible").count(), 3)
        p.reload(); p.wait_for_selector("#app:not([hidden])"); p.wait_for_timeout(400)   # both choices are kept
        self.assertFalse(day().locator("tr", has_text="人工").is_visible()); self.assertEqual(p.locator("[data-ryantey2003=table]").first.locator("tbody tr:visible").count(), 3)
        self.assertEqual(p.errors, [])

    def test_excel_export(self):
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
        with p.expect_download() as dl:
            p.click("text=整页导出 Excel")
        path = dl.value.path()
        self.assertTrue(dl.value.suggested_filename.endswith("_" + RT2003 + ".xlsx"))
        z = zipfile.ZipFile(path)
        wb = z.read("xl/workbook.xml").decode()
        self.assertIn("说明", wb)
        self.assertGreaterEqual(wb.count("<sheet "), 6)
        xml = "".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.startswith("xl/worksheets/"))
        self.assertIn("<v>-0.0109</v>", xml)   # 要点: the week's estimate against last week's final figure
        self.assertIn(RT2003, z.read("docProps/core.xml").decode())
        self.assertIn("价格单位", xml); self.assertIn("元/千克", xml); self.assertIn("状态", xml)
        p.goto(self.srv.url + "#/p/wafer/n-183"); p.wait_for_timeout(300)            # two views: each sheet says which one it is from
        with p.expect_download() as dl:
            p.click("text=整页导出 Excel")
        with zipfile.ZipFile(dl.value.path()) as y:
            names = re.findall(r'<sheet name="([^"]+)"', y.read("xl/workbook.xml").decode())
        self.assertIn("日度·要点", names); self.assertIn("硅片表·要点", names); self.assertIn("日度·成本细则", names); self.assertIn("硅片表·成本细则", names)
        self.assertEqual(len(names), len(set(names))); self.assertTrue(all(len(n) <= 31 for n in names))
        p.goto(self.srv.url + "#/i"); p.wait_for_timeout(300)
        self.assertEqual(p.locator(".rz2003-input-row.up").count(), 1)  # 测试多晶硅指数 rose on the last day
        self.assertIn("▲", p.locator(".rz2003-input-row.up").inner_text())
        week = p.locator(".rz2003-input-row", has_text="测试周价").locator("td").all_inner_texts()
        self.assertEqual([x.strip() for x in week[4:6]], ["▼0.0100", "▼0.0100"])   # a weekly price: a week ago is the point before, not five points back
        # the answer first: how many follow SMM, how many carry the day before, which are weekly; the carried one is on top
        say = p.inner_text("[data-ryantey2003=inputs-answer]")
        self.assertIn("12-16：3 个价格里 2 个取到了 SMM 的数，1 个沿用上一天", say); self.assertIn("1 个是周度价（最新 12-11）", say)
        self.assertEqual([x.split("\t")[0] for x in p.locator(".rz2003-input-row").all_inner_texts()], ["测试银浆", "测试多晶硅指数", "测试周价"])
        self.assertIn("SMM 自动 · 周度", p.locator(".rz2003-input-row").nth(2).inner_text())
        # a price's chart opens under its own row; the next one replaces it; a second click closes it
        p.click("[data-input='0']"); p.wait_for_timeout(300)
        self.assertEqual(p.locator("#inputChart svg path.ln").count(), 1)
        under = "document.querySelector('#inputChart').closest('tr').previousElementSibling.dataset.input"
        self.assertEqual(p.evaluate(under), "0"); self.assertEqual(p.locator(".rz2003-input-row.on").count(), 1)
        p.click("[data-input='2']"); p.wait_for_timeout(300); self.assertEqual(p.evaluate(under), "2"); self.assertEqual(p.locator("#inputChart").count(), 1)
        p.click("[data-input='2']"); p.wait_for_timeout(200); self.assertEqual(p.locator("#inputChart, .rz2003-input-row.on").count(), 0)
        # what SMM has no price for: folded, with the products that use it
        p.click(".rz2003-manual summary"); p.wait_for_timeout(200)
        man = p.locator(".rz2003-manual tr", has_text="焊带"); self.assertEqual([x.strip() for x in man.locator("td").all_inner_texts()][:3], ["焊带", "单价", "100.07"])
        self.assertEqual(man.locator("a").get_attribute("href"), "#/p/module/topcon-183")
        self.assertEqual(p.locator(".rz2003-manual tr", has_text="铝边框").count(), 0)   # follows SMM: not in this list
        self.assertIn("持稳", p.inner_text("#view"))

    def test_product_without_cost_data(self):
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/inverter"); p.wait_for_timeout(300)               # the trade library's product: the map's 环节 it belongs to
        self.assertEqual(urllib.parse.unquote(p.url.split("#")[1]), "/c/pv/逆变器与支架")
        self.assertIn("还没有成本数据", p.inner_text("#view"))
        self.assertIn('ryanzzy-research/#/n/pv:bos"', p.inner_html("#view")); self.assertIn('ryanzzy-trade/#/p/inverter"', p.inner_html("#view"))
        p.goto(self.srv.url + "#/p/module/IND"); p.wait_for_timeout(300)
        self.assertIn("ryanzzy-trade/#/p/module/IND", p.inner_html("#view"))

    def test_theme_is_shared(self):
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        p.click("#themeBtn")
        t = p.evaluate("document.documentElement.dataset.theme")
        self.assertEqual(p.evaluate("localStorage.getItem('rz2003-theme')"), t)

    def test_quick_find_and_trail(self):
        """ryantey2003 · the box in the top bar jumps to a product or a model price here, and to whatever the knowledge and trade
        libraries listed in this tab (RZFIND, the same block in all three); pinned and lately opened pages follow along."""
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            self.assertIn("RZFIND v1", f.read())   # a new version goes to all three libraries
        ctx = self.browser.new_context(viewport={"width": 1440, "height": 900})
        p = self.page(ctx=ctx); p.goto(self.srv.url)
        p.evaluate("""() => { sessionStorage.setItem('rz2003-find-research', JSON.stringify({v: 1, kid: 'testkid00001', t: [['山东电力市场', '正式运行', '#/m/sd', 'geo', '电价']]}));
          sessionStorage.setItem('rz2003-find-trade', JSON.stringify({v: 1, kid: 'another-key', t: [['组件出口', '', '#/p/module', 'node', '']]})); }""")
        self.unlock(p)
        p.keyboard.press("/"); self.assertEqual(p.evaluate("document.activeElement.id"), "q")
        p.keyboard.type("183 组件"); p.wait_for_timeout(400)
        first = p.locator("#rzFind a").first
        self.assertIn("TOPCon 183 组件", first.inner_text()); self.assertIn("成本 ", first.inner_text())   # the home table's numbers, in the list
        self.assertEqual(p.locator("#rzFind a", has_text="组件出口").count(), 0)   # a list left under another data key is not read
        p.keyboard.press("Enter"); p.wait_for_timeout(500)   # nothing picked: the first row opens
        self.assertEqual(p.evaluate("location.hash"), "#/p/module/topcon-183")
        self.assertEqual(p.evaluate("document.getElementById('q').value"), "183 组件")
        pin = p.locator("#view .rz2003-head h1 .rz2003-pin"); pin.click()
        self.assertEqual(pin.get_attribute("aria-pressed"), "true")
        p.fill("#q", "山东"); p.wait_for_timeout(400)
        other = p.locator("#rzFind a", has_text="山东电力市场")
        self.assertEqual(other.get_attribute("href"), "https://ryanzy21.github.io/ryanzzy-research/#/m/sd")
        self.assertEqual(other.locator(".lb").inner_text(), "知")
        p.fill("#q", "测试银浆"); p.wait_for_timeout(400)
        self.assertIn("持稳", p.inner_text("#rzFind"))   # a model price SMM did not quote that day
        p.fill("#q", "储能系统"); p.wait_for_timeout(400); self.assertEqual(p.locator("#rzFind a[href='#/p/system']").count(), 1)   # a 环节 by the shared map's name
        p.fill("#q", "电力成本"); p.wait_for_timeout(400); self.assertIn("还没有成本数据", p.locator("#rzFind a[href='#/c/power']").inner_text())
        p.keyboard.press("Escape"); self.assertFalse(p.is_visible("#rzFind"))
        p.goto(self.srv.url + "#/p/silicon/553"); p.wait_for_timeout(300); p.goto(self.srv.url + "#/"); p.wait_for_timeout(400)
        trail = p.inner_text(".rz2003-trail")
        self.assertTrue(trail.find("常用") < trail.find("TOPCon 183 组件") < trail.find("最近看过") < trail.find("553# 工业硅成本"), trail)
        self.assertNotIn(RT2003, p.inner_text("body"))
        p.click("#lockBtn"); p.wait_for_timeout(1500)
        self.assertEqual(p.evaluate("Object.keys(sessionStorage).concat(Object.keys(localStorage)).filter(k => /find|trail/.test(k))"), [])
        self.assertEqual(p.errors, []); ctx.close()
        ph = self.page(390, 844); ph.goto(self.srv.url); self.unlock(ph)   # a phone: the box takes the bar's free width and the page does not scroll sideways
        ph.click("#q"); ph.keyboard.type("组件"); ph.wait_for_timeout(400)
        self.assertTrue(ph.is_visible("#rzFind")); self.assertLessEqual(ph.evaluate("document.documentElement.scrollWidth"), 391)
        self.assertLessEqual(ph.locator("#rzFind").bounding_box()["width"], 390)

    def test_numbers_units_and_narrow_tables(self):
        """ryantey2003 · no exponent form in a table, a price carries its unit, a two-column table is not stretched across the
        page, and a column prints one number of decimals"""
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
        cells = lambda n: [x.strip() for x in p.locator("tr", has=p.locator("td:first-child", has_text=n)).first.locator("td").all_inner_texts()]
        self.assertEqual(cells("焊带")[1:3], ["100.1", "0.00000123"])                    # was 1.23e-6
        self.assertFalse(p.evaluate("[...document.querySelectorAll('#view td')].some(x => /\\de[-+]\\d/.test(x.textContent))"))
        day = p.locator("[data-ryantey2003=breakdown]").nth(1)
        self.assertEqual(day.locator("tr", has_text="银浆").locator("td").nth(1).inner_text(), "9,800元/千克")
        self.assertEqual(day.locator("tr", has_text="电池片").locator(".pu").inner_text(), "元/W")
        right = [round(b["x"] + b["width"]) for b in (day.locator("tr", has_text=n).locator(".pu").bounding_box() for n in ("银浆", "电池片"))]
        self.assertEqual(right[0], right[1])                                             # the numbers still line up before their units
        p.click("text=展开没动的 1 个价格")
        for f in p.locator("details").all():
            f.locator("summary").click()
        p.wait_for_timeout(200)
        cap = p.locator("[data-ryantey2003=table]", has_text="分企业产能")
        self.assertEqual(cap.locator("td.num").all_inner_texts(), ["1,000", "950", "66"])   # every value whole: no 950.0
        self.assertLess(cap.locator(".rz2003-tw").bounding_box()["width"], 520)             # its own width, not the page's
        fin = p.locator("[data-ryantey2003=table]", has_text="各公司毛利率")
        self.assertEqual(fin.locator("td.num").all_inner_texts(), ["8.0", "-12.3"])          # a percentage: one decimal
        wk = p.locator("[data-ryantey2003=table]", has_text="本周动了")
        self.assertGreater(wk.locator(".rz2003-tw").bounding_box()["width"], 900)           # five columns keep the full width
        self.assertEqual(wk.locator("tr", has_text="测试电价").locator("td").nth(1).inner_text(), "0.4000")   # 0.4 元 beside 9,809 元: each its own
        self.assertEqual(p.errors, [])

    def test_table_heads_stay_in_view(self):
        """ryantey2003 · a table that fits its box has no sideways scroller, so its column heads stay under the top bar while
        the page scrolls; a table wider than its box (a phone) keeps the scroller"""
        p = self.page(1440, 420); p.goto(self.srv.url); self.unlock(p)
        self.assertIn("fit", p.get_attribute("#view .rz2003-tw", "class"))
        p.evaluate("window.scrollTo(0, 260)"); p.wait_for_timeout(200)
        top, bar = p.evaluate("[document.querySelector('.rz2003-sheet thead th').getBoundingClientRect().top, document.querySelector('.rz2003-bar').getBoundingClientRect().bottom]")
        self.assertLess(abs(top - bar), 1.5)                       # the head sits right under the bar, not scrolled away
        self.assertLess(p.evaluate("document.querySelector('.rz2003-sheet tr.sg th').getBoundingClientRect().top"), top)   # a segment title scrolls on
        self.assertLessEqual(p.evaluate("document.documentElement.scrollWidth"), 1441)
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
        tw = p.locator("[data-ryantey2003=breakdown] .rz2003-tw").first
        self.assertIn("fit", tw.get_attribute("class"))
        p.click("[data-tab$=':1']"); p.wait_for_timeout(100)           # the pane that was hidden is measured when it shows
        self.assertIn("fit", p.locator("[data-pane$=':1']").first.get_attribute("class"))
        self.assertEqual(p.errors, [])
        ph = self.page(390, 844); ph.goto(self.srv.url); self.unlock(ph)
        self.assertNotIn("fit", ph.get_attribute("#view .rz2003-tw", "class"))
        self.assertLessEqual(ph.evaluate("document.documentElement.scrollWidth"), 391)

    def test_choices_and_scroll_are_remembered(self):
        """ryantey2003 · the view, the chart, its span, opened groups, folds and directory segments are as he left them after a
        reload and on the next product; back / forward / reload return to the same height, a link opens at the top"""
        ctx = self.browser.new_context(viewport={"width": 1440, "height": 700})
        p = self.page(ctx=ctx); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/wafer/n-183"); p.wait_for_timeout(300)
        p.click("[data-view$=':day']"); p.click("[data-ctab$=':1']:visible"); p.click("[data-range$=':90']:visible")
        p.click(".rz2003-caret[data-fold=other]")
        state = lambda: (p.inner_text("[data-view][aria-selected=true]"), p.inner_text("[data-ctab][aria-selected=true]:visible"),
                         p.inner_text("[data-range][aria-pressed=true]:visible"))
        left = ("日度模型元/W", "利润", "3个月")
        self.assertEqual(self.folds(p), ["other"])                                  # one fold at a time
        self.assertEqual(state(), left)
        p.evaluate("window.scrollTo(0, 260)"); p.wait_for_timeout(400); y = p.evaluate("scrollY"); self.assertGreater(y, 100)
        p.reload(); p.wait_for_selector("#app:not([hidden])"); p.wait_for_timeout(400)
        self.assertEqual(state(), left); self.assertEqual(p.evaluate("scrollY"), y)
        self.assertEqual(self.folds(p), ["pv"])                                     # loaded afresh: the block of the page on screen
        p.goto("about:blank"); p.go_back(); p.wait_for_selector("#app:not([hidden])"); p.wait_for_timeout(400)   # another library and back
        self.assertEqual(state(), left); self.assertEqual(p.evaluate("scrollY"), y)
        p.evaluate("document.querySelector('#nav a[href=\"#/p/module\"]').click()"); p.wait_for_timeout(300)
        self.assertEqual(p.evaluate("scrollY"), 0)                                  # a link: from the top
        p.go_back(); p.wait_for_timeout(300); self.assertEqual(p.evaluate("scrollY"), y)
        p.go_forward(); p.wait_for_timeout(300); self.assertEqual(p.evaluate("scrollY"), 0)
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)     # another product: the same span, and a fold opened by hand stays open
        self.assertEqual(p.inner_text("[data-range][aria-pressed=true]:visible"), "3个月")
        p.click("details[data-more] >> nth=1 >> summary"); p.goto(self.srv.url + "#/p/system/bom"); p.wait_for_timeout(300)
        p.click("[data-foldg='t:电池']"); p.wait_for_timeout(200)
        p.reload(); p.wait_for_selector("#app:not([hidden])"); p.wait_for_timeout(400)
        self.assertEqual(p.get_attribute("[data-foldg='t:电池']", "aria-expanded"), "true")
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
        self.assertEqual(p.evaluate("[...document.querySelectorAll('details[data-more]')].map(d => d.open)"), [False, True, False])
        kept = p.evaluate("localStorage.getItem('rz2003-cost-ui') + sessionStorage.getItem('rz2003-cost-scroll')")
        self.assertNotIn("0.", kept)                                                # names and switches, no figure
        self.assertEqual(p.errors, []); ctx.close()

    SMALL_TEXT = """() => { const out = new Set(), w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let n; (n = w.nextNode());) { const e = n.parentElement; if (!n.textContent.trim() || !e.getClientRects().length || e.closest('.rz2003-tile, svg')) continue;
        const f = parseFloat(getComputedStyle(e).fontSize); if (f < 11.99) out.add((e.className || e.tagName) + ' ' + f.toFixed(1)); }
      return [...out]; }"""

    def test_no_text_under_12px(self):
        """ryantey2003 · chips, table heads, card date lines, units and notes keep 12px on a phone (root 13px) and on a laptop
        with browser bars (1440 x 780); only the Si / Li tiles of the logo are smaller. The waterfall is drawn at its real width."""
        for size in ((390, 844), (1440, 780)):
            p = self.page(*size); p.goto(self.srv.url)
            self.assertEqual(p.evaluate(self.SMALL_TEXT), [])                      # the lock screen
            self.unlock(p)
            for h in ("#/", "#/i", "#/c/pv", "#/c/power", "#/c/pv/" + urllib.parse.quote("设备"), "#/p/module", "#/p/module/topcon-183", "#/p/wafer/n-183", "#/p/system/bom"):
                p.goto(self.srv.url + h); p.wait_for_timeout(300)
                self.assertEqual(p.evaluate(self.SMALL_TEXT), [], "%s at %s" % (h, size))
            p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
            self.assertLess(p.evaluate("getComputedStyle(document.querySelector('.rz2003-tbl td')).fontSize.replace('px', '') * 1"), 15)   # a floor, not a bigger size
            fold = p.locator("details", has_text="从硅料到组件售价"); fold.locator("summary").click(); p.wait_for_timeout(300)
            svg = fold.locator("svg")
            self.assertEqual(svg.get_attribute("width"), str(round(svg.bounding_box()["width"])))   # one unit of the drawing is one pixel: 12px text is 12px
            self.assertLessEqual(p.evaluate("document.documentElement.scrollWidth"), size[0] + 1)
            self.assertEqual(p.errors, [])

    def test_big_screen_stays_compact(self):
        """ryantey2003 · on a 2560 screen the text stops growing at 17px, the page at 100rem, and the chart gets taller instead"""
        p = self.page(2560, 1440); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
        self.assertEqual(p.evaluate("getComputedStyle(document.documentElement).fontSize"), "17px")
        self.assertLessEqual(p.locator("#view").bounding_box()["width"], 1700)
        chart, table = p.locator("svg[data-chart]:visible").first.bounding_box(), p.locator(".rz2003-tw").first.bounding_box()
        self.assertTrue(380 <= chart["height"] <= 460, chart); self.assertLess(chart["width"], 1650)
        theme = p.locator("#themeBtn").bounding_box(); self.assertLess(abs(theme["x"] + theme["width"] - table["x"] - table["width"]), 2)   # the bar ends with the page
        self.assertEqual(p.errors, [])

    def test_capacity_and_output_live_in_the_knowledge_library(self):
        """ryantey2003 · Ryan, 2026-12-25: 产能产量 belongs in the knowledge library. The old page's address (links, 常用, 最近看过) goes there,
        and every segment that has capacity or output figures there links to them."""
        ctx = self.browser.new_context(); p = self.page(ctx=ctx)
        ctx.route("https://ryanzy21.github.io/**", lambda r: r.fulfill(status=200, content_type="text/html", body="<title>research</title>"))
        p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/silicon"); p.wait_for_timeout(300)
        link = p.locator("[data-ryantey2003=sections] a", has_text="产能产量")
        self.assertEqual(link.get_attribute("href"), "https://ryanzy21.github.io/ryanzzy-research/#/n/pv:silicon/cap")
        p.goto(self.srv.url + "#/p/system"); p.wait_for_timeout(300)                   # every 环节 has the four parts there now, this one too
        self.assertEqual(p.locator("[data-ryantey2003=sections] a", has_text="产能产量").get_attribute("href"), "https://ryanzy21.github.io/ryanzzy-research/#/n/ess:system/cap")
        self.assertEqual(p.locator("#view a[data-lib=trade]").count(), 0)              # the trade library has no page for a storage system
        p.goto(self.srv.url + "#/p/battery/capacity"); p.wait_for_url("https://ryanzy21.github.io/**", timeout=10000)
        self.assertEqual(p.url, "https://ryanzy21.github.io/ryanzzy-research/#/n/ess:cell/cap")
        self.assertEqual(p.errors, []); ctx.close()

    def test_phone_layout(self):
        p = self.page(390, 844); p.goto(self.srv.url); self.unlock(p)
        p.goto(self.srv.url + "#/p/module/topcon-183"); p.wait_for_timeout(300)
        self.assertLessEqual(p.evaluate("document.documentElement.scrollWidth"), 391)
        p.click("#menuBtn"); p.wait_for_timeout(300)
        self.assertTrue(p.is_visible("#nav"))
        size = lambda sel: p.locator(sel).first.bounding_box()                          # big enough for a finger
        self.assertGreaterEqual(size("#nav a")["height"], 44); self.assertGreaterEqual(size("#nav a.kid:visible")["height"], 44)
        self.assertGreaterEqual(size(".rz2003-caret")["width"], 44); self.assertGreaterEqual(size("#libs a")["height"], 40); self.assertGreaterEqual(size("#menuBtn")["height"], 44)
        p.goto(self.srv.url + "#/c/pv"); p.wait_for_timeout(300)                        # a 环节 is a card there, each number under its column's name, nothing to slide
        tb = p.locator("[data-ryantey2003=block]"); self.assertFalse(tb.locator("thead").is_visible())
        self.assertLessEqual(p.evaluate("(e => e.scrollWidth - e.clientWidth)(document.querySelector('.rz2003-blk'))"), 1)
        td = tb.locator("tr[data-row=wafer] td"); boxes = [td.nth(i).bounding_box() for i in range(2, 4)]
        self.assertEqual(boxes[0]["y"], boxes[1]["y"]); self.assertLess(boxes[0]["x"], boxes[1]["x"])
        self.assertEqual(td.evaluate_all("x => x.slice(2).map(e => getComputedStyle(e, '::before').content)"), ['"%s"' % x for x in ("成本", "较一周前", "现金成本", "SMM 价格", "利润")])
        p.goto(self.srv.url + "#/"); p.wait_for_timeout(300)                            # sliding the sheet sideways keeps the product names
        name = lambda: p.locator("tr[data-prod=n-183] td").first.bounding_box()["x"]
        x = name(); p.evaluate("document.querySelector('.rz2003-tw').scrollLeft = 250"); p.wait_for_timeout(200)
        self.assertLess(abs(name() - x), 1); self.assertLess(p.locator("tr[data-prod=n-183] td").nth(1).bounding_box()["x"], x)
        self.assertNotEqual(p.evaluate("getComputedStyle(document.querySelector('tr[data-prod=n-183] td')).backgroundColor"), "rgba(0, 0, 0, 0)")
        self.assertEqual(p.errors, [])

    def test_watermark(self):
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertGreater(html.count(RT2003), 10)
        p = self.page(); p.goto(self.srv.url); self.unlock(p)
        self.assertNotIn(RT2003, p.inner_text("body"))


if __name__ == "__main__":
    unittest.main()
