"""
JSONL 文件读写工具

每个会话对应一个 .jsonl 文件，每行为一个 JSON 对象。
格式：
  {"type":"session","id":"...","title":"...","createdAt":"..."}
  {"type":"message","id":"...","role":"user","content":"..."}
  {"type":"message","id":"...","role":"assistant","content":"..."}
"""

import json
import threading
from pathlib import Path
from typing import Optional


class JSONLStore:
    """
    JSONL 文件存储管理器。
    线程安全的追加写入和读取。
    """

    def __init__(self, base_dir: Path):
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._locks: dict[str, threading.Lock] = {}
        self._global_lock = threading.Lock()

    def _get_lock(self, session_id: str) -> threading.Lock:
        """获取文件级别的锁"""
        with self._global_lock:
            if session_id not in self._locks:
                self._locks[session_id] = threading.Lock()
            return self._locks[session_id]

    def _file_path(self, session_id: str) -> Path:
        return self.base_dir / f"{session_id}.jsonl"

    def append(self, session_id: str, record: dict) -> None:
        """追加一条记录到 JSONL 文件"""
        lock = self._get_lock(session_id)
        with lock:
            path = self._file_path(session_id)
            with open(path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(record, ensure_ascii=False) + '\n')

    def read_all(self, session_id: str) -> list[dict]:
        """读取指定会话的所有记录"""
        path = self._file_path(session_id)
        if not path.exists():
            return []
        records = []
        with open(path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
        return records

    def read_meta(self, session_id: str) -> Optional[dict]:
        """只读取会话元信息（首行）"""
        path = self._file_path(session_id)
        if not path.exists():
            return None
        with open(path, 'r', encoding='utf-8') as f:
            first_line = f.readline().strip()
            if first_line:
                return json.loads(first_line)
        return None

    def delete(self, session_id: str) -> bool:
        """删除指定会话的 JSONL 文件"""
        path = self._file_path(session_id)
        if path.exists():
            lock = self._get_lock(session_id)
            with lock:
                path.unlink()
            # 清理锁
            with self._global_lock:
                self._locks.pop(session_id, None)
            return True
        return False

    def list_all_meta(self) -> list[dict]:
        """遍历所有 JSONL 文件，返回元信息列表"""
        results = []
        for path in self.base_dir.glob('*.jsonl'):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    first_line = f.readline().strip()
                    if first_line:
                        meta = json.loads(first_line)
                        if meta.get('type') == 'session':
                            results.append(meta)
            except (json.JSONDecodeError, IOError):
                continue
        return results

    def exists(self, session_id: str) -> bool:
        """检查会话文件是否存在"""
        return self._file_path(session_id).exists()

    def overwrite_message(self, session_id: str, message_id: str, updated_record: dict) -> None:
        """
        更新指定消息记录（读取全部 → 替换 → 重写文件）。
        用于中止生成时保存部分内容。
        """
        lock = self._get_lock(session_id)
        with lock:
            records = self.read_all(session_id)
            updated = False
            for i, record in enumerate(records):
                if record.get('id') == message_id:
                    records[i] = updated_record
                    updated = True
                    break
            if updated:
                path = self._file_path(session_id)
                with open(path, 'w', encoding='utf-8') as f:
                    for record in records:
                        f.write(json.dumps(record, ensure_ascii=False) + '\n')
