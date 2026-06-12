#!/usr/bin/env python3
"""
全量评估脚本 — 输出 answer.csv（含 Token 消耗统计）

输出格式：
    qid,answer,prompt_tokens,completion_tokens,total_tokens
    summary,,3627557,629,3628186
    fc_a_001,ACD,45320,1023,46343
    ...

用法：
    python eval/run_eval.py                           # 全量评估
    python eval/run_eval.py financial_contracts        # 指定领域
    python eval/run_eval.py -n 3                       # 每领域前 3 题
    python eval/run_eval.py -o answer.csv              # 指定输出路径
    python eval/run_eval.py -v                         # 详细输出
"""

import argparse
import csv
import json
import logging
import re
import sys
import time
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import config
from agents.orchestrator import run_orchestrator

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%H:%M:%S',
)
logger = logging.getLogger(__name__)


# ── 答案提取（输出干净字母串）──────────────────────────────

def extract_answer(response_text: str, answer_format: str) -> str:
    """
    从模型回答中提取干净的答案字符串。

    Returns:
        如 "ACD", "B", "A" 等（字母按序排列无空格）
    """
    if not response_text:
        return ''

    if answer_format == 'tf':
        return _extract_tf_answer(response_text)

    # 多选/单选：提取字母组合
    return _extract_option_answer(response_text)


def _extract_option_answer(text: str) -> str:
    """从回答中提取选项答案"""
    patterns = [
        r'答案[：:]\s*([A-D]+)',
        r'正确答案[是为：:]+\s*([A-D]+)',
        r'选\s*([A-D]+)',
        r'答案[：:]\s*([A-D](?:[、,\s]+[A-D])*)',
        r'选项\s*([A-D](?:[、,\s]+[A-D])*)\s*(?:正确|是)',
    ]

    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            raw = match.group(1)
            options = sorted(set(c for c in raw if c in 'ABCD'))
            return ''.join(options)

    # 宽松匹配：逐选项判断
    verdict_map = {}
    for opt in 'ABCD':
        p_correct = rf'{opt}[.、：:\s]+[^。\n]*?(?:正确|对|是|符合|准确|成立)'
        p_wrong = rf'{opt}[.、：:\s]+[^。\n]*?(?:错误|不对|否|不符|不准确|不成立)'
        if re.search(p_correct, text):
            verdict_map[opt] = True
        elif re.search(p_wrong, text):
            verdict_map[opt] = False

    if verdict_map:
        return ''.join(sorted(k for k, v in verdict_map.items() if v))

    # 最后尝试：在文本末尾找连续的字母组合
    tail = text[-200:]
    match = re.search(r'\b([A-D]{2,4})\b', tail)
    if match:
        options = sorted(set(match.group(1)))
        return ''.join(options)

    return ''


def _extract_tf_answer(text: str) -> str:
    """从回答中提取判断题答案（A=正确, B=错误）"""
    # 先尝试直接提取 "答案：X"
    match = re.search(r'答案[：:]\s*([AB])', text)
    if match:
        return match.group(1)

    patterns = [
        (r'(?:该|此|以上)?(?:说法|描述|陈述|论断)?(?:是|为)?\s*正确', 'A'),
        (r'(?:该|此|以上)?(?:说法|描述|陈述|论断)?(?:是|为)?\s*错误', 'B'),
        (r'说法正确', 'A'),
        (r'说法错误', 'B'),
        (r'结论[：:]\s*(?:该说法)?正确', 'A'),
        (r'结论[：:]\s*(?:该说法)?错误', 'B'),
        (r'题干陈述为?正确', 'A'),
        (r'题干陈述为?错误', 'B'),
    ]

    for pattern, answer in patterns:
        if re.search(pattern, text):
            return answer

    return ''


# ── 单题评估（含 Token 追踪）──────────────────────────────

