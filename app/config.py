import os
from dotenv import load_dotenv
from datetime import timedelta
import ssl

basedir = os.path.abspath(os.path.dirname(__file__))
load_dotenv()

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-key'

    DB_USER = os.environ.get('DB_USER', 'backend_user')
    DB_PASSWORD = os.environ.get('DB_PASSWORD', '')
    DB_HOST = os.environ.get('DB_HOST', 'localhost')
    DB_PORT = os.environ.get('DB_PORT', '5432')
    DB_NAME = os.environ.get('DB_NAME', 'backend_db')
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "").replace(
        "postgres://", "postgresql://", 1
    ) or f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:5173")
    
    JWT_SECRET_KEY = os.environ.get('JWT_SECRET_KEY') or 'dev-jwt-key'
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=15)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=30)

    MAX_CONTENT_LENGTH = 1 * 1024 * 1024
    
    HTTP_ALLOW_PRIVATE_HOSTS = os.environ.get("HTTP_ALLOW_PRIVATE_HOSTS") == "1"

    REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    CELERY = {
        "broker_url": REDIS_URL,
        "task_ignore_result": True,
        "task_acks_late": True,
        "task_reject_on_worker_lost": True,
        "worker_prefetch_multiplier": 1,
        "worker_pool": "threads",
        "worker_concurrency": 8,
        "worker_enable_remote_control": False,
        "broker_heartbeat": 0,
        "beat_schedule": {
            "refresh-pipeline-stats": {"task": "stats.refresh", "schedule": 60.0},
        },
    }

    if REDIS_URL.startswith("rediss://"):
        CELERY["broker_use_ssl"] = {"ssl_cert_reqs": ssl.CERT_REQUIRED}