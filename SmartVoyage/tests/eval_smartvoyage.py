"""
SmartVoyage 端到端自动化验收与性能评测脚本
覆盖：实时天气 / 火车票 / 机票 / 演唱会 / 租车 / 保险 / Milvus RAG / 缺失参数追问 / 多意图并发
统计：场景通过率、SSE 首字延迟 (TTFT P50/P95)、端到端响应延迟 (P50/P95)、Milvus 语义检索 Hit@1/Hit@3
"""
import json
import math
import os
import sys
import time
import urllib.request

BASE_URL = "http://127.0.0.1:8080"
MCP_TRIP_URL = "http://127.0.0.1:8003"


def clear_memory():
    req = urllib.request.Request(
        f"{BASE_URL}/api/memory/clear",
        data=b"{}",
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def stream_chat(message: str, timeout: int = 90) -> dict:
    payload = json.dumps({"message": message}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_URL}/api/chat/stream",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    ttft = None
    chunks = []
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line.startswith("data: "):
                continue
            data = line[6:]
            if data == "[DONE]":
                break
            try:
                obj = json.loads(data)
                chunk = obj.get("chunk", "")
                if chunk:
                    if ttft is None:
                        ttft = time.perf_counter() - t0
                    chunks.append(chunk)
            except json.JSONDecodeError:
                pass
    total = time.perf_counter() - t0
    return {
        "reply": "".join(chunks),
        "ttft": ttft if ttft is not None else total,
        "total": total,
    }


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * p / 100.0
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return s[int(k)]
    return s[f] + (s[c] - s[f]) * (k - f)


def check_case(reply: str, must_any_groups: list[list[str]], forbid: list[str] | None = None) -> tuple[bool, str]:
    if not reply.strip():
        return False, "empty reply"
    for bad in (forbid or []):
        if bad in reply:
            return False, f"matched forbidden keyword: {bad}"
    for group in must_any_groups:
        if not any(kw in reply for kw in group):
            return False, f"missing any of {group}"
    return True, "ok"


E2E_CASES = [
    # 1. 实时天气 (3)
    ("weather_bj", "天气", "北京明天天气怎么样", [["℃", "度", "气温"], ["晴", "阴", "云", "雨", "雪", "风", "天气"]], ["异常", "失败"]),
    ("weather_cd", "天气", "成都明天天气怎么样", [["℃", "度", "气温"], ["晴", "阴", "云", "雨", "雪", "风", "天气"]], ["异常", "失败"]),
    ("weather_sh", "天气", "查询上海后天的天气", [["℃", "度", "气温"], ["晴", "阴", "云", "雨", "雪", "风", "天气"]], ["异常", "失败"]),
    # 2. 火车票 (3)
    ("train_bj_cd", "火车票", "查询2026年5月1日北京到成都的火车票", [["G351", "G349", "G89", "G557", "G327", "D19"]], ["异常"]),
    ("train_seat", "火车票", "帮我查2026-05-01北京到成都的二等座火车票", [["二等座"], ["G351", "G349", "G89", "G557", "G327", "D19"]], ["异常"]),
    ("train_empty", "边界拒答", "查询2026年5月1日北京到上海的火车票", [["未找到", "暂无", "没有", "无相关"]], ["G351", "G349"]),
    # 3. 机票 (2)
    ("flight_bj_cd", "机票", "查询2026年5月1日北京到成都的机票", [["航班", "CA", "MU", "3U", "CZ", "HU"], ["元", "价格", "票价"]], ["异常"]),
    ("flight_cabin", "机票", "2026-05-01北京飞成都经济舱机票", [["经济舱"], ["元", "价格", "票价"]], ["异常"]),
    # 4. 演唱会 (2)
    ("concert_xzq", "演唱会", "2026年5月1日成都有哪些薛之谦的演唱会", [["薛之谦"]], ["异常"]),
    ("concert_dzq", "演唱会", "2026-05-01成都邓紫棋演唱会门票", [["邓紫棋"]], ["异常"]),
    # 5. 租车与保险 (3)
    ("car_cd", "租车", "2026年5月1日在成都租车，成都还车", [["租车", "车型", "SUV", "经济型", "豪华型", "MPV"], ["元"]], ["异常"]),
    ("car_suv", "租车", "2026-05-01成都租一辆SUV，成都还车", [["SUV", "suv"]], ["异常"]),
    ("insurance", "保险", "查询综合型旅行保险产品", [["综合"], ["保险", "保障", "元"]], ["异常"]),
    # 6. Milvus RAG 旅游团 (3)
    ("rag_snow", "旅游团RAG", "推荐一个可以看雪山的旅游团，不限出发城市，2026年5月1日出发", [["珠峰", "香格里拉", "稻城", "雪山", "拉萨"]], ["异常"]),
    ("rag_food", "旅游团RAG", "推荐适合美食爱好者吃火锅和小吃的旅游团，不限出发地，2026-05-01出发", [["成都", "美食"]], ["异常"]),
    ("rag_beach", "旅游团RAG", "推荐海边度假潜水看珊瑚的旅游团，不限出发地，2026-05-01出发", [["三亚", "亚龙湾", "海口"]], ["异常"]),
    # 7. 缺失必要参数主动追问 (2)
    ("clarify_train", "追问消歧", "帮我查一下火车票", [["出发", "到达", "日期", "请问", "提供", "目的地"]], []),
    ("clarify_flight", "追问消歧", "我想买机票", [["出发", "到达", "日期", "请问", "提供", "目的地"]], []),
    # 8. 多意图并发协同 (2)
    ("multi_train_weather", "多意图协同", "查询2026年5月1日北京到成都的火车票，顺便查一下成都明天的天气", [["G351", "G349", "G89", "G557", "G327", "D19"], ["℃", "度", "气温", "天气"]], ["异常"]),
    ("multi_concert_car", "多意图协同", "帮我查2026年5月1日成都邓紫棋演唱会门票，并推荐一个成都租车方案（2026年5月1日成都取还）", [["邓紫棋"], ["租车", "SUV", "经济型", "车型", "元/天"]], ["异常"]),
]

RAG_CASES = [
    ("我想去一个有雪山的地方，最好能看日出", ["XZ002", "YN002", "SC002"]),
    ("适合亲子游的短途旅行", ["BJ002", "GL002", "SH001"]),
    ("美食之旅，想吃火锅和特色小吃", ["SC003", "SC001", "CQ001"]),
    ("海边度假，潜水看珊瑚", ["HN001", "HN002"]),
    ("文化古迹，想看兵马俑和古城墙", ["XA001", "XA002"]),
    ("想看西湖美景和江南古镇", ["SH002"]),
]


def eval_milvus_rag() -> dict:
    hit1 = 0
    hit3 = 0
    details = []
    for query, expected_ids in RAG_CASES:
        payload = json.dumps({"query_text": query}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{MCP_TRIP_URL}/tools/query_tour_group",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            outer = json.loads(resp.read().decode("utf-8"))
        inner = json.loads(outer["content"][0]["text"])
        ids = [item["tour_id"] for item in inner.get("data", [])]
        is_h1 = bool(ids) and ids[0] in expected_ids
        is_h3 = any(tid in expected_ids for tid in ids[:3])
        hit1 += int(is_h1)
        hit3 += int(is_h3)
        details.append({"query": query, "top3": ids[:3], "expected": expected_ids, "hit1": is_h1, "hit3": is_h3})
    return {
        "total": len(RAG_CASES),
        "hit1": hit1,
        "hit3": hit3,
        "hit1_rate": round(hit1 / len(RAG_CASES) * 100, 1),
        "hit3_rate": round(hit3 / len(RAG_CASES) * 100, 1),
        "details": details,
    }


def main():
    print("=== 1. Milvus RAG 语义检索评测 ===", flush=True)
    rag_res = eval_milvus_rag()
    print(f"RAG Hit@1: {rag_res['hit1']}/{rag_res['total']} ({rag_res['hit1_rate']}%) | Hit@3: {rag_res['hit3']}/{rag_res['total']} ({rag_res['hit3_rate']}%)", flush=True)

    print("\n=== 2. 20 场景端到端 SSE 评测 ===", flush=True)
    results = []
    ttfts = []
    totals = []
    passed = 0

    for idx, (cid, cat, msg, must_any, forbid) in enumerate(E2E_CASES, 1):
        clear_memory()
        try:
            res = stream_chat(msg)
            ok, reason = check_case(res["reply"], must_any, forbid)
            ttfts.append(res["ttft"])
            totals.append(res["total"])
            passed += int(ok)
            status = "PASS" if ok else f"FAIL ({reason})"
            print(f"[{idx:02d}/20] {cid:20s} ({cat}) -> {status} | TTFT={res['ttft']:.2f}s Total={res['total']:.2f}s", flush=True)
            results.append({
                "id": cid,
                "category": cat,
                "query": msg,
                "passed": ok,
                "reason": reason,
                "ttft": round(res["ttft"], 3),
                "total": round(res["total"], 3),
                "reply_preview": res["reply"][:180],
            })
        except Exception as e:
            print(f"[{idx:02d}/20] {cid:20s} ({cat}) -> ERROR: {e}", flush=True)
            results.append({"id": cid, "category": cat, "query": msg, "passed": False, "reason": str(e)})

    clear_memory()

    summary = {
        "e2e_total": len(E2E_CASES),
        "e2e_passed": passed,
        "e2e_pass_rate": round(passed / len(E2E_CASES) * 100, 1),
        "ttft_p50": round(percentile(ttfts, 50), 2),
        "ttft_p95": round(percentile(ttfts, 95), 2),
        "total_p50": round(percentile(totals, 50), 2),
        "total_p95": round(percentile(totals, 95), 2),
        "rag": rag_res,
        "cases": results,
    }

    report_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eval_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print("\n=== 评测汇总 ===", flush=True)
    print(f"E2E 通过率: {passed}/{len(E2E_CASES)} ({summary['e2e_pass_rate']}%)", flush=True)
    print(f"SSE 首字延迟 TTFT: P50={summary['ttft_p50']}s / P95={summary['ttft_p95']}s", flush=True)
    print(f"端到端总延迟 Total: P50={summary['total_p50']}s / P95={summary['total_p95']}s", flush=True)
    print(f"报告已保存: {report_path}", flush=True)


if __name__ == "__main__":
    main()
