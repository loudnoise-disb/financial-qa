"""
增强型文档解析器

将原始解析结果转换为优化方案的 JSON 结构:
{
  "doc_id": "...",
  "domain": "...",
  "source_file": "...",
  "metadata": {...},
  "chunks": [...]
}

每个 chunk 包含:
  chunk_index, page_range, section, clause_number,
  content_type, content, key_summary, tables, entities
"""

import re
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def parse_and_transform(
    file_path: str,
    doc_id: str,
    domain: str,
    mime_type: str = None,
) -> dict:
    """
    解析文件并转换为优化 JSON 格式。

    Args:
        file_path: 文件路径
        doc_id: 文档 ID
        domain: 领域名称
        mime_type: MIME 类型（可选，按扩展名推断）

    Returns:
        优化格式的文档字典
    """
    from pipeline.parser import parse_file

    ext = Path(file_path).suffix.lower()
    filename = Path(file_path).name

    if mime_type is None:
        mime_type = _guess_mime_type(ext)

    # 调用底层解析器获取原始结果
    raw = parse_file(file_path, mime_type)

    # 提取文档级元数据
    metadata = _extract_metadata(raw, filename, domain)

    # 将扁平的 "文档内容" 转换为结构化的 "chunks"
    raw_sections = raw.get('文档内容', [])
    chunks = _transform_sections(raw_sections)

    return {
        'doc_id': doc_id,
        'domain': domain,
        'source_file': filename,
        'metadata': metadata,
        'chunks': chunks,
    }


def parse_text_content(
    text: str,
    doc_id: str,
    domain: str,
    source_file: str = '',
    metadata: dict = None,
) -> dict:
    """
    直接将纯文本内容解析为优化 JSON 格式（用于 TXT/HTML 等非 PDF 文件）。

    Args:
        text: 文本内容
        doc_id: 文档 ID
        domain: 领域名称
        source_file: 源文件名
        metadata: 文档级元数据（可选）

    Returns:
        优化格式的文档字典
    """
    # 按段落分割
    paragraphs = re.split(r'\n\s*\n', text)
    paragraphs = [p.strip() for p in paragraphs if len(p.strip()) >= 50]

    if not paragraphs:
        paragraphs = [text.strip()] if text.strip() else ['（空文档）']

    chunks = []
    for i, para in enumerate(paragraphs):
        clause = _detect_clause(para)
        section_name = _detect_section_name(para)
        content_type = _classify_content_type(para)

        chunks.append({
            'chunk_index': i,
            'page_range': None,
            'section': section_name,
            'clause_number': clause,
            'content_type': content_type,
            'content': para,
            'key_summary': _generate_key_summary(para),
            'tables': [],
            'entities': _extract_entities(para),
        })

    return {
        'doc_id': doc_id,
        'domain': domain,
        'source_file': source_file,
        'metadata': metadata or {'title': source_file},
        'chunks': chunks,
    }


def parse_html_content(
    html: str,
    doc_id: str,
    domain: str,
    source_file: str = '',
) -> dict:
    """
    解析 HTML 文件，提取正文内容。

    Args:
        html: HTML 内容
        doc_id: 文档 ID
        domain: 领域名称
        source_file: 源文件名

    Returns:
        优化格式的文档字典
    """
    # 简单去除 HTML 标签
    text = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL)
    text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL)
    text = re.sub(r'<[^>]+>', ' ', text)
    text = re.sub(r'&nbsp;', ' ', text)
    text = re.sub(r'&lt;', '<', text)
    text = re.sub(r'&gt;', '>', text)
    text = re.sub(r'&amp;', '&', text)
    text = re.sub(r'\s+', ' ', text).strip()

    # 尝试提取标题
    title_match = re.search(r'<title[^>]*>(.*?)</title>', html, re.DOTALL)
    title = title_match.group(1).strip() if title_match else source_file

    return parse_text_content(
        text=text,
        doc_id=doc_id,
        domain=domain,
        source_file=source_file,
        metadata={'title': title, 'doc_type': 'regulatory_html'},
    )


# ── 内部辅助函数 ──────────────────────────────────────────

def _guess_mime_type(ext: str) -> str:
    """根据扩展名推断 MIME 类型"""
    mime_map = {
        '.pdf': 'application/pdf',
        '.doc': 'application/msword',
        '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        '.xls': 'application/vnd.ms-excel',
        '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        '.txt': 'text/plain',
        '.csv': 'text/csv',
        '.html': 'text/html',
    }
    return mime_map.get(ext, 'application/octet-stream')


