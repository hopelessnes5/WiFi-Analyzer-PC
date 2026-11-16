"""Optional offline Mi Home SQLite catalog, kept separate from IEEE OUI database.

Only exact Xiaomi model IDs or explicit MAC-to-model links may identify a model.
OUI identifies manufacturer only and must not imply a specific device model.
"""
from pathlib import Path
from contextlib import closing
import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import zipfile

MODEL_PATTERN = re.compile(r'^[a-zA-Z0-9][a-zA-Z0-9_-]*(?:\.[a-zA-Z0-9_-]+){2,}$')
MAC_PATTERN = re.compile(r'^(?:[0-9A-F]{2}:){5}[0-9A-F]{2}$')
MAX_UPLOAD = 65 * 1024 * 1024
MAX_DATABASE = 85 * 1024 * 1024


class CatalogError(ValueError):
    pass


def normal_mac(value):
    mac = str(value or '').upper().replace('-', ':')
    return mac if MAC_PATTERN.fullmatch(mac) else None


def valid_model(value):
    model = str(value or '').strip()
    return model if len(model) <= 150 and MODEL_PATTERN.fullmatch(model) else None


class MiHomeCatalog:
    def __init__(self, data_dir):
        self.root = Path(data_dir)
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / 'mihome_devices.sqlite'
        self.config_path = self.root / 'mihome_catalog_config.json'
        self.links_path = self.root / 'mihome_device_links.json'
        self._lock = threading.RLock()

    def _read_dict(self, path):
        try:
            obj = json.loads(path.read_text('utf-8'))
            return obj if isinstance(obj, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_dict(self, path, obj):
        tmp = path.with_name(path.name + '.tmp')
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(tmp, path)

    def is_enabled(self):
        return bool(self._read_dict(self.config_path).get('enabled', True))

    def active(self):
        return self.is_enabled() and self.db_path.is_file()

    @staticmethod
    def _connect(path):
        conn = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro&immutable=1', uri=True, timeout=2)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA query_only=ON')
        return conn

    @classmethod
    def validate(cls, path, thorough=True):
        p = Path(path)
        if not p.is_file() or p.stat().st_size > MAX_DATABASE or p.stat().st_size < 4096:
            raise CatalogError('Файл базы SQLite имеет недопустимый размер.')
        with p.open('rb') as f:
            if f.read(16) != b'SQLite format 3\x00':
                raise CatalogError('Выбранный файл не является базой SQLite.')
        try:
            # sqlite3.Connection.__exit__ commits/rolls back but does not close.
            # Close explicitly so imported DB files can be replaced on Windows.
            with closing(cls._connect(p)) as conn:
                tables = {r['name'] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if not {'devices', 'device_catalog', 'metadata'}.issubset(tables):
                    raise CatalogError('База не похожа на каталог Mi Home: нет таблиц devices, device_catalog, metadata.')
                columns = {r['name'] for r in conn.execute('PRAGMA table_info(devices)')}
                if not {'model','name','name_region','category_name','in_product_catalog'}.issubset(columns):
                    raise CatalogError('В базе отсутствуют необходимые поля моделей.')
                columns = {r['name'] for r in conn.execute('PRAGMA table_info(device_catalog)')}
                if not {'region','model','name','category_name'}.issubset(columns):
                    raise CatalogError('В базе отсутствуют региональные записи.')
                total = conn.execute('SELECT COUNT(*) FROM devices').fetchone()[0]
                if not 1 <= total <= 150000:
                    raise CatalogError('Каталог пуст или превышает предел записей.')
                if thorough and conn.execute('PRAGMA quick_check(1)').fetchone()[0] != 'ok':
                    raise CatalogError('SQLite сообщает о повреждении базы данных.')
                src = conn.execute("SELECT value FROM metadata WHERE key='source_apk'").fetchone()
                return {'records': total, 'source': str(src[0])[:100] if src else 'Mi Home SQLite'}
        except sqlite3.DatabaseError as exc:
            raise CatalogError('Не удалось прочитать SQLite: ' + str(exc)[:180]) from exc

    def status(self):
        installed = self.db_path.is_file()
        result = {'installed': installed, 'enabled': self.is_enabled(),
                  'active': False, 'size_bytes': self.db_path.stat().st_size if installed else 0,
                  'records': 0, 'links': len(self._read_dict(self.links_path)),
                  'filename': self.db_path.name, 'path_hint': 'data/' + self.db_path.name,
                  'offline': True}
        if installed:
            try:
                result.update(self.validate(self.db_path, thorough=False))
                result['active'] = result['enabled']
            except (CatalogError, OSError) as exc:
                result['error'] = str(exc)
        return result

    def set_enabled(self, enabled):
        if not isinstance(enabled, bool):
            raise CatalogError('Поле enabled должно быть true или false.')
        with self._lock:
            if enabled and not self.db_path.exists():
                raise CatalogError('Сначала загрузите базу Mi Home.')
            self._write_dict(self.config_path, {'enabled': enabled})
        return self.status()

    def import_local_candidates(self):
        """Pick up a catalog manually copied into the data folder.

        A user who drops the exported .sqlite next to settings.json expects it
        to be used without hunting through the web form. Only files passing
        the same schema validation as an upload are promoted.
        """
        if self.db_path.exists():
            return None
        candidates = [p for p in sorted(self.root.iterdir())
                      if p.is_file() and p.suffix.lower() in ('.sqlite', '.db')
                      and p.name != self.db_path.name
                      and not p.name.startswith(('mihome_import_', 'mihome_upload_'))]
        for candidate in candidates:
            try:
                return {'source': candidate.name, **self.import_file(candidate)}
            except (CatalogError, OSError):
                continue
        return None

    def import_file(self, incoming_path):
        """Accept standalone SQLite or ZIP containing the exported Mi Home SQLite."""
        incoming = Path(incoming_path)
        if not incoming.is_file() or incoming.stat().st_size > MAX_UPLOAD:
            raise CatalogError('Файл превышает допустимый размер (65 МиБ).')
        candidate = None
        try:
            with tempfile.NamedTemporaryFile(prefix='mihome_import_', suffix='.sqlite', dir=self.root, delete=False) as tmp:
                candidate = Path(tmp.name)
                with incoming.open('rb') as infile:
                    signature = infile.read(4)
                    infile.seek(0)
                    if signature == b'PK\x03\x04':
                        with zipfile.ZipFile(infile) as archive:
                            items = [v for v in archive.infolist() if
                                     not v.is_dir() and v.filename.lower().endswith(('.sqlite','.db')) and
                                     4096 <= v.file_size <= MAX_DATABASE]
                            if len(items) != 1:
                                raise CatalogError('ZIP должен содержать ровно одну базу устройств .sqlite/.db.')
                            with archive.open(items[0]) as content:
                                shutil.copyfileobj(content, tmp, length=1024*1024)
                    else:
                        shutil.copyfileobj(infile, tmp, length=1024*1024)
            self.validate(candidate, thorough=True)
            with self._lock:
                os.replace(candidate, self.db_path)
                self._write_dict(self.config_path, {'enabled': True})
            return self.status()
        except (OSError, sqlite3.Error, zipfile.BadZipFile) as exc:
            raise CatalogError('Ошибка импорта базы: ' + str(exc)[:180]) from exc
        finally:
            if candidate is not None:
                candidate.unlink(missing_ok=True)

    def get(self, model):
        model = valid_model(model)
        if not model or not self.active(): return None
        try:
            with closing(self._connect(self.db_path)) as conn:
                r = conn.execute('SELECT model, name, name_region, category_name '
                                 'FROM devices WHERE model=? AND in_product_catalog=1 LIMIT 1', (model,)).fetchone()
                if r is None: return None
                return {'model':r['model'], 'name':r['name'] or '', 'region':r['name_region'] or '',
                        'category':r['category_name'] or '', 'source':'Mi Home 11.9.705'}
        except (sqlite3.Error, OSError):
            return None

    def search(self, q, limit=30):
        if not self.active(): raise CatalogError('Каталог Mi Home не подключён.')
        q = str(q or '').strip()
        if not 2 <= len(q) <= 80: raise CatalogError('Введите от 2 до 80 символов поиска.')
        escaped = q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
        pattern = '%' + escaped + '%'
        limit = min(40, max(1, int(limit)))
        try:
            with closing(self._connect(self.db_path)) as conn:
                records = conn.execute('''SELECT model, name, name_region, category_name
                    FROM devices WHERE in_product_catalog=1 AND
                    (model LIKE ? ESCAPE '\\' COLLATE NOCASE OR name LIKE ? ESCAPE '\\' COLLATE NOCASE)
                    ORDER BY CASE WHEN lower(model)=lower(?) THEN 0
                                  WHEN lower(name)=lower(?) THEN 1
                                  WHEN lower(name) LIKE lower(?) THEN 2 ELSE 3 END,
                             CASE WHEN name_region='ru-ru' THEN 0 ELSE 1 END, name
                    LIMIT ?''',(pattern,pattern,q,q,q+'%',limit)).fetchall()
            return [{'model':r['model'], 'name':r['name'] or '', 'region':r['name_region'] or '',
                     'category':r['category_name'] or ''} for r in records]
        except sqlite3.DatabaseError as exc:
            raise CatalogError('Ошибка поиска в базе: ' + str(exc)[:180]) from exc

    def linked_model(self, mac):
        mac = normal_mac(mac)
        if mac is None: return None
        with self._lock:
            return valid_model(self._read_dict(self.links_path).get(mac))

    def link(self, mac, model):
        mac, model = normal_mac(mac), valid_model(model)
        if mac is None: raise CatalogError('Некорректный MAC-адрес.')
        if not model: raise CatalogError('Некорректный идентификатор модели.')
        if self.get(model) is None: raise CatalogError('Модель отсутствует в подключённом каталоге.')
        with self._lock:
            links = self._read_dict(self.links_path)
            if len(links) >= 2000 and mac not in links: raise CatalogError('Превышено число привязок.')
            links[mac] = model
            self._write_dict(self.links_path, links)
        return {'mac':mac, 'model':model, 'linked':True}

    def unlink(self, mac):
        mac = normal_mac(mac)
        if mac is None: raise CatalogError('Некорректный MAC-адрес.')
        with self._lock:
            links = self._read_dict(self.links_path)
            links.pop(mac, None)
            self._write_dict(self.links_path, links)
        return {'mac':mac, 'linked':False}
