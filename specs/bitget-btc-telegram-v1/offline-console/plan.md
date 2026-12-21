# Запуск и проверка TB-001

Отдельный модуль dry_run.py использует стандартную библиотеку Python 3.12,
фиксированную тестовую конфигурацию и журнал в игнорируемом data/.
START_DRY_RUN.cmd меняет рабочий каталог на корень проекта для своего процесса.
Граница отката — удалить только добавленные файлы консоли, сохранив журнал.
Все проверки использовать с синтетическими данными. Для replay нужна новая БД.

```sh
python3 scripts/self_check.py
python3 -m unittest discover -s tests -v
python3 -m compileall -q tradebot_mvp tests dry_run.py
python3 -m tradebot_mvp replay --input tests/fixtures/mvp_signals.jsonl --config config/mvp-offline-demo.toml --db /tmp/tradebot-mvp-demo.sqlite3
python3 dry_run.py demo
python3 dry_run.py history
```

Тест demo охватывает приём LONG, повтор и отказ без стопа. History читает
сохранённые записи после закрытия первого процесса. Финансовая модель,
исторический импорт и стратегии не меняются. Отдельных команд бэктеста,
форматтера, линтера и статического анализатора в плане Slice 01 нет.
