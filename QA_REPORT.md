# Проверка WiFi Analyzer PC v1.7.1

## Подтверждено извлечением из RA67 1.0.105

- Исходный ZIP распакован, из UBI-образа извлечён SquashFS, прочитаны исходные HTML-шаблоны и расшифрованы строковые константы Lua bytecode Fate/Z.
- `/usr/lib/lua/luci/view/web/inc/aprouterchange.js.htm` и `/usr/lib/lua/luci/view/web/inc/netmod.js.htm` выполняют GET `api/xqnetwork/wifi_list`.
- Lua-контроллер `luci/controller/api/xqnetwork.lua` регистрирует `wifi_list` → `getScanList`.
- `getScanList` вызывает `XQWifiUtil.apcli_get_scanlist`, а та инициирует `apcli_set_scan`, затем `sleep 2` и чтение `scanlist` по одному или нескольким интерфейсам. Для RA67 предусмотрена ветка с `iwlist <interface> scanning`.
- В APK Xiaomi Router 4.3.2 также присутствует строка `/api/xqnetwork/wifi_list`.
- `misystem/channel_scan_start` и `misystem/channel_scan_result` зарегистрированы, но предназначены для выбора/оценки каналов, а не списка соседних BSSID.

## Исправления

- Отдельный сетевой тайм-аут для активного сканирования через роутер: 30 секунд вместо 6.
- Браузерный тайм-аут сканирования: 45 секунд вместо 20.
- Более понятное объяснение ошибки ожидания.
- Параметры авторизации, сохранения пароля и набор разрешённых read-only API не изменены.

## Тестирование

- `python -m unittest discover -s tests -q`: **40 тестов OK**.
- `python -m py_compile app.py router_miwifi.py native_wifi.py`: OK.
- `node --check web/app.js`: OK.
- Интеграционный тест с реальным маршрутизатором RA67 не выполнялся; его доступность и нагрузка на радиомодуль зависят от конфигурации Mesh/firmware.
