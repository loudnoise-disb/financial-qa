"""
Tool 1: parse_question — 解析用户问题

解析问答请求，提取 domain、doc_ids、问题类型、语义焦点和检索关键词。
"""

import json
import re
import logging

from agents.llm import get_llm

logger = logging.getLogger(__name__)

# LLM 驱动的解析提示词
PARSE_PROMPT = """你是一个问题解析器。请分析用户的问题，提取结构化信息。

输入问题格式可能包含：
- 纯文本问题
- 带选项的多选题/单选题/判断题

请返回 JSON 格式：
{
    "question_type": "multi_choice | single_choice | true_false | open_ended",
    "answer_format": "multi | single | tf | text",
    "query_focus": ["问题关注的核心维度1", "维度2"],
    "options": {"A": "...", "B": "..."} 或 null,
    "retrieval_keywords": ["关键词1", "关键词2"]
}

要求：
1. query_focus: 将问题拆解为需要检索的语义维度（如"发行主体"、"发行规模"、"信用评级"）
2. retrieval_keywords: 从问题和选项中联合提取专有名词和关键术语
3. 关键词应包含：公司名、金额数字、评级、专业术语等
4. 只返回 JSON，不要其他文字"""


def parse_question(raw_question: str, options: dict = None) -> dict:
    """
    解析用户问题，提取结构化检索参数。

    支持两种模式：
    1. 结构化输入（来自数据集，已有 domain/doc_ids/options）
    2. 自由文本输入（来自 UI 对话）

    Args:
        raw_question: 原始问题文本
        options: 选项字典（可选，如 {"A": "...", "B": "..."}）

    Returns:
        {
            "question_type": str,
            "answer_format": str,
            "query_focus": list[str],
            "options": dict | None,
            "retrieval_keywords": list[str],
        }
    """
    # 构建完整的解析请求
    question_text = raw_question
    if options:
        options_text = '\n'.join(f"{k}. {v}" for k, v in sorted(options.items()))
        question_text = f"问题：{raw_question}\n\n选项：\n{options_text}"

    # 先用规则方法做快速提取
    rule_result = _rule_based_parse(raw_question, options)

    # 调用 LLM 做深度解析
    try:
        from agents.token_tracker import get_tracked_llm
        llm = get_tracked_llm(temperature=0.1, streaming=False, max_tokens=1000)
        prompt = [
            {'role': 'system', 'content': PARSE_PROMPT},
            {'role': 'user', 'content': question_text},
        ]
        response = llm.invoke(prompt)
        llm_result = _parse_llm_response(response.content)

        if llm_result:
            # 合并规则结果和 LLM 结果（LLM 结果优先，但补充规则提取的关键词）
            merged_keywords = list(set(
                llm_result.get('retrieval_keywords', []) +
                rule_result.get('retrieval_keywords', [])
            ))
            llm_result['retrieval_keywords'] = merged_keywords

            # 如果 LLM 没有提取到 query_focus，使用规则结果
            if not llm_result.get('query_focus'):
                llm_result['query_focus'] = rule_result.get('query_focus', [])

            return llm_result

    except Exception as e:
        logger.warning(f"LLM 解析失败，使用规则解析: {e}")

    return rule_result


