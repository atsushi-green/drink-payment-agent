import logging
import sys
from datetime import datetime
from pathlib import Path

_LOG_DIR = Path(__file__).parent.parent / "logs"
_LOG_FORMAT = "%(asctime)s %(levelname)s [%(pathname)s:%(lineno)d] %(message)s"
_file_handler: logging.FileHandler | None = None


def _get_file_handler(level: int) -> logging.FileHandler:
    """実行ごとに1つのログファイルを共有する FileHandler を返す。"""
    global _file_handler
    if _file_handler is None:
        _LOG_DIR.mkdir(parents=True, exist_ok=True)
        log_path = _LOG_DIR / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        _file_handler = logging.FileHandler(log_path, encoding="utf-8")
        _file_handler.setLevel(level)
        _file_handler.setFormatter(logging.Formatter(_LOG_FORMAT))
    return _file_handler


def setup_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    """名前付きのロガーを作成し、コンソールとファイルにログを出力するように設定。"""
    logging.basicConfig(
        level=level,
        format=_LOG_FORMAT,
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )
    logger = logging.getLogger(name)
    logger.setLevel(level)

    if not any(isinstance(h, logging.FileHandler) for h in logger.handlers):
        logger.addHandler(_get_file_handler(level))

    return logger
