"""
Word 文档解析器

使用 python-docx 解析 .docx 文件：
- 提取段落文本
- 提取表格数据
- 保留文档结构（标题层级）
"""

import logging

logger = logging.getLogger(__name__)

try:
    from docx import Document
except ImportError:
    Document = None
    logger.warning("python-docx 未安装。请运行: pip install python-docx")


class DocxParser:
    """Word 文档解析器"""

    def __init__(self, file_path: str, filename: str):
        self.file_path = file_path
        self.filename = filename

    def parse(self) -> dict:
        """解析 Word 文档，返回结构化数据"""
        if Document is None:
            raise ImportError("python-docx 未安装")

        doc = Document(self.file_path)
        sections = []
        current_page = '1'  # docx 没有明确的页码概念

        # 提取段落
        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue

            section = {
                '页码': current_page,
                '表格': '',
                '条款编号': '',
                '内容': text,
                '关键摘要': '',
            }

            # 检测标题样式
            if para.style and para.style.name.startswith('Heading'):
                section['条款编号'] = text

            sections.append(section)

        # 提取表格
        for i, table in enumerate(doc.tables):
            table_md = self._table_to_markdown(table)
            if table_md:
                sections.append({
                    '页码': current_page,
                    '表格': table_md,
                    '条款编号': '',
                    '内容': f'[表格{i+1}]',
                    '关键摘要': '',
                })

        return {
            'id': self.filename,
            '大类': 'financial_documents',
            '文档名称': self.filename,
            '文档内容': sections,
        }

    def _table_to_markdown(self, table) -> str:
        """将 docx 表格转换为 Markdown 格式"""
        rows = []
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            rows.append(cells)

        if not rows:
            return ''

        lines = []
        for i, row in enumerate(rows):
            line = '| ' + ' | '.join(row) + ' |'
            lines.append(line)
            if i == 0:
                sep = '| ' + ' | '.join(['---'] * len(row)) + ' |'
                lines.append(sep)

        return '\n'.join(lines)