def _rule_based_parse(question: str, options: dict = None) -> dict:
    """基于规则的问题解析（无需 LLM 调用）"""
    result = {
        'question_type': 'open_ended',
        'answer_format': 'text',
        'query_focus': [],
        'options': options,
        'retrieval_keywords': [],
    }

    # 判断题型
    if options:
        opt_keys = sorted(options.keys())
        if set(opt_keys) == {'A', 'B'} and all(
            '正确' in options[k] or '错误' in options[k] or
            '是' == options[k] or '否' == options[k] or
            '对' == options[k] or '不对' == options[k]
            for k in opt_keys
        ):
            result['question_type'] = 'true_false'
            result['answer_format'] = 'tf'
        elif '多选' in question or '哪些' in question or '正确的有' in question:
            result['question_type'] = 'multi_choice'
            result['answer_format'] = 'multi'
        else:
            result['question_type'] = 'single_choice'
            result['answer_format'] = 'single'

    # 提取关键词
    keywords = set()

    # 从问题中提取
    keywords.update(_extract_chinese_keywords(question))

    # 从选项中提取
    if options:
        for opt_text in options.values():
            keywords.update(_extract_chinese_keywords(opt_text))

    result['retrieval_keywords'] = list(keywords)

    # 提取 query_focus（语义维度）
    focus_patterns = {
        '发行主体': r'发行人|发行主体|公司名称',
        '发行规模': r'发行规模|发行金额|金额上限|发行总额',
        '信用评级': r'信用评级|主体评级|债项评级|评级',
        '中介机构': r'中介机构|承销商|受托管理人|审计机构|律师事务所',
        '利率': r'利率|票面利率|年利率|基准利率',
        '期限': r'期限|存续期|到期日',
        '营业收入': r'营业收入|收入|营收',
        '净利润': r'净利润|利润|盈利',
        '总资产': r'总资产|资产总额|资产',
        '负债率': r'负债率|资产负债率|杠杆',
        '保险费率': r'保费|费率|保险费率',
        '赔付': r'赔付|保险金|赔偿|给付',
        '监管要求': r'监管|规定|要求|合规|处罚',
    }

    all_text = question
    if options:
        all_text += ' ' + ' '.join(options.values())

    for focus_name, pattern in focus_patterns.items():
        if re.search(pattern, all_text):
            result['query_focus'].append(focus_name)

    return result


def _extract_chinese_keywords(text: str) -> list:
    """从中文文本中提取关键词（与 tools.py 中的逻辑一致）"""
    stop_chars = set('的了在我有和就不人都一一个上也说到要去你会着没看好自己这他她它')
    stop_words = {'请帮', '帮我', '查询', '分析', '总结', '什么', '如何', '哪些',
                  '这个', '那个', '怎么', '为什么', '可以', '是否', '需要',
                  '关于', '下列', '哪些', '描述', '准确', '正确', '错误',
                  '基于', '提供', '以下', '说法'}

    keywords = []

    # 按标点分割
    segments = re.split(r'[\s,.\?!;:\(\)\[\]\{\}<>]+', text)
    cn_puncts = '，。？！、；：""''（）【】《》'
    new_segments = []
    for seg in segments:
        for p in cn_puncts:
            seg = seg.replace(p, ' ')
        new_segments.extend(seg.split())

    for seg in new_segments:
        seg = seg.strip()
        if not seg:
            continue

        has_chinese = bool(re.search(r'[\u4e00-\u9fff]', seg))
        if has_chinese:
            cleaned = ''.join(c for c in seg if c not in stop_chars)
            if not cleaned:
                continue

            # 提取 2-4 字子串
            for n in (4, 3, 2):
                for i in range(len(cleaned) - n + 1):
                    substr = cleaned[i:i+n]
                    if substr not in stop_words:
                        keywords.append(substr)
        else:
            for word in seg.split():
                if len(word) >= 2:
                    keywords.append(word.lower())

    return keywords


def _parse_llm_response(content: str) -> dict | None:
    """解析 LLM 返回的 JSON"""
    # 尝试直接解析
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass

    # 尝试从 markdown 代码块中提取 JSON
    json_match = re.search(r'```(?:json)?\s*([\s\S]*?)```', content)
    if json_match:
        try:
            return json.loads(json_match.group(1))
        except json.JSONDecodeError:
            pass

    # 尝试找到第一个 { 和最后一个 }
    start = content.find('{')
    end = content.rfind('}')
    if start >= 0 and end > start:
        try:
            return json.loads(content[start:end+1])
        except json.JSONDecodeError:
            pass

    return None
