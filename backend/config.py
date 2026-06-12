"""
金融长文档智能问答平台 — 配置管理

从 .env 文件或环境变量中读取配置项。
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# 加载 .env 文件
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / '.env')


class Config:
    # ── OpenAI 兼容接口 ──────────────────────────────
    OPENAI_API_KEY: str = os.getenv('OPENAI_API_KEY', '')
    OPENAI_BASE_URL: str = os.getenv('OPENAI_BASE_URL', 'https://api.openai.com/v1')
    OPENAI_MODEL: str = os.getenv('OPENAI_MODEL', 'gpt-4o')

    # ── 存储路径 ─────────────────────────────────────
    SESSION_DIR: Path = BASE_DIR / os.getenv('SESSION_DIR', 'storage/sessions')
    FILE_DIR: Path = BASE_DIR / os.getenv('FILE_DIR', 'storage/files')
    PARSED_DIR: Path = BASE_DIR / os.getenv('PARSED_DIR', 'storage/parsed')

    # ── 文件上传 ─────────────────────────────────────
    MAX_FILE_SIZE_MB: int = int(os.getenv('MAX_FILE_SIZE_MB', '50'))
    MAX_FILE_SIZE: int = MAX_FILE_SIZE_MB * 1024 * 1024  # 转换为字节
    ALLOWED_EXTENSIONS: set = {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.txt', '.csv'}

    # ── Flask ────────────────────────────────────────
    FLASK_HOST: str = os.getenv('FLASK_HOST', '0.0.0.0')
    FLASK_PORT: int = int(os.getenv('FLASK_PORT', '5000'))
    FLASK_DEBUG: bool = os.getenv('FLASK_DEBUG', 'true').lower() == 'true'

    # ── 智能体参数 ───────────────────────────────────
    TOKEN_THRESHOLD: int = 128000  # Token 阈值，超过此值调用初读智能体

    @classmethod
    def ensure_dirs(cls):
        """确保存储目录存在"""
        for d in (cls.SESSION_DIR, cls.FILE_DIR, cls.PARSED_DIR):
            d.mkdir(parents=True, exist_ok=True)


config = Config()