def _extract_metadata(raw: dict, filename: str, domain: str) -> dict:
    """从原始解析结果中提取文档级元数据"""
    metadata = {'title': filename}

    doc_name = raw.get('文档名称', filename)
    metadata['title'] = doc_name

    # 尝试从内容中提取发行人/公司名称
    sections = raw.get('文档内容', [])
    if sections:
        first_text = sections[0].get('内容', '')
        issuer = _extract_issuer(first_text)
        if issuer:
            metadata['issuer'] = issuer

    # 推断文档类型
    metadata['doc_type'] = _guess_doc_type(doc_name, domain)

    # 估算页数
    pages = set()
    for s in sections:
        pg = s.get('页码')
        if pg:
            try:
                pages.add(int(pg))
            except (ValueError, TypeError):
                pass
    if pages:
        metadata['total_pages'] = max(pages)

    return metadata


def _transform_sections(raw_sections: list) -> list:
    """将扁平的 section 列表转换为结构化 chunks"""
    if not raw_sections:
        return []

    chunks = []
    current_page_start = None
    current_page_end = None
    current_content_parts = []
    current_tables = []
    current_section = ''
    current_clause = ''

    def _flush():
        nonlocal current_page_start, current_page_end
        nonlocal current_content_parts, current_tables
        nonlocal current_section, current_clause
        if current_content_parts:
            full_content = '\n'.join(current_content_parts)
            content_type = 'table' if current_tables and len(full_content) < 100 else (
                'mixed' if current_tables else 'text'
            )
            chunks.append({
                'chunk_index': len(chunks),
                'page_range': [current_page_start, current_page_end] if current_page_start else None,
                'section': current_section,
                'clause_number': current_clause,
                'content_type': content_type,
                'content': full_content,
                'key_summary': _generate_key_summary(full_content),
                'tables': current_tables,
                'entities': _extract_entities(full_content),
            })
        current_page_start = None
        current_page_end = None
        current_content_parts = []
        current_tables = []
        current_section = ''
        current_clause = ''

    for section in raw_sections:
        page = section.get('页码')
        content = section.get('内容', '').strip()
        table = section.get('表格', '').strip()
        clause = section.get('条款编号', '').strip()

        if not content and not table:
            continue

        try:
            page_num = int(page) if page else None
        except (ValueError, TypeError):
            page_num = None

        # 检测段落边界：条款编号变化、或内容过短时合并
        section_name = _detect_section_name(content)
        if section_name:
            current_section = section_name

        if current_page_start is None:
            current_page_start = page_num
        current_page_end = page_num

        if content:
            current_content_parts.append(content)
        if table:
            table_headers, table_rows = _parse_markdown_table(table)
            if table_headers:
                current_tables.append({
                    'table_id': f't_{len(chunks):03d}_{len(current_tables)}',
                    'caption': '',
                    'headers': table_headers,
                    'rows': table_rows,
                })

        if clause:
            current_clause = clause

        # 如果累积内容超过 1500 字符，切分为一个 chunk
        total_len = sum(len(p) for p in current_content_parts)
        if total_len >= 1500:
            _flush()

    # 最后一个 chunk
    _flush()

    # 如果完全没有生成 chunk，创建一个占位 chunk
    if not chunks:
        chunks.append({
            'chunk_index': 0,
            'page_range': None,
            'section': '',
            'clause_number': '',
            'content_type': 'text',
            'content': '（文档内容为空或无法解析）',
            'key_summary': '空文档',
            'tables': [],
            'entities': [],
        })

    return chunks


def _generate_key_summary(text: str) -> str:
    """
    生成内容块的快速摘要。
    策略：提取前 200 个字符中的核心句子。
    """
    if not text:
        return ''

    # 取第一段有意义的内容
    sentences = re.split(r'[。！？\n]', text)
    summary_parts = []
    total_len = 0

    for sent in sentences:
        sent = sent.strip()
        if not sent or len(sent) < 10:
            continue
        summary_parts.append(sent)
        total_len += len(sent)
        if total_len >= 150:
            break

    summary = '。'.join(summary_parts)
    if len(summary) > 200:
        summary = summary[:197] + '...'

    return summary


