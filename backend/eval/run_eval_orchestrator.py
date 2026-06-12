#!/usr/bin/env python3
"""
全量评估脚本 — 基于 Orchestrator 三阶段流水线

完全按照 app.py 的实际执行逻辑运行：
  message_service → run_orchestrator()
    → 阶段一：parse_question()        (问题解析，LLM调用)
    → 阶段二：retrieve_documents()     (文档加载)
             + deep_read() × N        (深度阅读，每文档一次LLM调用)
             + _build_reading_report() (汇总ReadingReport)
    → 阶段三：get_tracked_llm().stream() (推理回答，LLM流式调用)

Token 通过 agents.token_tracker 全局追踪（TrackedChatOpenAI 自动记录）。

输出 answer.csv：
    qid	answer	prompt_tokens	completion_tokens	total_tokens
    summary		3627557	629	3628186
    fc_a_001	ACD	45320	1023	46343

用法：
    python eval/run_eval_orchestrator.py                     # 全量 100 题
    python eval/run_eval_orchestrator.py financial_contracts  # 指定领域
    python eval/run_eval_orchestrator.py -n 3                 # 每领域前 3 题
    python eval/run_eval_orchestrator.py -o answer.csv        # 指定输出
    python eval/run_eval_orchestrator.py -v                   # 详细输出
"""

import argparse
import csv
import json
import logging
import re
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import config

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%H:%M:%S',
)
logger = logging.getLogger(__name__)


# ── 核心：调用 run_orchestrator ────────────────────────────────

def run_question_via_orchestrator(
    question: str,
    domain: str,
    doc_ids: list[str],
    options: dict | None,
    answer_format: str,
    verbose: bool = False,
) -> tuple:
    """
    通过 Orchestrator 三阶段流水线回答一道题。

    完全复刻 message_service._stream_response() 中 use_orchestrator=True 的逻辑。

    Returns:
        (answer_str, prompt_tokens, completion_tokens, total_tokens)
    """
    from agents.orchestrator import run_orchestrator
    from agents.token_tracker import reset_usage, get_usage

    # 重置 token 计数器
    reset_usage()

    cancel_event = threading.Event()
    full_content = ''

    try:
        # 调用 run_orchestrator — 与 message_service 完全一致的调用方式
        for event_type, event_data in run_orchestrator(
            question=question,
            history=[],
            domain=domain,
            doc_ids=doc_ids,
            options=options,
            deep_thinking=verbose,
            cancel_event=cancel_event,
        ):
            if event_type == 'content':
                chunk = event_data.get('chunk', '')
                full_content += chunk
                if verbose:
                    print(chunk, end='', flush=True)
            elif event_type == 'thinking' and verbose:
                chunk = event_data.get('chunk', '')
                # thinking 输出不加入 answer
            elif event_type == 'sources':
                pass  # sources 不影响答案

        if verbose and full_content:
            print()  # 换行

    except Exception as e:
        logger.error(f"  Orchestrator 异常: {e}")

    # 获取 token 用量
    usage = get_usage()
    prompt_tokens = usage.get('prompt_tokens', 0)
    completion_tokens = usage.get('completion_tokens', 0)
    total_tokens = usage.get('total_tokens', 0)

    # 提取答案
    answer = extract_answer(full_content, answer_format)

    return (answer, prompt_tokens, completion_tokens, total_tokens)


# ── 答案提取 ──────────────────────────────────────────────────

def extract_answer(text: str, answer_format: str) -> str:
    """从模型回答中提取干净答案字符串"""
    if not text:
        return ''
    if answer_format == 'tf':
        return _extract_tf(text)
    return _extract_options(text)


def _extract_options(text: str) -> str:
    """提取选项答案，如 ACD"""
    patterns = [
        r'答案[：:]\s*([A-D]+)',
        r'正确答案[是为：:]+\s*([A-D]+)',
        r'选\s*([A-D]+)',
        r'答案[：:]\s*([A-D](?:[、,\s]+[A-D])*)',
    ]
    for p in patterns:
        m = re.search(p, text)
        if m:
            return ''.join(sorted(set(c for c in m.group(1) if c in 'ABCD')))

    # 逐选项判断
    verdict = {}
    for opt in 'ABCD':
        if re.search(rf'{opt}[.、：:\s]+[^。\n]*?(?:正确|对|是|符合|准确|成立)', text):
            verdict[opt] = True
        elif re.search(rf'{opt}[.、：:\s]+[^。\n]*?(?:错误|不对|否|不符|不准确|不成立)', text):
            verdict[opt] = False
    if verdict:
        return ''.join(sorted(k for k, v in verdict.items() if v))

    # 末尾搜索
    tail = text[-500:]
    m = re.search(r'\b([A-D]{2,4})\b', tail)
    if m:
        return ''.join(sorted(set(m.group(1))))

    return ''


