"""
Excel 文档解析器

使用 openpyxl 解析 .xlsx 文件：
- 遍历所有 Sheet
- 提取表格数据
- 转换为 Markdown 表格格式
"""

import logging

logger = logging.getLogger(__name__)

try:
    from openpyxl import load_workbook
except ImportError:
    load_workbook = None
    logger.warning("openpyxl 未安装。请运行: pip install openpyxl")


class ExcelParser:
    """Excel 文档解析器"""

    def __init__(self, file_path: str, filename: str):
        self.file_path = file_path
        self.filename = filename

    def parse(self) -> dict:
        """解析 Excel 文件，返回结构化数据"""
        if load_workbook is None:
            raise ImportError("openpyxl 未安装")

        wb = load_workbook(self.file_path, data_only=True)
        sections = []

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = list(ws.iter_rows(values_only=True))

            if not rows:
                continue

            # 将数据转换为 Markdown 表格
            table_md = self._rows_to_markdown(rows)

            sections.append({
                '页码': sheet_name,
                '表格': table_md,
                '条款编号': '',
                '内容': f'Sheet: {sheet_name}，共 {len(rows)} 行数据',
                '关键摘要': '',
            })

            # 同时将每行数据作为独立的内容片段
            for i, row in enumerate(rows):
                cells = [str(cell) if cell is not None else '' for cell in row]
                row_text = ' | '.join(c for c in cells if c)
                if row_text.strip():
                    sections.append({
                        '页码': sheet_name,
                        '表格': '',
                        '条款编号': f'Row {i+1}',
                        '内容': row_text,
                        '关键摘要': '',
                    })

        wb.close()

        return {
            'id': self.filename,
            '大类': 'financial_data',
            '文档名称': self.filename,
            '文档内容': sections,
        }

    def _rows_to_markdown(self, rows: list[tuple]) -> str:
        """将行数据转换为 Markdown 表格"""
        if not rows:
            return ''

        # 限制最大列数
        max_cols = 20

        lines = []
        for i, row in enumerate(rows[:100]):  # 限制最大行数
            cells = [str(cell) if cell is not None else '' for cell in row[:max_cols]]
            line = '| ' + ' | '.join(cells) + ' |'
            lines.append(line)

            if i == 0:
                sep = '| ' + ' | '.join(['---'] * len(cells)) + ' |'
                lines.append(sep)

        return '\n'.join(lines)
