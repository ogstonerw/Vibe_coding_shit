# TB-001 · Проверка фермы

Сервер Python 3.12 обслуживает сборку Vite и версионированный локальный API.
Движок Slice 01 остаётся единственным источником расчёта. Отдельная проверка
запускает браузер с тестовой базой, сохраняет снимок и собирает приложение
без записей журнала. Основная проверка проекта не меняется.

Из корня проекта в чистой копии выполнить

```sh
python3 scripts/self_check.py
python3 -m unittest discover -s tests -v
python3 -m compileall -q tradebot_mvp tests dry_run.py farm_server.py
cd apps/bot-farm-ui
npm ci
npm run typecheck
npm run test
npm run build
```

Команды replay и запуска консоли выполняет тест test_entrypoint_from_checkout_with_spaces
из offline-console. В этом изменении нет новой стратегии, бэктеста или изменений sizing.
Отдельных команд форматирования и линтинга в package.json нет.
Откат интерфейса возможен без миграции базы. Для доступа к записям остаётся dry_run.py.
