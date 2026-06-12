#!/usr/bin/env python3
"""
数据集导入脚本

将 public_dataset_upload/raw/{domain}/ 中的原始文档解析为优化 JSON 格式，
存入 store/parsed/{domain}/{doc_id}.json，并生成域级索引。

用法：
    python import_dataset.py                         # 导入所有领域
    python import_dataset.py financial_contracts      # 仅导入指定领域
    python import_dataset.py --list                   # 列出已导入的文档
    python import_dataset.py --clear                  # 清空所有已解析数据
    python import_dataset.py --clear financial_contracts  # 清空指定领域
"""

import argparse
import json
import logging
import re
import shutil
import sys
import time
from pathlib import Path

# 将 backend 目录加入 Python 路径
sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import config
from pipeline.enhanced_parser import parse_and_transform, parse_text_content, parse_html_content

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%H:%M:%S',
)
logger = logging.getLogger(__name__)


# ── 辅助函数 ──────────────────────────────────────────────────

def _guess_mime(ext: str) -> str:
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


def _read_text_file(file_path: str) -> str:
    """读取文本文件，自动检测编码"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return f.read()
    except UnicodeDecodeError:
        with open(file_path, 'r', encoding='gbk', errors='replace') as f:
            return f.read()


# ── 领域特定的文件名 → doc_id 映射 ─────────────────────────

def get_doc_id(filename: str, domain: str) -> str | None:
    """
    根据文件名和领域生成 doc_id。

    映射规则：
    - financial_contracts: text01.pdf → text01
    - financial_reports: annual_byd_2024_report.PDF → annual_byd_2024_report
    - insurance: 1.pdf → 1
    - research: pack2_text01.pdf → pack2_text01
    - regulatory/txt: strict_v3_008_xxx.txt → strict_v3_008_xxx
    - regulatory/html: csrc_0001.html → csrc_0001
    - regulatory/attachments: csrc_0001_att1.pdf → csrc_0001_att1
    """
    stem = Path(filename).stem
    ext = Path(filename).suffix.lower()

    if domain == 'financial_contracts':
        # 过滤掉副本文件
        if '副本' in filename or 'copy' in filename.lower():
            return None
        return stem  # text01

    elif domain == 'financial_reports':
        return stem.lower()  # annual_byd_2024_report

    elif domain == 'insurance':
        return stem  # 1, 2, 3...

    elif domain == 'research':
        return stem  # pack2_text01

    elif domain == 'regulatory':
        return stem  # strict_v3_008_xxx or csrc_0001 or csrc_0001_att1

    return stem


def collect_files(domain: str) -> list[dict]:
    """
    收集指定领域的所有待导入文件。

    Returns:
        [{'file_path': str, 'doc_id': str, 'mime_type': str}]
    """
    raw_dir = config.RAW_DIR / domain
    if not raw_dir.exists():
        logger.warning(f"目录不存在: {raw_dir}")
        return []

    files = []

    if domain == 'regulatory':
        # 监管领域有三种子目录：txt, html, attachments
        for subdir, ext_filter, mime in [
            ('txt', {'.txt'}, 'text/plain'),
            ('html', {'.html'}, 'text/html'),
            ('attachments', {'.pdf'}, 'application/pdf'),
        ]:
            sub_path = raw_dir / subdir
            if not sub_path.exists():
                continue
            for f in sorted(sub_path.iterdir()):
                if f.suffix.lower() in ext_filter:
                    doc_id = get_doc_id(f.name, domain)
                    if doc_id:
                        files.append({
                            'file_path': str(f),
                            'doc_id': doc_id,
                            'mime_type': mime,
                        })
    else:
        # 其他领域：扫描目录中的文件
        supported_exts = {'.pdf', '.txt', '.csv', '.docx', '.doc', '.xlsx', '.xls'}
        for f in sorted(raw_dir.iterdir()):
            if f.is_file() and f.suffix.lower() in supported_exts:
                doc_id = get_doc_id(f.name, domain)
                if doc_id:
                    mime = _guess_mime(f.suffix.lower())
                    files.append({
                        'file_path': str(f),
                        'doc_id': doc_id,
                        'mime_type': mime,
                    })

    return files


def import_file(file_info: dict, domain: str) -> dict | None:
    """
    导入单个文件。

    Args:
        file_info: {'file_path': str, 'doc_id': str, 'mime_type': str}
        domain: 领域名称

    Returns:
        解析后的文档字典，失败返回 None
    """
    file_path = file_info['file_path']
    doc_id = file_info['doc_id']
    mime_type = file_info['mime_type']
    filename = Path(file_path).name

    logger.info(f"  解析 {filename} → {domain}/{doc_id}")

    try:
        if mime_type == 'text/html':
            # HTML 文件
            with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
                html_content = f.read()
            result = parse_html_content(html_content, doc_id, domain, filename)

        elif mime_type == 'text/plain':
            # TXT 文件（检测编码）
            text = _read_text_file(file_path)
            result = parse_text_content(text, doc_id, domain, filename)

        else:
            # PDF / Office 文件
            result = parse_and_transform(file_path, doc_id, domain, mime_type)

        # 验证结果
        chunk_count = len(result.get('chunks', []))
        if chunk_count == 0:
            logger.warning(f"  ⚠ {filename} 解析结果为空")
            return None

        logger.info(f"  ✓ {chunk_count} 个内容块")
        return result

    except Exception as e:
        logger.error(f"  ✗ 解析失败: {filename}: {e}")
        return None


def save_document(doc: dict, domain: str):
    """保存解析后的文档到 store/parsed/{domain}/{doc_id}.json"""
    output_path = config.get_parsed_path(domain, doc['doc_id'])
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)

    logger.info(f"  → 已保存: {output_path}")


def build_domain_index(domain: str):
    """构建域级索引文件"""
    domain_dir = config.PARSED_DIR / domain
    if not domain_dir.exists():
        return

    docs = []
    for json_path in sorted(domain_dir.glob('*.json')):
        if json_path.name.endswith('_index.json'):
            continue

        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                doc = json.load(f)
        except (json.JSONDecodeError, IOError):
            continue

        # 收集文档摘要信息
        all_entities = []
        for chunk in doc.get('chunks', []):
            all_entities.extend(chunk.get('entities', []))

        # 去重实体，保留出现频率最高的
        entity_freq = {}
        for e in all_entities:
            entity_freq[e] = entity_freq.get(e, 0) + 1
        top_entities = sorted(entity_freq.items(), key=lambda x: x[1], reverse=True)[:10]

        docs.append({
            'doc_id': doc['doc_id'],
            'title': doc.get('metadata', {}).get('title', ''),
            'issuer': doc.get('metadata', {}).get('issuer', ''),
            'doc_type': doc.get('metadata', {}).get('doc_type', ''),
            'chunk_count': len(doc.get('chunks', [])),
            'key_entities': [e[0] for e in top_entities],
        })

    index = {
        'domain': domain,
        'doc_count': len(docs),
        'docs': docs,
    }

    index_path = config.get_domain_index_path(domain)
    with open(index_path, 'w', encoding='utf-8') as f:
        json.dump(index, f, ensure_ascii=False, indent=2)

    logger.info(f"  域索引已生成: {index_path.name} ({len(docs)} 个文档)")


# ── 主流程 ──────────────────────────────────────────────────

def import_domain(domain: str):
    """导入指定领域的所有文档"""
    logger.info(f"\n{'='*60}")
    logger.info(f"导入领域: {domain}")
    logger.info(f"{'='*60}")

    files = collect_files(domain)
    if not files:
        logger.warning(f"未找到可导入的文件: {config.RAW_DIR / domain}")
        return

    logger.info(f"共 {len(files)} 个文件待导入")

    success = 0
    failed = 0
    start_time = time.time()

    for i, file_info in enumerate(files, 1):
        logger.info(f"[{i}/{len(files)}] {file_info['doc_id']}")
        doc = import_file(file_info, domain)
        if doc:
            save_document(doc, domain)
            success += 1
        else:
            failed += 1

    elapsed = time.time() - start_time

    # 生成域索引
    build_domain_index(domain)

    logger.info(f"\n导入完成: {success} 成功, {failed} 失败, 耗时 {elapsed:.1f}s")


def list_imported():
    """列出所有已导入的文档"""
    print(f"\n{'领域':<25} {'文档数':>6} {'总块数':>8}")
    print('-' * 45)

    total_docs = 0
    total_chunks = 0

    for domain in config.DOMAINS:
        domain_dir = config.PARSED_DIR / domain
        if not domain_dir.exists():
            continue

        doc_count = 0
        chunk_count = 0
        for json_path in domain_dir.glob('*.json'):
            if json_path.name.endswith('_index.json'):
                continue
            doc_count += 1
            try:
                with open(json_path, 'r', encoding='utf-8') as f:
                    doc = json.load(f)
                chunk_count += len(doc.get('chunks', []))
            except (json.JSONDecodeError, IOError):
                pass

        if doc_count > 0:
            print(f"{domain:<25} {doc_count:>6} {chunk_count:>8}")
            total_docs += doc_count
            total_chunks += chunk_count

    print('-' * 45)
    print(f"{'合计':<25} {total_docs:>6} {total_chunks:>8}")


def clear_domain(domain: str = None):
    """清空已解析的数据"""
    if domain:
        target_dir = config.PARSED_DIR / domain
        if target_dir.exists():
            for f in target_dir.glob('*.json'):
                f.unlink()
            logger.info(f"已清空领域: {domain}")
        else:
            logger.warning(f"目录不存在: {target_dir}")
    else:
        for d in config.DOMAINS:
            target_dir = config.PARSED_DIR / d
            if target_dir.exists():
                for f in target_dir.glob('*.json'):
                    f.unlink()
        logger.info("已清空所有领域的解析数据")


def main():
    parser = argparse.ArgumentParser(description='数据集导入脚本')
    parser.add_argument('domains', nargs='*', help='要导入的领域名称（留空则导入全部）')
    parser.add_argument('--list', action='store_true', help='列出已导入的文档')
    parser.add_argument('--clear', action='store_true', help='清空解析数据')

    args = parser.parse_args()

    config.ensure_dirs()

    if args.list:
        list_imported()
        return

    if args.clear:
        domain = args.domains[0] if args.domains else None
        clear_domain(domain)
        return

    # 导入
    domains = args.domains if args.domains else config.DOMAINS
    for domain in domains:
        if domain not in config.DOMAINS:
            logger.warning(f"未知领域: {domain}，跳过")
            continue
        import_domain(domain)

    # 最终统计
    list_imported()


if __name__ == '__main__':
    main()
