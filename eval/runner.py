"""评测脚手架（M4 接线，骨架先行）。

用法：
    python -m eval.runner --dataset eval/datasets/sample_qa.json

流程：加载固定问答集 → 逐条调本地 QA 接口 POST /api/qa/ask →
按 expected_keywords 命中率打分 → 输出单条明细与汇总。
每次改 prompt / 模型 / 检索参数后跑一遍，做回归，防止改坏。
"""

import argparse
import json
import sys

import httpx


def keyword_hit_rate(answer: str, expected_keywords: list) -> float:
    """关键词命中率：答案命中了几个期望关键词。"""
    if not expected_keywords:
        return 0.0
    hits = sum(1 for kw in expected_keywords if kw and kw in answer)
    return hits / len(expected_keywords)


def run_case(client: httpx.Client, base_url: str, case: dict) -> dict:
    """跑一条 case，返回明细。"""
    resp = client.post(
        f"{base_url}/api/qa/ask",
        json={"question": case["question"]},
        timeout=120,
    )
    resp.raise_for_status()
    answer = resp.json().get("answer", "")
    score = keyword_hit_rate(answer, case.get("expected_keywords", []))
    return {
        "id": case.get("id"),
        "question": case["question"],
        "score": round(score, 3),
        "answer_preview": answer[:120],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="KnowBase 评测脚手架")
    parser.add_argument("--dataset", default="eval/datasets/sample_qa.json")
    parser.add_argument("--base-url", default="http://localhost:8000")
    args = parser.parse_args()

    with open(args.dataset, encoding="utf-8") as f:
        dataset = json.load(f)

    results = []
    with httpx.Client() as client:
        for case in dataset:
            try:
                results.append(run_case(client, args.base_url, case))
            except Exception as e:  # noqa: BLE001 -- 评测脚本：单条失败记 0 分继续
                results.append(
                    {
                        "id": case.get("id"),
                        "question": case["question"],
                        "score": 0.0,
                        "error": str(e),
                    }
                )

    avg = sum(r["score"] for r in results) / len(results) if results else 0.0
    print(json.dumps({"avg_score": round(avg, 3), "cases": results}, ensure_ascii=False, indent=2))
    return 0 if avg >= 0.6 else 1


if __name__ == "__main__":
    sys.exit(main())
