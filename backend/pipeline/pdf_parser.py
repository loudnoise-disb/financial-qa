"""
PDF 文档解析器

使用 PyMuPDF (fitz) 解析 PDF 文件：
- 提取文本内容（按页）
- 识别表格结构
- 检测条款编号
- 提取关键摘要

对于扫描件 PDF，后续可集成 OCR（pytesseract/PaddleOCR）。
"""

import re
import logging

logger = logging.getLogger(__name__)

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None
    logger.warning("PyMuPDF 未安装，PDF 解析功能不可用。请运行: pip install PyMuPDF")


class PDFParser:
    """PDF 文档解析器"""

    def __init__(self, file_path: str, filename: str):
        self.file_path = file_path
        self.filename = filename

    def parse(self) -> dict:
        """
        解析 PDF 文件，返回结构化数据。

        Returns:
            {
                "id": "...",
                "大类": "financial_documents",
                "文档名称": "xxx.pdf",
                "文档内容": [
                    {
                        "页码": "1",
                        "表格": "...",
                        "条款编号": "...",
                        "内容": "...",
                        "关键摘要": "..."
                    }
                ]
            }
        """
        if fitz is None:
            raise ImportError("PyMuPDF 未安装")

        doc = fitz.open(self.file_path)
        sections = []

        for page_num in range(len(doc)):
            page = doc[page_num]
            page_text = page.get_text('text')

            if not page_text.strip():
                continue

            # 检测表格
            tables = self._extract_tables(page)

            # 检测条款编号
            clauses = self._extract_clauses(page_text)

            # 按段落分割内容
            paragraphs = self._split_paragraphs(page_text)

            for para in paragraphs:
                if not para.strip():
                    continue

                section = {
                    '页码': str(page_num + 1),
                    '表格': '',
                    '条款编号': '',
                    '内容': para.strip(),
                    '关键摘要': '',
                }

                # 关联表格
                if tables:
                    section['表格'] = '\n'.join(tables)

                # 关联条款编号
                for clause in clauses:
                    if clause in para:
                        section['条款编号'] = clause
                        break

                sections.append(section)

        doc.close()

        # 如果解析结果为空（可能是扫描件），添加一条提示信息
        if not sections:
            sections.append({
                '页码': '1',
                '表格': '',
                '条款编号': '',
                '内容': '此文件为扫描件或图片格式，需要 OCR 识别后才能提取文本内容。',
                '关键摘要': '待 OCR 识别',
            })

        return {
            'id': self.filename,
            '大类': 'financial_documents',
            '文档名称': self.filename,
            '文档内容': sections,
        }

    def _extract_tables(self, page) -> list[str]:
        """从页面中提取表格（简化版本）"""
        tables = []
        try:
            # PyMuPDF 的表格提取（需要 fitz >= 1.23）
            if hasattr(page, 'find_tables'):
                tab_finder = page.find_tables()
                for tab in tab_finder.tables:
                    table_data = tab.extract()
                    if table_data:
                        # 将表格数据转换为 Markdown 格式
                        table_md = self._table_to_markdown(table_data)
                        tables.append(table_md)
        except Exception as e:
            logger.warning(f"表格提取失败: {e}")

        return tables

    def _table_to_markdown(self, table_data: list[list]) -> str:
        """将表格数据转换为 Markdown 格式"""
        if not table_data:
            return ''

        lines = []
        for i, row in enumerate(table_data):
            cells = [str(cell or '').strip() for cell in row]
            line = '| ' + ' | '.join(cells) + ' |'
            lines.append(line)

            # 在第一行后添加分隔线
            if i == 0:
                sep = '| ' + ' | '.join(['---'] * len(cells)) + ' |'
                lines.append(sep)

        return '\n'.join(lines)

    def _extract_clauses(self, text: str) -> list[str]:
        """从文本中提取条款编号"""
        # 匹配常见的条款编号格式
        patterns = [
            r'第[一二三四五六七八九十百千\d]+[条章节]',
            r'\d+\.\d+(?:\.\d+)*',
            r'[（(][一二三四五六七八九十\d]+[)）]',
            r'[一二三四五六七八九十]+[、.．]',
        ]

        clauses = []
        for pattern in patterns:
            matches = re.findall(pattern, text)
            clauses.extend(matches)

        return list(set(clauses))

    def _split_paragraphs(self, text: str) -> list[str]:
        """将页面文本按段落分割"""
        # 按双换行或明显的段落分隔符分割
        paragraphs = re.split(r'\n\s*\n', text)

        # 过滤掉过短的段落（可能是页眉页脚）
        result = []
        for para in paragraphs:
            para = para.strip()
            if len(para) > 20:  # 忽略过短的内容
                result.append(para)

        return result
