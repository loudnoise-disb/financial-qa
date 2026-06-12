#!/usr/bin/env python3
"""
全量评估脚本 — OpenAI SDK 直连版

直接使用 openai SDK 调用 DashScope API，原生支持 response.usage 统计 Token。
不依赖 LangChain，确保 token 计数精确。

输出 answer.csv：
    qid	answer	prompt_tokens	completion_tokens	total_tokens
    summary		3627557	629	3628186
    fc_a_001	ACD	45320	1023	46343

用法：
    python eval/run_eval_direct.py                     # 全量 100 题
    python eval/run_eval_direct.py financial_contracts  # 指定领域
    python eval/run_eval_direct.py -n 3                 # 每领域前 3 题
    python eval/run_eval_direct.py -o answer.csv        # 指定输出
    python eval/run_eval_direct.py -v                   # 详细输出
"""

import argparse
import csv
import json
import logging
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from openai import OpenAI
from config import config

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%H:%M:%S',
)
logger = logging.getLogger(__name__)

# ── OpenAI Client ─────────────────────────────────────────────

client = OpenAI(
    api_key=config.OPENAI_API_KEY,
    base_url=config.OPENAI_BASE_URL,
)

MODEL = config.OPENAI_MODEL


# ── 文档加载 ──────────────────────────────────────────────────

def load_doc(domain: str, doc_id: str) -> dict | None:
    """从 store/parsed/{domain}/{doc_id}.json 加载文档"""
    path = config.PARSED_DIR / domain / f'{doc_id}.json'
    if not path.exists():
        return None
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def build_context(doc: dict, max_chunks: int = 30) -> str:
    """将文档 chunks 拼接为上下文文本"""
    chunks = doc.get('chunks', [])[:max_chunks]
    parts = []
    for c in chunks:
        idx = c.get('chunk_index', '?')
        section = c.get('section', '')
        content = c.get('content', '')
        header = f"[块{idx}]"
        if section:
            header += f" {section}"
        parts.append(f"{header}\n{content}")
    return '\n\n'.join(parts)


# ── LLM 调用（返回 content + usage）──────────────────────────

def llm_call(messages: list, temperature: float = 0.3, max_tokens: int = 32768) -> tuple:
    """
    调用 LLM，返回 (content, prompt_tokens, completion_tokens, total_tokens)
    """
    resp = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    content = resp.choices[0].message.content or ''
    u = resp.usage
    return content, u.prompt_tokens, u.completion_tokens, u.total_tokens


# ── 三阶段流水线 ──────────────────────────────────────────────

def run_question(
    question: str,
    domain: str,
    doc_ids: list[str],
    options: dict | None,
    answer_format: str,
) -> tuple:
    """
    运行三阶段流水线回答一道题。

    Returns:
        (answer_str, prompt_tokens, completion_tokens, total_tokens)
    """
    total_prompt = 0
    total_completion = 0
    total_total = 0

    # ── 阶段一：加载文档 ──
    doc_contexts = {}
    for did in doc_ids:
        doc = load_doc(domain, did)
        if doc:
            doc_contexts[did] = build_context(doc)
        else:
            logger.warning(f"  ⚠ 文档未找到: {did}")

    if not doc_contexts:
        return ('', 0, 0, 0)

    # ── 阶段二：深度阅读 — 按维度提取结构化发现 ──
    options_text = ''
    if options:
        options_text = '\n选项：\n' + '\n'.join(f'{k}. {v}' for k, v in sorted(options.items()))

    reading_parts = []
    for did, ctx in doc_contexts.items():
        read_prompt = f"""你是一个金融文档分析助手。请阅读以下文档，并针对问题提取关键信息。

问题：{question}{options_text}

文档 {did} 内容：
{ctx}

请按以下 JSON 格式输出发现：
{{"findings": [{{"aspect": "维度", "evidence": "原文证据", "confidence": "high/medium/low"}}]}}
只返回 JSON。"""

        content, pt, ct, tt = llm_call(
            messages=[{'role': 'user', 'content': read_prompt}],
            temperature=0.2,
            max_tokens=32768,
        )
        total_prompt += pt
        total_completion += ct
        total_total += tt
        reading_parts.append(f"--- 文档 {did} 的分析 ---\n{content}")

    reading_report = '\n\n'.join(reading_parts)

    # ── 阶段三：推理回答 ──
    if options:
        opts_block = '\n'.join(f'{k}. {v}' for k, v in sorted(options.items()))
        answer_prompt = f"""你是一个专业的金融文档问答助手。基于以下分析报告，对多选题逐选项验证并给出答案。

分析报告：
{reading_report}

问题：{question}

选项：
{opts_block}

请逐选项分析，最后以"答案：XXX"格式给出正确答案（如"答案：ACD"）。"""
    else:
        answer_prompt = f"""你是一个专业的金融文档问答助手。基于以下分析报告回答问题。

分析报告：
{reading_report}

问题：{question}

请给出准确、有证据支撑的回答。"""

    content, pt, ct, tt = llm_call(
        messages=[{'role': 'user', 'content': answer_prompt}],
        temperature=0.5,
        max_tokens=32768,
    )
    total_prompt += pt
    total_completion += ct
    total_total += tt

    # 提取答案
    answer = extract_answer(content, answer_format)

    return (answer, total_prompt, total_completion, total_total)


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
    tail = text[-300:]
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
        logger.info(f"{'='*50}")

        for q in questions:
            qid = q['qid']
            logger.info(f"[{qid}] {q['question'][:60]}...")
            t0 = time.time()

            try:
                answer, pt, ct, tt = run_question(
                    question=q['question'],
                    domain=q['domain'],
                    doc_ids=q.get('doc_ids', []),
                    options=q.get('options'),
                    answer_format=q.get('answer_format', 'text'),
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
    p = argparse.ArgumentParser(description='全量评估 (OpenAI SDK 直连)')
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
