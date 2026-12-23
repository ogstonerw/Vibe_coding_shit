import { useEffect, useRef, useState } from "react";
import { PixelSprite } from "../components/PixelSprite";

const examples = [
  ["1", "LONG", "Скальпинг", "Вход 94700 · Стоп 92900"],
  ["2", "SHORT", "Интрадей", "Вход 95000 · Стоп 97000"],
  ["3", "Без стопа", "Проверка отказа", "Вход 94700 · Нет стопа"],
];

interface Plan {
  symbol: "BTCUSDT";
  side: "LONG" | "SHORT";
  order_type: "LIMIT";
  entry: string;
  stop: string;
  quantity: string;
  notional: string;
  risk_amount: string;
  risk_budget: string;
}
interface Decision {
  timestamp: string;
  source: string;
  reason: string;
  disposition: "accepted" | "rejected";
  plan: Plan | null;
}
interface Snapshot {
  history: Decision[];
  events: number;
  plans: number;
  result: Decision | null;
  disposition: Decision["disposition"] | "duplicate" | null;
}

function valid(row: Decision) {
  const p = row.plan;
  return ["intraday", "scalping"].includes(row.source) &&
    typeof row.timestamp === "string" && typeof row.reason === "string" &&
    (row.disposition === "rejected" ? p === null :
      row.disposition === "accepted" && p?.symbol === "BTCUSDT" &&
      p.order_type === "LIMIT" && ["LONG", "SHORT"].includes(p.side) &&
      [p.entry, p.stop, p.quantity, p.notional, p.risk_amount, p.risk_budget]
        .every(value => typeof value === "string" && /^[0-9]+(\.[0-9]+)?$/.test(value)));
}

function Stamp({ row }: { row: Decision }) {
  return <small>{row.source} · {row.timestamp.replace("T", " ").replace("Z", "")} UTC</small>;
}

function Result({ row }: { row: Decision }) {
  const p = row.plan;
  if (!p) {
    return <div className="dry-rejection">
      <strong>Отклонено</strong>
      <p>{row.reason === "MISSING_STOP" ? "В сигнале отсутствует стоп. План не создан."
        : row.reason === "MAX_ACTIVE_SETUPS_REACHED" ? "Достигнут лимит в 5 планов."
        : "План не создан."}</p>
      <code>{row.reason}</code><br /><Stamp row={row} />
    </div>;
  }
  return <div data-testid="plan">
    <strong className="dry-pair">{p.symbol} · {p.side} · {p.order_type}</strong>
    <Stamp row={row} />
    <dl className="dry-fields">
      <div><dt>Вход</dt><dd>{p.entry} USDT</dd></div>
      <div><dt>Стоп</dt><dd>{p.stop} USDT</dd></div>
      <div><dt>Объём</dt><dd>{p.quantity} BTC</dd></div>
      <div><dt>Номинал</dt><dd>{p.notional} USDT</dd></div>
      <div><dt>Риск первой части / бюджет</dt><dd>{p.risk_amount} из {p.risk_budget} USDT</dd></div>
    </dl>
  </div>;
}

