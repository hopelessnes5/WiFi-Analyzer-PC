import unittest
from pathlib import Path
from unittest.mock import patch

import settings_service


class SettingsServiceTests(unittest.TestCase):
    def setUp(self):
        self.path = Path('settings-test.json')
        self.service = settings_service.SettingsService(self.path)

    def test_load_returns_default_settings_when_missing(self):
        with patch('settings_service.read_json', return_value=dict(settings_service.DEFAULT_SETTINGS)):
            self.assertEqual(self.service.load(), settings_service.DEFAULT_SETTINGS)

    def test_save_normalizes_and_persists_settings(self):
        with patch('settings_service.write_json') as write:
            data = self.service.save({
            'aliases': {'A' * 120: 'B' * 120, 'second': 'router'},
            'adapter_id': 'wifi-1', 'refresh_seconds': 500,
            'min_signal': -5, 'hidden': 0,
            }, lambda adapter: adapter == 'wifi-1')
        self.assertEqual(data, {
            'aliases': {'A' * 100: 'B' * 100, 'second': 'router'},
            'adapter_id': 'wifi-1', 'refresh_seconds': 60,
            'min_signal': -30, 'hidden': False,
        })
        write.assert_called_once_with(self.path, data)

    def test_rejects_invalid_alias_adapter_and_numeric_values(self):
        cases = [
            ({'aliases': []}, lambda _: True, 'Неверный формат псевдонимов'),
            ({'aliases': {str(i): i for i in range(301)}}, lambda _: True,
             'Неверный формат псевдонимов'),
            ({'adapter_id': 'missing'}, lambda _: False,
             'Выбранный сетевой адаптер не найден'),
            ({'refresh_seconds': 'not a number'}, lambda _: True,
             'Неверное числовое значение настроек'),
            ([], lambda _: True, 'Ожидается JSON-объект'),
        ]
        for payload, valid, message in cases:
            with self.subTest(payload=payload):
                with self.assertRaisesRegex(ValueError, '^' + message + '$'):
                    self.service.save(payload, valid)

    def test_read_json_uses_default_for_corrupt_file(self):
        with patch.object(Path, 'read_text', side_effect=ValueError('invalid json')):
            self.assertEqual(settings_service.read_json(self.path, {'fallback': True}),
                             {'fallback': True})


if __name__ == '__main__':
    unittest.main()
