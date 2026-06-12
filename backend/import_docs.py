#!/usr/bin/env python3
"""
文档预导入脚本

将指定目录下的金融文档批量导入到 storage/parsed/ JSON 库中，
使智能体无需用户手动上传即可检索这些文档。

用法：
  conda activate financial-qa
  python import_docs.py <目录或文件路径> [--name 知识库名称]

示例：
  # 导入单个文件
  python import_docs.py ../test/text01_副本.pdf

  # 导入整个目录
  python import_docs.py ../documents/

  # 导入多个路径
  python import_docs.py ../test/ ../调研文档/report.pdf
"""

import sys
import os
import json
import argparse
from pathlib import Path

# 确保可以导入项目模块
sys.path.insert(0, str(Path(__file__).parent))

from config import config
from pipeline.parser import parse_file
from utils.id_generator import generate_file_id

# 支持的文件扩展名
SUPPORTED_EXTENSIONS = {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.txt', '.csv'}

# MIME 类型映射
MIME_MAP = {
    '.pdf': 'application/pdf',
    '.doc': 'application/msword',
    '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    '.xls': 'application/vnd.ms-excel',
    '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    '.txt': 'text/plain',
    '.csv': 'text/csv',
}


def import_file(file_path: str) -> dict | None:
    """
    导入单个文件到 JSON 库。

    Returns:
        导入结果信息字典，失败返回 None
    """
    file_path = Path(file_path).resolve()
    ext = file_path.suffix.lower()
    filename = file_path.name

    if ext not in SUPPORTED_EXTENSIONS:
        print(f"  [跳过] {filename} — 不支持的文件类型 ({ext})")
        return None

    if not file_path.exists():
        print(f"  [错误] {filename} — 文件不存在")
        return None

    mime_type = MIME_MAP.get(ext, 'application/octet-stream')

    # 生成文件 ID
    file_id = generate_file_id()

    print(f"  [解析中] {filename} ({file_path.stat().st_size / 1024 / 1024:.1f} MB)...")

    try:
        # 调用文档解析 Pipeline
        result = parse_file(str(file_path), mime_type)

        # 添加元信息
        result['_meta'] = {
            'fileId': file_id,
            'originalPath': str(file_path),
            'importedAt': __import__('datetime').datetime.now().isoformat(),
        }

        # 保存解析结果到 JSON 库
        config.ensure_dirs()
        parsed_path = config.PARSED_DIR / f"{file_id}.json"
        with open(parsed_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        # 同时保存原始文件到 storage/files/（用于预览/下载）
        import shutil
        saved_path = config.FILE_DIR / f"{file_id}{ext}"
        shutil.copy2(str(file_path), str(saved_path))

        # 保存文件元信息
        meta = {
            'fileId': file_id,
            'name': filename,
            'size': file_path.stat().st_size,
            'mimeType': mime_type,
            'ext': ext,
            'savedPath': str(saved_path),
            'importedAt': result['_meta']['importedAt'],
            'source': 'import_script',
        }
        meta_path = config.FILE_DIR / f"{file_id}.meta.json"
        with open(meta_path, 'w', encoding='utf-8') as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

        section_count = len(result.get('文档内容', []))
        print(f"  [完成] {filename} → {file_id}.json ({section_count} 个内容片段)")

        return {
            'fileId': file_id,
            'name': filename,
            'sections': section_count,
            'parsedPath': str(parsed_path),
        }

    except Exception as e:
        print(f"  [失败] {filename} — {str(e)}")
        return None


def import_directory(dir_path: str) -> list[dict]:
    """递归扫描目录，导入所有支持的文件"""
    dir_path = Path(dir_path).resolve()
    results = []

    if not dir_path.is_dir():
        print(f"[错误] {dir_path} 不是一个有效的目录")
        return results

    # 收集所有支持的文件
    files = []
    for ext in SUPPORTED_EXTENSIONS:
        files.extend(dir_path.rglob(f'*{ext}'))

    if not files:
        print(f"[提示] 目录 {dir_path} 中没有找到支持的文件类型")
        return results

    print(f"\n发现 {len(files)} 个文件：")
    for f in files:
        print(f"  - {f.relative_to(dir_path)} ({f.stat().st_size / 1024 / 1024:.1f} MB)")

    print(f"\n开始导入...\n")

    for file_path in sorted(files):
        result = import_file(str(file_path))
        if result:
            results.append(result)

    return results


def main():
    parser = argparse.ArgumentParser(description='文档预导入工具 — 批量导入金融文档到 JSON 知识库')
    parser.add_argument('paths', nargs='+', help='要导入的文件或目录路径')
    parser.add_argument('--list', action='store_true', help='列出当前已导入的文档')
    parser.add_argument('--clear', action='store_true', help='清空 JSON 知识库（慎用）')
    args = parser.parse_args()

    config.ensure_dirs()

    # 列出已有文档
    if args.list:
        parsed_files = list(config.PARSED_DIR.glob('*.json'))
        if not parsed_files:
            print("知识库为空。")
        else:
            print(f"知识库中共有 {len(parsed_files)} 个文档：\n")
            for pf in parsed_files:
                with open(pf, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                meta = data.get('_meta', {})
                name = data.get('文档名称', pf.stem)
                sections = len(data.get('文档内容', []))
                source = meta.get('originalPath', 'UI上传')
                print(f"  [{pf.stem}] {name} — {sections} 片段 — 来源: {source}")
        return

    # 清空知识库
    if args.clear:
        parsed_files = list(config.PARSED_DIR.glob('*.json'))
        if parsed_files:
            confirm = input(f"确认清空 {len(parsed_files)} 个文档？(y/N): ")
            if confirm.lower() == 'y':
                for pf in parsed_files:
                    pf.unlink()
                print("已清空知识库。")
            else:
                print("已取消。")
        else:
            print("知识库已经是空的。")
        return

    # 导入
    all_results = []
    for path_str in args.paths:
        path = Path(path_str).resolve()
        if path.is_dir():
            results = import_directory(str(path))
            all_results.extend(results)
        elif path.is_file():
            result = import_file(str(path))
            if result:
                all_results.append(result)
        else:
            print(f"[错误] {path_str} 不是有效的文件或目录")

    # 汇总
    print(f"\n{'='*50}")
    print(f"导入完成：成功 {len(all_results)} 个文档")
    if all_results:
        total_sections = sum(r['sections'] for r in all_results)
        print(f"总内容片段数：{total_sections}")
        print(f"知识库位置：{config.PARSED_DIR}")


if __name__ == '__main__':
    main()
