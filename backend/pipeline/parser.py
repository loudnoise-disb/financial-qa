"""
文档解析调度器

根据文件的 MIME 类型路由到对应的解析器。
"""

import os
import logging

logger = logging.getLogger(__name__)


def parse_file(file_path: str, mime_type: str) -> dict:
    """
    解析文档文件，返回结构化 JSON。

    Args:
        file_path: 文件路径
        mime_type: MIME 类型

    Returns:
        结构化文档数据，格式：
        {
            "id": "doc_xxx",
            "大类": "...",
            "文档名称": "filename",
            "文档内容": [
                {"页码": "...", "表格": "...", "条款编号": "...", "内容": "...", "关键摘要": "..."}
            ]
        }
    """
    ext = os.path.splitext(file_path)[1].lower()
    filename = os.path.basename(file_path)

    logger.info(f"开始解析文件: {filename} (类型: {mime_type}, 扩展名: {ext})")

    # MIME 类型路由表
    parsers = {
        'application/pdf': _parse_pdf,
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document': _parse_docx,
        'application/msword': _parse_docx,
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': _parse_excel,
        'application/vnd.ms-excel': _parse_excel,
        'text/plain': _parse_text,
        'text/csv': _parse_text,
    }

    parser_func = parsers.get(mime_type)

    # 如果 MIME 类型不匹配，按扩展名尝试
    if parser_func is None:
        ext_parsers = {
            '.pdf': _parse_pdf,
            '.doc': _parse_docx,
            '.docx': _parse_docx,
            '.xls': _parse_excel,
            '.xlsx': _parse_excel,
            '.txt': _parse_text,
            '.csv': _parse_text,
        }
        parser_func = ext_parsers.get(ext)

    if parser_func is None:
        raise ValueError(f"不支持的文件类型: {mime_type} ({ext})")

    result = parser_func(file_path, filename)
    logger.info(f"文件解析完成: {filename}, 共 {len(result.get('文档内容', []))} 个内容片段")

    return result


def _parse_pdf(file_path: str, filename: str) -> dict:
    from pipeline.pdf_parser import PDFParser
    return PDFParser(file_path, filename).parse()


def _parse_docx(file_path: str, filename: str) -> dict:
    from pipeline.docx_parser import DocxParser
    return DocxParser(file_path, filename).parse()


def _parse_excel(file_path: str, filename: str) -> dict:
    from pipeline.excel_parser import ExcelParser
    return ExcelParser(file_path, filename).parse()


def _parse_text(file_path: str, filename: str) -> dict:
    from pipeline.text_parser import TextParser
    return TextParser(file_path, filename).parse()
