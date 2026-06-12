"""
文件上传与管理服务

负责文件存储、解析调度、状态追踪。
"""

import os
import json
import threading
from pathlib import Path
from datetime import datetime, timezone

from config import config
from utils.id_generator import generate_file_id


# 文件处理状态存储（内存，生产环境可替换为 Redis）
_file_status: dict[str, dict] = {}
_status_lock = threading.Lock()


class FileService:
    """文件上传、解析、状态管理"""

    def __init__(self):
        config.ensure_dirs()

    def upload_file(self, file) -> dict:
        """
        处理文件上传：
        1. 校验文件大小
        2. 保存到 storage/files/
        3. 触发解析（同步或异步）
        4. 返回文件元信息
        """
        # 读取文件内容并检查大小
        file_data = file.read()
        file_size = len(file_data)

        if file_size > config.MAX_FILE_SIZE:
            return {
                'error': 'file_too_large',
                'message': f'文件大小超过限制（最大 {config.MAX_FILE_SIZE_MB}MB）'
            }

        # 生成文件 ID
        file_id = generate_file_id()
        filename = file.filename
        ext = os.path.splitext(filename)[1].lower()
        mime_type = file.content_type or 'application/octet-stream'

        # 保存原始文件
        save_path = config.FILE_DIR / f"{file_id}{ext}"
        with open(save_path, 'wb') as f:
            f.write(file_data)

        # 保存文件元信息
        meta = {
            'fileId': file_id,
            'name': filename,
            'size': file_size,
            'mimeType': mime_type,
            'ext': ext,
            'savedPath': str(save_path),
            'uploadedAt': datetime.now(timezone.utc).isoformat(),
        }
        meta_path = config.FILE_DIR / f"{file_id}.meta.json"
        with open(meta_path, 'w', encoding='utf-8') as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

        # 初始化状态
        self._set_status(file_id, 'processing', 0, '开始解析...')

        # 根据文件大小决定同步或异步解析
        if file_size < 10 * 1024 * 1024:  # < 10MB 同步解析
            self._parse_sync(file_id, meta)
        else:  # >= 10MB 异步解析
            thread = threading.Thread(target=self._parse_async, args=(file_id, meta))
            thread.daemon = True
            thread.start()

        # 返回结果
        status = self._get_status(file_id)
        return {
            'fileId': file_id,
            'name': filename,
            'size': file_size,
            'mimeType': mime_type,
            'status': status['status'] if status else 'processing',
        }

    def _parse_sync(self, file_id: str, meta: dict) -> None:
        """同步解析文件"""
        try:
            from pipeline.parser import parse_file

            result = parse_file(meta['savedPath'], meta['mimeType'])

            # 保存解析结果
            parsed_path = config.PARSED_DIR / f"{file_id}.json"
            with open(parsed_path, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)

            self._set_status(file_id, 'success', 100, '解析完成')
        except Exception as e:
            self._set_status(file_id, 'failed', 0, f'解析失败：{str(e)}')

    def _parse_async(self, file_id: str, meta: dict) -> None:
        """异步解析文件（在后台线程中执行）"""
        try:
            self._set_status(file_id, 'processing', 10, '正在读取文件...')

            from pipeline.parser import parse_file

            self._set_status(file_id, 'processing', 30, '正在进行版面检测...')
            result = parse_file(meta['savedPath'], meta['mimeType'])

            self._set_status(file_id, 'processing', 80, '正在保存解析结果...')

            parsed_path = config.PARSED_DIR / f"{file_id}.json"
            with open(parsed_path, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)

            self._set_status(file_id, 'success', 100, '解析完成')
        except Exception as e:
            self._set_status(file_id, 'failed', 0, f'解析失败：{str(e)}')

    def get_status(self, file_id: str) -> dict | None:
        """获取文件处理状态"""
        return self._get_status(file_id)

    def get_file_path(self, file_id: str) -> str | None:
        """获取文件的存储路径"""
        meta_path = config.FILE_DIR / f"{file_id}.meta.json"
        if not meta_path.exists():
            return None
        with open(meta_path, 'r', encoding='utf-8') as f:
            meta = json.load(f)
        return meta.get('savedPath')

    def _set_status(self, file_id: str, status: str, progress: int, message: str):
        with _status_lock:
            _file_status[file_id] = {
                'fileId': file_id,
                'status': status,
                'progress': progress,
                'message': message,
            }

    def _get_status(self, file_id: str) -> dict | None:
        with _status_lock:
            return _file_status.get(file_id)