def run_single_question(question_data: dict, verbose: bool = False) -> dict:
    """
    运行单道题目，追踪 Token 消耗。

    Returns:
        {'qid': str, 'answer': str, 'prompt_tokens': int,
         'completion_tokens': int, 'total_tokens': int,
         'elapsed': float, 'status': str}
    """
    qid = question_data['qid']
    domain = question_data['domain']
    question = question_data['question']
    options = question_data.get('options')
    doc_ids = question_data.get('doc_ids', [])
    answer_format = question_data.get('answer_format', 'text')

    logger.info(f"[{qid}] {question[:60]}...")

    # Token 追踪
    from agents.token_tracker import reset_usage, get_usage

    full_content = ''
    cancel_event = threading.Event()
    start_time = time.time()
    reset_usage()

    try:
        for event_type, event_data in run_orchestrator(
            question=question,
            history=[],
            domain=domain,
            doc_ids=doc_ids,
            options=options,
            deep_thinking=False,
            cancel_event=cancel_event,
        ):
            if event_type == 'content':
                full_content += event_data.get('chunk', '')
            elif event_type == 'thinking' and verbose:
                print(event_data.get('chunk', ''), end='', flush=True)

        # 从 tracker 获取 token 用量
        usage = get_usage()
        prompt_tokens = usage['prompt_tokens']
        completion_tokens = usage['completion_tokens']
        total_tokens = usage['total_tokens']

    except Exception as e:
        logger.error(f"[{qid}] 运行失败: {e}")
        return {
            'qid': qid,
            'answer': '',
            'prompt_tokens': 0,
            'completion_tokens': 0,
            'total_tokens': 0,
            'elapsed': time.time() - start_time,
            'status': 'error',
            'error': str(e),
        }

    elapsed = time.time() - start_time

    if verbose:
        print()

    # 提取答案
    answer = extract_answer(full_content, answer_format)

    result = {
        'qid': qid,
        'answer': answer,
        'prompt_tokens': prompt_tokens,
        'completion_tokens': completion_tokens,
        'total_tokens': total_tokens,
        'elapsed': elapsed,
        'status': 'ok',
    }

    logger.info(f"  → 答案: {answer or '(空)'}, tokens: {total_tokens}, 耗时: {elapsed:.1f}s")

    if verbose and full_content:
        logger.info(f"  回答片段: {full_content[:200]}...")

    return result


# ── 全量评估 + CSV 输出 ────────────────────────────────────

def run_eval(
    domains: list[str] = None,
    max_questions: int = None,
    verbose: bool = False,
    output_path: str = None,
):
    """运行全量评估并输出 CSV"""
    if domains is None:
        domains = config.DOMAINS

    all_results = []
    total_prompt = 0
    total_completion = 0
    total_tokens = 0
    errors = 0

    for domain in domains:
        questions_file = config.QUESTIONS_DIR / f'{domain}_questions.json'
        if not questions_file.exists():
            logger.warning(f"题目文件不存在: {questions_file}")
            continue

        with open(questions_file, 'r', encoding='utf-8') as f:
            questions = json.load(f)

        if max_questions:
            questions = questions[:max_questions]

        logger.info(f"\n{'='*50}")
        logger.info(f"评估: {domain} ({len(questions)} 题)")
        logger.info(f"{'='*50}")

        for q_data in questions:
            result = run_single_question(q_data, verbose)
            all_results.append(result)

            total_prompt += result['prompt_tokens']
            total_completion += result['completion_tokens']
            total_tokens += result['total_tokens']

            if result['status'] == 'error':
                errors += 1

    # 输出 CSV
    if output_path is None:
        output_path = str(config.BASE_DIR / 'answer.csv')

    _write_csv(output_path, all_results, total_prompt, total_completion, total_tokens)

    # 汇总日志
    logger.info(f"\n{'='*50}")
    logger.info(f"评估完成")
    logger.info(f"{'='*50}")
    logger.info(f"总题数: {len(all_results)}")
    logger.info(f"错误: {errors}")
    logger.info(f"Token 消耗: prompt={total_prompt:,} completion={total_completion:,} total={total_tokens:,}")
    logger.info(f"结果已保存: {output_path}")

    return all_results


def _write_csv(
    output_path: str,
    results: list[dict],
    total_prompt: int,
    total_completion: int,
    total_tokens: int,
):
    """写入 answer.csv"""
    with open(output_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f, delimiter='\t')
        # 表头
        writer.writerow(['qid', 'answer', 'prompt_tokens', 'completion_tokens', 'total_tokens'])
        # summary 行
        writer.writerow(['summary', '', str(total_prompt), str(total_completion), str(total_tokens)])
        # 每道题
        for r in results:
            writer.writerow([
                r['qid'],
                r['answer'],
                str(r['prompt_tokens']),
                str(r['completion_tokens']),
                str(r['total_tokens']),
            ])


def main():
    parser = argparse.ArgumentParser(description='全量评估 — 输出 answer.csv')
    parser.add_argument('domains', nargs='*', help='要评估的领域')
    parser.add_argument('-n', '--max-questions', type=int, help='每个领域最多题数')
    parser.add_argument('-v', '--verbose', action='store_true', help='详细输出')
    parser.add_argument('-o', '--output', default=None, help='CSV 输出路径 (默认 answer.csv)')

    args = parser.parse_args()

    config.ensure_dirs()

    domains = args.domains if args.domains else None
    run_eval(
        domains=domains,
        max_questions=args.max_questions,
        verbose=args.verbose,
        output_path=args.output,
    )


if __name__ == '__main__':
    main()
