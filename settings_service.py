"""Persistence and validation for user-visible application settings."""
import json
from pathlib import Path
import threading


DEFAULT_SETTINGS = {
    'aliases': {}, 'refresh_seconds': 4, 'min_signal': -100,
    'hidden': True, 'adapter_id': None,
}


def read_json(file, default):
    try:
        return json.loads(Path(file).read_text('utf-8'))
    except (OSError, ValueError):
        return default


def write_json(file, payload):
    """Atomically replace a JSON file using the existing sibling-temp strategy."""
    file = Path(file)
    tmp = Path(str(file) + '.tmp')
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding='utf-8')
    tmp.replace(file)


class SettingsService:
    """Validate and persist settings without depending on HTTP request objects."""

    def __init__(self, path, lock=None):
        self.path = Path(path)
        self.lock = lock or threading.Lock()

    def load(self):
        return read_json(self.path, dict(DEFAULT_SETTINGS))

    def save(self, payload, valid_adapter):
        if not isinstance(payload, dict):
            raise ValueError('Ожидается JSON-объект')
        aliases = payload.get('aliases', {})
        if not isinstance(aliases, dict) or len(aliases) > 300:
            raise ValueError('Неверный формат псевдонимов')
        adapter_id = payload.get('adapter_id') or None
        if adapter_id is not None:
            if (not isinstance(adapter_id, str) or len(adapter_id) > 100
                    or not valid_adapter(adapter_id)):
                raise ValueError('Выбранный сетевой адаптер не найден')
        try:
            refresh_seconds = max(2, min(60, int(payload.get('refresh_seconds', 4))))
            min_signal = max(-100, min(-30, int(payload.get('min_signal', -100))))
        except (TypeError, ValueError, OverflowError):
            raise ValueError('Неверное числовое значение настроек') from None
        data = {
            'aliases': {str(k)[:100]: str(v)[:100] for k, v in aliases.items()},
            'adapter_id': adapter_id,
            'refresh_seconds': refresh_seconds,
            'min_signal': min_signal,
            'hidden': bool(payload.get('hidden', True)),
        }
        with self.lock:
            write_json(self.path, data)
        return data