def _extract_tf(text: str) -> str:
    """提取判断题答案 A=正确 B=错误"""
    m = re.search(r'答案[：:]\s*([AB])', text)
    if m:
        return m.group(1)
    for p, a in [
        (r'(?:该|此|以上)?(?:说法|描述|陈述|论断)?(?:是|为)?\s*正确', 'A'),
        (r'(?:该|此|以上)?(?:说法|描述|陈述|论断)?(?:是|为)?\s*错误', 'B'),
        (r'题干陈述正确', 'A'),
        (r'题干陈述错误', 'B'),
        (r'结论.*正确', 'A'),
        (r'结论.*错误', 'B'),
    ]:
        if re.search(p, text):
            return a
    return ''


# ── 全量评估 ──────────────────────────────────────────────────

def run_eval(
    domains: list[str] | None = None,
    max_questions: int | None = None,
    output_path: str | None = None,
    verbose: bool = False,
):
    if domains is None:
        domains = config.DOMAINS

    rows = []
    sum_p, sum_c, sum_t = 0, 0, 0
    errors = 0

    for domain in domains:
        qf = config.QUESTIONS_DIR / f'{domain}_questions.json'
        if not qf.exists():
            logger.warning(f"题目文件不存在: {qf}")
            continue
        with open(qf, 'r', encoding='utf-8') as f:
            questions = json.load(f)
        if max_questions:
            questions = questions[:max_questions]

        logger.info(f"\n{'='*50}")
        logger.info(f"评估: {domain} ({len(questions)} 题)")
        logger.info(f"模型: {config.OPENAI_MODEL}")
        logger.info(f"{'='*50}")

        for q in questions:
            qid = q['qid']
            logger.info(f"[{qid}] {q['question'][:60]}...")
            t0 = time.time()

            try:
                answer, pt, ct, tt = run_question_via_orchestrator(
                    question=q['question'],
                    domain=q['domain'],
                    doc_ids=q.get('doc_ids', []),
                    options=q.get('options'),
                    answer_format=q.get('answer_format', 'text'),
                    verbose=verbose,
                )
            except Exception as e:
                logger.error(f"  ✗ 失败: {e}")
                answer, pt, ct, tt = '', 0, 0, 0
                errors += 1

            elapsed = time.time() - t0
            rows.append((qid, answer, pt, ct, tt))
            sum_p += pt
            sum_c += ct
            sum_t += tt
            logger.info(f"  → {answer or '(空)'}, tokens={tt:,}, {elapsed:.1f}s")

    # 写 CSV
    if output_path is None:
        output_path = str(Path(__file__).resolve().parent.parent / 'answer.csv')

    with open(output_path, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f, delimiter='\t')
        w.writerow(['qid', 'answer', 'prompt_tokens', 'completion_tokens', 'total_tokens'])
        w.writerow(['summary', '', str(sum_p), str(sum_c), str(sum_t)])
        for qid, answer, pt, ct, tt in rows:
            w.writerow([qid, answer, str(pt), str(ct), str(tt)])

    logger.info(f"\n{'='*50}")
    logger.info(f"完成: {len(rows)} 题, 错误 {errors}")
    logger.info(f"Token: prompt={sum_p:,} completion={sum_c:,} total={sum_t:,}")
    logger.info(f"输出: {output_path}")


def main():
    p = argparse.ArgumentParser(description='全量评估 (Orchestrator 三阶段流水线)')
    p.add_argument('domains', nargs='*')
    p.add_argument('-n', '--max-questions', type=int)
    p.add_argument('-o', '--output')
    p.add_argument('-v', '--verbose', action='store_true')
    args = p.parse_args()

    config.ensure_dirs()
    run_eval(
        domains=args.domains or None,
        max_questions=args.max_questions,
        output_path=args.output,
        verbose=args.verbose,
    )


if __name__ == '__main__':
    main()
