import { Link } from "react-router-dom";

export function DocumentationPage() {
  return (
    <div className="content-page">
      <header className="page-banner"><span className="banner-art" aria-hidden="true">▥</span><div><span className="eyebrow">Field guide</span><h1>Документация</h1><p>Как открыть локальную симуляцию и проверить историю сигналов.</p></div><strong>UI v0.1</strong></header>
      <div className="docs-grid">
        <section className="page-section"><div className="section-heading"><span className="section-icon" aria-hidden="true">↟</span><div><span>Navigation</span><h2>Маршруты фермы</h2></div></div><ul className="docs-list"><li><Link to="/">Карта фермы</Link><span>здания, NPC-боты и Owner navigation</span></li><li><Link to="/bots/tb-001">Паспорт TB-001</Link><span>stages, gates и replay pipeline</span></li><li><Link to="/dry-run">DRY_RUN</Link><span>Тестовые сигналы TB-001 и история SQLite</span></li><li><Link to="/test-lab">Test Lab</Link><span>только local mock run</span></li><li><Link to="/risk">Risk Center</Link><span>NOT_EVALUATED + policy ladder</span></li></ul></section>
        <section className="page-section"><div className="section-heading"><span className="section-icon" aria-hidden="true">◆</span><div><span>Safety</span><h2>Что интерфейс не делает</h2></div></div><ul className="docs-locks"><li>Не читает Telegram API</li><li>Не вызывает Bitget API</li><li>Не открывает SQLite напрямую</li><li>Не запускает Python subprocess</li><li>Не авторизует Paper или Live</li></ul></section>
      </div>
      <section className="page-section docs-seam"><div className="section-heading"><span className="section-icon" aria-hidden="true">⚙</span><div><span>Data seam</span><h2>Как устроены данные</h2></div></div><p>Запустите <b>START_FARM.cmd</b>. В DRY_RUN выберите тестовый сигнал и нажмите «Рассчитать план». При повторе откроется сохранённое решение.</p><p>Только DRY_RUN обращается к локальному API <code>/api/v1/dry-run</code>. Сервер использует тот же журнал SQLite, что и консоль. Остальные разделы показывают демонстрационные данные и снимки проверок.</p></section>
    </div>
  );
}