def _extract_entities(text: str) -> list:
    """
    从文本中提取命名实体（简易规则版）。
    提取：公司名、金额、评级、日期等。
    """
    entities = []

    # 公司/机构名（以 "公司"、"集团"、"有限"、"股份"、"银行" 结尾的名称）
    company_patterns = [
        r'[\u4e00-\u9fff]{2,20}(?:股份有限公司|有限责任公司|集团公司|集团控股|银行|证券公司|基金公司|保险公司)',
        r'[\u4e00-\u9fff]{2,15}(?:集团|控股|投资|证券|保险|银行|基金)',
    ]
    for pattern in company_patterns:
        matches = re.findall(pattern, text)
        entities.extend(matches[:5])

    # 金额（人民币 X 亿元 / X 万元）
    amount_pattern = r'(?:人民币|美元|港币)?\s*[\d,]+(?:\.\d+)?\s*[亿万]?\s*元'
    amounts = re.findall(amount_pattern, text)
    entities.extend(amounts[:5])

    # 信用评级
    rating_pattern = r'[A-Z]{1,3}[+-]?(?:\d)?'
    ratings = re.findall(r'(?:主体评级|债项评级|信用评级|评级)[：:为]?\s*([A-Z]{1,3}[+-]?)', text)
    entities.extend(ratings[:3])

    # 去重
    seen = set()
    unique = []
    for e in entities:
        e = e.strip()
        if e and e not in seen and len(e) >= 2:
            seen.add(e)
            unique.append(e)

    return unique[:15]


def _extract_issuer(text: str) -> str:
    """尝试从文本中提取发行人名称"""
    patterns = [
        r'发行人[名]?[称为：:]*\s*([\u4e00-\u9fff]{2,30}(?:公司|集团|控股))',
        r'([\u4e00-\u9fff]{2,30}(?:公司|集团|控股))\s*(?:面向|公开发行|发行)',
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1).strip()
    return ''


def _guess_doc_type(filename: str, domain: str) -> str:
    """推断文档类型"""
    type_map = {
        'financial_contracts': '债券募集说明书',
        'financial_reports': '年度报告',
        'insurance': '保险产品说明书',
        'regulatory': '监管法规',
        'research': '研究报告',
    }
    doc_type = type_map.get(domain, '金融文档')

    # 更精细的推断
    if '募集说明书摘要' in filename:
        doc_type = '债券募集说明书摘要'
    elif '募集说明书' in filename:
        doc_type = '债券募集说明书'
    elif 'annual' in filename.lower() and 'report' in filename.lower():
        doc_type = '年度报告'

    return doc_type


def _detect_clause(text: str) -> str:
    """检测条款编号"""
    patterns = [
        r'(第[一二三四五六七八九十百千\d]+[条章节])',
        r'(\d+\.\d+(?:\.\d+)*)',
        r'([（(][一二三四五六七八九十\d]+[)）])',
        r'([一二三四五六七八九十]+[、.．])',
    ]
    for pattern in patterns:
        match = re.search(pattern, text[:100])
        if match:
            return match.group(1)
    return ''


def _detect_section_name(text: str) -> str:
    """检测章节标题"""
    # 匹配常见的大标题格式
    patterns = [
        r'^([一二三四五六七八九十]+[、.．]\s*.+?)(?:\n|$)',
        r'^第[一二三四五六七八九十\d]+[章节]\s*(.+?)(?:\n|$)',
        r'^(\d+\.\s+.+?)(?:\n|$)',
    ]
    for pattern in patterns:
        match = re.search(pattern, text[:200])
        if match:
            name = match.group(1).strip()
            if len(name) <= 50:
                return name
    return ''


def _classify_content_type(text: str) -> str:
    """判断内容类型"""
    table_chars = text.count('|')
    if table_chars > 10:
        return 'table'
    # 如果表格标记和文字混合
    if table_chars > 3:
        return 'mixed'
    return 'text'


def _parse_markdown_table(md_table: str) -> tuple:
    """解析 Markdown 表格为 headers + rows"""
    lines = md_table.strip().split('\n')
    if len(lines) < 2:
        return [], []

    def parse_row(line):
        cells = [c.strip() for c in line.strip('|').split('|')]
        return cells

    headers = parse_row(lines[0])

    rows = []
    for line in lines[1:]:
        if line.strip().startswith('|---') or line.strip().startswith('| ---'):
            continue
        row = parse_row(line)
        if any(cell for cell in row):
            rows.append(row)

    return headers, rows
