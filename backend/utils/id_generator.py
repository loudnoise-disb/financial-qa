"""
唯一 ID 生成工具

生成格式化的唯一标识符：
- sess_xxxxxx   会话 ID
- msg_xxxxxx    消息 ID
- file_xxxxxx   文件 ID
"""

from nanoid import generate

# 使用 URL-safe 字符集，长度 12
_ALPHABET = 'abcdefghijklmnopqrstuvwxyz0123456789'
_ID_LENGTH = 12


def _make_id(prefix: str) -> str:
    return f"{prefix}_{generate(_ALPHABET, _ID_LENGTH)}"


def generate_session_id() -> str:
    return _make_id('sess')


def generate_message_id() -> str:
    return _make_id('msg')


def generate_file_id() -> str:
    return _make_id('file')
