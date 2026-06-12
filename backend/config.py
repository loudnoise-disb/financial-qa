"""
金融长文档智能问答平台 — 配置管理

从 .env 文件或环境变量中读取配置项。
支持 domain 子目录存储结构: store/parsed/{domain}/{doc_id}.json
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

    # ── 存储路径（新 domain 子目录结构）────────────────
    STORE_DIR: Path = BASE_DIR / os.getenv('STORE_DIR', 'store')
    SESSION_DIR: Path = BASE_DIR / os.getenv('SESSION_DIR', 'store/sessions')
    FILE_DIR: Path = BASE_DIR / os.getenv('FILE_DIR', 'store/files')
    PARSED_DIR: Path = BASE_DIR / os.getenv('PARSED_DIR', 'store/parsed')

    # ── 数据集路径 ────────────────────────────────────
    PROJECT_ROOT: Path = BASE_DIR.parent
    DATASET_DIR: Path = PROJECT_ROOT / 'public_dataset_upload'
    RAW_DIR: Path = DATASET_DIR / 'raw'
    QUESTIONS_DIR: Path = DATASET_DIR / 'questions' / 'group_a'

    # ── 支持的领域 ────────────────────────────────────
    DOMAINS: list = ['financial_contracts', 'financial_reports', 'insurance', 'regulatory', 'research']

    # ── 文件上传 ─────────────────────────────────────
    MAX_FILE_SIZE_MB: int = int(os.getenv('MAX_FILE_SIZE_MB', '50'))
    MAX_FILE_SIZE: int = MAX_FILE_SIZE_MB * 1024 * 1024
    ALLOWED_EXTENSIONS: set = {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.txt', '.csv', '.html'}

    # ── Flask ────────────────────────────────────────
    FLASK_HOST: str = os.getenv('FLASK_HOST', '0.0.0.0')
    FLASK_PORT: int = int(os.getenv('FLASK_PORT', '5001'))
    FLASK_DEBUG: bool = os.getenv('FLASK_DEBUG', 'true').lower() == 'true'

    # ── 智能体参数 ───────────────────────────────────
    TOKEN_THRESHOLD: int = 128000
    MAX_RETRIEVE_CHUNKS: int = 30         # 每个文档最多检索块数
    MAX_CONTEXT_CHUNKS: int = 20          # 送入 LLM 的最大块数
    READER_TEMPERATURE: float = 0.2       # 初读智能体温度（偏精确）
    ANSWERER_TEMPERATURE: float = 0.5     # 回答智能体温度（偏推理）

    # ── 解析参数 ─────────────────────────────────────
    CHUNK_MIN_LENGTH: int = 50            # 内容块最小字符数
    KEY_SUMMARY_MAX_LENGTH: int = 200     # key_summary 最大长度

    @classmethod
    def ensure_dirs(cls):
        """确保存储目录存在"""
        for d in (cls.SESSION_DIR, cls.FILE_DIR):
            d.mkdir(parents=True, exist_ok=True)
        # 为每个 domain 创建子目录
        cls.PARSED_DIR.mkdir(parents=True, exist_ok=True)
        for domain in cls.DOMAINS:
            (cls.PARSED_DIR / domain).mkdir(parents=True, exist_ok=True)

    @classmethod
    def get_parsed_path(cls, domain: str, doc_id: str) -> Path:
        """获取解析后文档的完整路径"""
        return cls.PARSED_DIR / domain / f'{doc_id}.json'

    @classmethod
    def get_domain_index_path(cls, domain: str) -> Path:
        """获取域级索引文件路径"""
        return cls.PARSED_DIR / domain / f'{domain}_index.json'


config = Config()
