import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


@dataclass
class Settings:
    database_path: str = 'data/arena.sqlite3'
    public_base_url: str = 'http://localhost:8000'
    app_secret: str = ''
    host_create_secret: str = ''
    dev_mode: bool = False
    max_active_rooms: int = 20
    room_retention_days: int = 7
    create_limit: int = 5
    seat_limit: int = 60
    sse_ip_limit: int = 5
    sse_room_limit: int = 20

    @classmethod
    def from_env(cls):
        settings = cls(**{k: (os.getenv(k.upper(), str(v)).lower() == 'true' if isinstance(v, bool)
                             else int(os.getenv(k.upper(), v)) if isinstance(v, int)
                             else os.getenv(k.upper(), v)) for k, v in cls().__dict__.items()})
        if settings.dev_mode and not settings.app_secret:
            secret_file = Path(settings.database_path).parent / '.dev-secret'
            secret_file.parent.mkdir(parents=True, exist_ok=True)
            if not secret_file.exists():
                secret_file.write_text(secrets.token_urlsafe(48), encoding='utf-8')
            settings.app_secret = secret_file.read_text(encoding='utf-8').strip()
        settings.validate()
        return settings

    def validate(self):
        url = urlsplit(self.public_base_url)
        if url.scheme not in ('http', 'https') or not url.netloc or url.path not in ('', '/') or url.query or url.fragment or url.username:
            raise ValueError('PUBLIC_BASE_URL must be a configured origin')
        self.public_base_url = self.public_base_url.rstrip('/')
        if len(self.app_secret) < 32:
            raise ValueError('APP_SECRET must contain at least 32 characters')
        if not self.dev_mode and (url.scheme != 'https' or len(self.host_create_secret) < 16):
            raise ValueError('Production requires HTTPS and HOST_CREATE_SECRET (16+ characters)')
        if not self.dev_mode and self.room_retention_days < 7:
            raise ValueError('Production retention must be at least 7 days')