export function DryRunPage() {
  const [example, choose] = useState("1");
  const [data, setData] = useState<Snapshot | null>(null);
  const [row, setRow] = useState<Decision | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const request = useRef<AbortController | null>(null);
  const detail = useRef<HTMLElement>(null);

  async function load(key?: string) {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setRow(null);
    setError("");
    setNotice("");
    const timeout = window.setTimeout(() => controller.abort(), 12000);
    try {
      const response = await fetch("/api/v1/dry-run", {
        signal: controller.signal, mode: "same-origin", credentials: "omit", redirect: "error",
        ...(key && { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ example: key }) }),
      });
      if (!response.ok) throw new Error(String(response.status));
      const next: Snapshot = await response.json();
      if (!Array.isArray(next.history) || !next.history.every(valid) ||
          !Number.isSafeInteger(next.events) || !Number.isSafeInteger(next.plans) ||
          (key && (!next.result || !valid(next.result) ||
            (next.disposition !== "duplicate" && next.disposition !== next.result.disposition)))) {
        throw new Error();
      }
      if (request.current !== controller) return;
      setData(next);
      if (key) {
        setRow(next.result);
        if (next.disposition === "duplicate") setNotice("Уже обработан · Исходное решение без новой записи");
      }
    } catch (reason) {
      if (request.current !== controller) return;
      setData(null);
      setError(reason instanceof Error && reason.message === "409"
        ? "Конфликт данных. Сигнал с этим номером уже отличается от сохранённого."
        : "Ответ не подтверждён. Проверьте START_FARM.cmd и обновите историю.");
    } finally {
      window.clearTimeout(timeout);
      if (request.current === controller) {
        request.current = null;
        setBusy(false);
        if (key) detail.current?.focus();
      }
    }
  }

  useEffect(() => {
    void load();
    return () => {
      request.current?.abort();
      request.current = null;
    };
  }, []);

  return <div className="content-page dry">
    <header className="page-banner">
      <PixelSprite kind="courier" decorative />
      <div><span className="eyebrow">TB-001 · OFFLINE_SIMULATION</span>
        <h1>DRY_RUN</h1>
        <p>Тестовые сигналы BTCUSDT. Расчёт первой части позиции без исполнения.</p>
      </div>
      <strong>SQLite · локально</strong>
    </header>
    <div className="dry-grid">
      <section className="page-section">
        <h2>Тестовый сигнал</h2>
        {examples.map(([key, title, source, hint]) =>
          <button key={key} className="dry-choice" aria-pressed={example === key}
            data-testid={"example-" + key} aria-label={title} disabled={busy}
            onClick={() => { choose(key); setRow(null); setNotice(""); }}>
            <strong>{title}</strong><span>{source}<small>{hint}</small></span>
          </button>)}
        <button className="pixel-button" data-testid="calculate" disabled={busy || !data}
          onClick={() => void load(example)}>Рассчитать план</button>
      </section>
      <section className="page-section dry-result" data-testid="result" aria-live="polite"
        aria-busy={busy} tabIndex={-1} ref={detail}>
        <h2>Торговый план</h2>
        {notice && <p className="dry-note">{notice}</p>}
        {busy ? <p>Обращаемся к журналу…</p> : error ? <p role="alert">{error}</p> :
          row ? <Result row={row} /> :
          <div className="dry-empty"><PixelSprite kind="guardian" decorative />
            <p>Выберите сигнал и нажмите «Рассчитать план» или откройте запись из истории.</p>
          </div>}
      </section>
    </div>
    <section className="page-section" data-testid="history">
      <div className="dry-head">
        <h2>История</h2>
        {data && <strong data-testid="counts">Событий {data.events} · Планов {data.plans}</strong>}
        <button className="pixel-button pixel-button--secondary" disabled={busy}
          onClick={() => void load()}>Обновить историю</button>
      </div>
      {data && !data.events && <p>Журнал пуст. Первое решение появится здесь.</p>}
      {data && data.events > data.history.length && <p>Показаны последние {data.history.length} событий.</p>}
      {data?.history.map((item, index) =>
        <button key={index} data-testid="history-row" className="dry-record" disabled={busy}
          onClick={() => { setRow(item); setNotice("Из истории SQLite"); detail.current?.focus(); }}>
          <strong>{item.plan ? item.plan.symbol + " " + item.plan.side : "Отклонено"}</strong>
          <Stamp row={item} />
          <span>{item.plan ? item.plan.quantity + " BTC" : item.reason} ›</span>
        </button>)}
      <small className="dry-caption">Время тестового сигнала · data/dry_run.sqlite3 · Остальные разделы показывают демонстрационные данные и снимки проверок.</small>
    </section>
  </div>;
}
