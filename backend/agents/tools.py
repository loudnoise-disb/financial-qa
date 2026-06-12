"""
检索工具

从 storage/parsed/ 目录中检索与用户问题相关的文档内容。
初期使用关键词匹配，后续可接入向量检索。
"""

import json
import os
from pathlib import Path
from config import config


def retrieve_documents(query: str, file_ids: list[str] = None) -> list[dict]:
    """
    检索与用户问题相关的文档内容。

    Args:
        query: 用户问题
        file_ids: 指定的文件 ID 列表（可选，限制检索范围）

    Returns:
        相关文档片段列表，每条包含 content 和 source 信息
    """
    parsed_dir = config.PARSED_DIR
    if not parsed_dir.exists():
        return []

    results = []
    query_keywords = _extract_keywords(query)

    # 遍历所有解析后的 JSON 文件
    for json_path in parsed_dir.glob('*.json'):
        file_id = json_path.stem

        # 如果指定了 file_ids，只检索指定的文件
        if file_ids and file_id not in file_ids:
            continue

        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                doc_data = json.load(f)
        except (json.JSONDecodeError, IOError):
            continue

        doc_name = doc_data.get('文档名称', json_path.name)
        sections = doc_data.get('文档内容', [])

        for section in sections:
            content = section.get('内容', '')
            summary = section.get('关键摘要', '')
            table = section.get('表格', '')
            full_text = f"{content} {summary} {table}"

            # 关键词匹配评分
            score = _calculate_relevance(query_keywords, full_text)

            if score > 0:
                results.append({
                    'content': full_text.strip(),
                    'table': table,
                    'score': score,
                    'source': {
                        'doc': doc_name,
                        'page': _safe_int(section.get('页码')),
                        'fileId': file_id,
                        'clause': section.get('条款编号', ''),
                    }
                })

    # 按相关性分数降序排列
    results.sort(key=lambda x: x['score'], reverse=True)

    # 返回前 20 条最相关的结果
    return results[:20]


def _extract_keywords(query: str) -> list[str]:
    """
    从查询中提取关键词，针对中文文本优化。

    策略：
    1. 按标点/空格分割得到粗粒度短语
    2. 对中文短语提取 2-4 字的有意义子串（覆盖金融术语）
    3. 保留英文单词原样
    """
    import re

    # 停用字/词
    stop_chars = set('的了在我有和就不人都一一个上也说到要去你会着没看好自己这他她它')
    stop_words = {'请帮', '帮我', '查询', '分析', '总结', '什么', '如何', '哪些',
                  '这个', '那个', '怎么', '为什么', '可以', '是否', '需要',
                  '请帮我', '能不能', '帮我总结', '帮我查询', '帮我分析',
                  'the', 'a', 'an', 'is', 'are', 'was', 'were', 'what', 'how',
                  'please', 'help', 'me', 'with'}

    keywords = set()

    # 第一步：按标点和空格粗分割
    segments = re.split(r'[\s,.\?!;:\(\)\[\]\{\}<>]+', query)
    # 额外按中文标点分割
    cn_puncts = '，。？！、；：""''（）【】《》'
    new_segments = []
    for seg in segments:
        for p in cn_puncts:
            seg = seg.replace(p, ' ')
        new_segments.extend(seg.split())
    segments = new_segments

    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue

        # 判断是否包含中文字符
        has_chinese = bool(re.search(r'[\u4e00-\u9fff]', seg))

        if has_chinese:
            # 去除停用字
            cleaned = ''.join(c for c in seg if c not in stop_chars)
            if not cleaned:
                continue

            # 提取 2-4 字子串（覆盖大多数中文金融术语）
            for n in (4, 3, 2):
                for i in range(len(cleaned) - n + 1):
                    substr = cleaned[i:i+n]
                    if substr not in stop_words:
                        keywords.add(substr)
        else:
            # 英文/数字：按空格分割，保留长度 >= 2 的词
            for word in seg.split():
                if len(word) >= 2 and word.lower() not in stop_words:
                    keywords.add(word.lower())

    return list(keywords)


def _calculate_relevance(keywords: list[str], text: str) -> float:
    """
    计算文本与关键词的相关性分数。
    对中文子串匹配和英文单词匹配分别计分。
    """
    if not keywords:
        return 0.0

    score = 0.0
    text_lower = text.lower()
    matched = 0

    for keyword in keywords:
        keyword_lower = keyword.lower()
        if keyword_lower in text_lower:
            count = text_lower.count(keyword_lower)
            # 较长的关键词权重更高
            weight = min(len(keyword), 4) / 4.0
            score += min(count, 5) * weight
            matched += 1

    if matched == 0:
        return 0.0

    # 归一化：匹配率 * 平均分数
    match_ratio = matched / len(keywords)
    avg_score = score / matched
    # 最终分数 = 匹配率的加权 + 平均命中分数的加权
    final_score = match_ratio * 0.6 + min(avg_score / 5.0, 1.0) * 0.4

    return final_score


def _safe_int(value) -> int | None:
    """安全地将值转换为整数"""
    if value is None:
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None
