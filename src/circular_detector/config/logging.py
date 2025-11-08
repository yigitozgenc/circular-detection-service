import logging
import sys
from pathlib import Path

from pythonjsonlogger import jsonlogger

from src.circular_detector.config.settings import settings


def setup_logging():
    """Configure structured logging for the application.
    
    Logs are written to:
    - stdout (always) - for Docker container logs and terminal
    - File (if possible) - for Promtail to read when running locally
    """
    logger = logging.getLogger()
    logger.setLevel(getattr(logging, settings.log_level))

    logger.handlers.clear()

    json_formatter = jsonlogger.JsonFormatter(
        "%(asctime)s %(name)s %(levelname)s %(message)s",
        rename_fields={"asctime": "timestamp", "levelname": "level", "name": "logger"},
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(json_formatter)
    logger.addHandler(console_handler)

    try:
        log_dir = Path("./logs")
        log_dir.mkdir(exist_ok=True)
        log_file = log_dir / "app.log"
        
        test_fd = open(log_file, 'a')
        test_fd.close()
        
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(json_formatter)
        logger.addHandler(file_handler)
    except (PermissionError, OSError) as e:
        print(f"Warning: Could not create file handler for logs: {e}. Using stdout only.", file=sys.stderr)
    except Exception as e:
        print(f"Warning: Could not create file handler for logs: {e}. Using stdout only.", file=sys.stderr)

    return logger

app_logger = setup_logging()