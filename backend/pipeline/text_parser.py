"""
纯文本 / CSV 文档解析器

直接读取文件内容，按段落分割。
"""

import os
import chardet
import logging

logger = logging.getLogger(__name__)


class TextParser:
    """纯文本和 CSV 文件解析器"""

    def __init__(self, file_path: str, filename: str):
        self.file_path = file_path
        self.filename = filename

    def parse(self) -> dict:
        """解析文本文件，返回结构化数据"""
        # 检测编码
        with open(self.file_path, 'rb') as f:
            raw = f.read()
            detected = chardet.detect(raw)
            encoding = detected.get('encoding', 'utf-8') or 'utf-8'

        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            text = raw.decode('utf-8', errors='replace')

        sections = []
        ext = os.path.splitext(self.file_path)[1].lower()

        if ext == '.csv':
            sections = self._parse_csv(text)
        else:
            sections = self._parse_text(text)

        return {
            'id': self.filename,
            '大类': 'text_documents',
            '文档名称': self.filename,
            '文档内容': sections,
        }

    def _parse_text(self, text: str) -> list[dict]:
        """解析纯文本"""
        paragraphs = text.split('\n\n')
        sections = []

        for i, para in enumerate(paragraphs):
            para = para.strip()
            if not para or len(para) < 5:
                continue

            sections.append({
                '页码': '1',
                '表格': '',
                '条款编号': f'段落{i+1}',
                '内容': para,
                '关键摘要': '',
            })

        return sections

    def _parse_csv(self, text: str) -> list[dict]:
        """解析 CSV 文件"""
        lines = text.strip().split('\n')
        sections = []

        if not lines:
            return sections

        # 将 CSV 转换为 Markdown 表格
        table_lines = []
        for i, line in enumerate(lines[:200]):  # 限制行数
            cells = line.split(',')
            row = '| ' + ' | '.join(c.strip() for c in cells) + ' |'
            table_lines.append(row)

            if i == 0:
                sep = '| ' + ' | '.join(['---'] * len(cells)) + ' |'
                table_lines.append(sep)

        table_md = '\n'.join(table_lines)

        sections.append({
            '页码': '1',
            '表格': table_md,
            '条款编号': '',
            '内容': f'CSV 文件，共 {len(lines)} 行数据',
            '关键摘要': '',
        })

        # 同时按行添加为独立片段
        header = lines[0] if lines else ''
        for i, line in enumerate(lines[1:], 1):
            if line.strip():
                sections.append({
                    '页码': '1',
                    '表格': '',
                    '条款编号': f'Row {i}',
                    '内容': f'{header}\n{line}',
                    '关键摘要': '',
                })

        return sections
