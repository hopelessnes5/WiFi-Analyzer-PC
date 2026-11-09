# WiFi Analyzer PC · Material Design 3 Compact · v1.4

Основа: загруженный пользователем UI/UX Pro Max 2.15.0; локальный поиск дизайн-системы и рекомендаций по плотным операционным панелям и графикам. Предыдущий `MASTER.md` описывает устаревшую v1.3 и оставлен для истории.

## Визуальные токены

- Surface/background: `#101318`; tonal surface `#1c2028`; tonal high `#252a34`.
- Primary action: `#f3d586` (тёплый контрастный жёлтый, согласованный с Android-прототипом).
- On surface: `#e9eaf2`; secondary: `#afb9c9`; outline `#353b47`.
- Positive: `#81dcb1`; warning: `#edbd87`; destructive: `#f5a5a9`.
- Радиусы: карточки 16px, кнопки 12px, группы и chips 22–28px.
- Шаги отступов: 4 / 8 / 12 / 16 px; уплотнённые типовые размеры для технич. панели.

## Раскладка

- Desktop ≥ 801px: fixed navigation rail 88px (76px на промежуточной ширине), sticky topbar 56px, strip 51px.
- Desktop overview ≥ 1310px: три параллельные панели обзорных данных, без вертикального стека.
- Desktop channel chart: высота зависит от окна `clamp(220px,29dvh,290px)`.
- Mobile ≤ 800px: bottom navigation, drawer для остальных разделов, segmented speed panels.
- Keyboard focus `2px`, reduced motion, текстовые числовые индикаторы рядом с цветовой кодировкой.

## Ограничения стороннего контента

2ip.io iframe нельзя перекрасить прямыми CSS-переменными: CSS-фильтр применяется ко всему кадру и обратим. Информация speed test остаётся внутри чужого iframe, не парсится и не подменяется.
