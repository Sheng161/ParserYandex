import {
  Activity,
  Braces,
  CheckCircle2,
  Clock3,
  Download,
  FileSpreadsheet,
  History,
  ListFilter,
  MonitorUp,
  Pause,
  Play,
  PlusCircle,
  RefreshCw,
  ScanSearch,
  Settings2,
  Square,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import type { FormEvent, ReactNode } from "react";

import { api } from "./api";
import type {
  AppConfig,
  CompanyRecord,
  JobCreate,
  JobSnapshot,
  JobSource,
  JobStatus,
  ViewName,
} from "./types";

const initialForm: JobCreate = {
  source: "both",
  city: "Москва",
  category: "Рестораны",
  limit: 500,
  filters: {
    no_site: true,
    require_phone: true,
    require_email: false,
    require_social: false,
    open_now: false,
    min_rating: 4,
    min_reviews: 10,
  },
};

const viewCopy: Record<ViewName, [string, string]> = {
  new: ["Новый сбор", "Настройте поиск компаний и критерии лидов"],
  results: ["Результаты", "Проверяйте, фильтруйте и выгружайте лиды"],
  history: ["История", "Продолжайте задания и открывайте прошлые выгрузки"],
  api: ["API и CRM", "Подключите внешнюю систему к локальному парсеру"],
  settings: ["Настройки", "Управляйте браузером, задержками и хранением"],
};

const statusLabels: Record<JobStatus, string> = {
  queued: "В очереди",
  running: "Выполняется",
  paused: "Пауза",
  action_required: "Нужно действие",
  completed: "Завершено",
  canceled: "Отменено",
  failed: "Ошибка",
};

function sourceLabel(source: JobSource | string): string {
  if (source === "yandex") return "Яндекс";
  if (source === "two_gis") return "2ГИС";
  return "Оба";
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat("ru-RU", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function Panel({ title, caption, step, children }: { title: string; caption?: string; step?: number; children: ReactNode }) {
  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h2>{title}</h2>
          {caption && <p>{caption}</p>}
        </div>
        {step && <span className="step">{step}</span>}
      </div>
      {children}
    </section>
  );
}

function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (value: boolean) => void; label: string }) {
  return (
    <label className="switch" aria-label={label}>
      <input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} />
      <span />
    </label>
  );
}

function StatusBadge({ status }: { status: JobStatus }) {
  return <span className={`status status-${status}`}>{statusLabels[status]}</span>;
}

export default function App() {
  const [view, setView] = useState<ViewName>("new");
  const [form, setForm] = useState<JobCreate>(initialForm);
  const [categories, setCategories] = useState<string[]>([]);
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [jobs, setJobs] = useState<JobSnapshot[]>([]);
  const [currentJob, setCurrentJob] = useState<JobSnapshot | null>(null);
  const [results, setResults] = useState<CompanyRecord[]>([]);
  const [visibleResults, setVisibleResults] = useState(100);
  const [busy, setBusy] = useState(false);
  const [browserBusy, setBrowserBusy] = useState(false);
  const [cancelBusy, setCancelBusy] = useState(false);
  const [browserMessage, setBrowserMessage] = useState("");
  const [error, setError] = useState("");

  const expectedLeads = useMemo(() => {
    const siteFactor = form.filters.no_site ? 0.34 : 0.74;
    const phoneFactor = form.filters.require_phone ? 0.8 : 1;
    return Math.max(1, Math.round(form.limit * siteFactor * phoneFactor));
  }, [form.filters.no_site, form.filters.require_phone, form.limit]);

  async function refreshJobs() {
    const data = await api.listJobs();
    setJobs(data);
  }

  async function loadResults(job: JobSnapshot) {
    setCurrentJob(job);
    const data = await api.results(job.id);
    setResults(data);
    setVisibleResults(100);
    setView("results");
  }

  useEffect(() => {
    Promise.all([api.config(), api.categories(), api.listJobs()])
      .then(([appConfig, categoryList, jobList]) => {
        setConfig(appConfig);
        setCategories(categoryList);
        setJobs(jobList);
        const latest = jobList.find((job) => job.status === "completed") ?? jobList[0];
        if (latest) {
          setCurrentJob(latest);
          if (latest.status === "completed") {
            api.results(latest.id).then(setResults).catch(() => undefined);
          }
        }
      })
      .catch((reason: Error) => setError(reason.message));
  }, []);

  useEffect(() => {
    if (!currentJob || !["queued", "running", "paused", "action_required"].includes(currentJob.status)) return;
    const timer = window.setInterval(() => {
      api
        .getJob(currentJob.id)
        .then((job) => {
          setCurrentJob(job);
          setJobs((previous) => [job, ...previous.filter((item) => item.id !== job.id)]);
          if (job.status === "completed") {
            api.results(job.id).then((data) => {
              setResults(data);
              setVisibleResults(100);
            }).catch(() => undefined);
          }
        })
        .catch((reason: Error) => setError(reason.message));
    }, 800);
    return () => window.clearInterval(timer);
  }, [currentJob?.id, currentJob?.status]);

  async function startJob(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setBrowserMessage("");
    setError("");
    try {
      const job = await api.createJob(form);
      setCurrentJob(job);
      setJobs((previous) => [job, ...previous]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось запустить задание");
    } finally {
      setBusy(false);
    }
  }

  async function togglePause() {
    if (!currentJob) return;
    const job = currentJob.status === "paused" || currentJob.status === "action_required"
      ? await api.resumeJob(currentJob.id)
      : await api.pauseJob(currentJob.id);
    setCurrentJob(job);
  }

  async function cancelJob() {
    if (!currentJob) return;
    setCancelBusy(true);
    setError("");
    try {
      const job = await api.cancelJob(currentJob.id);
      setCurrentJob(job);
      setJobs((previous) => [job, ...previous.filter((item) => item.id !== job.id)]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось отменить сбор");
    } finally {
      setCancelBusy(false);
    }
  }

  async function openParserBrowser() {
    setBrowserBusy(true);
    setBrowserMessage("");
    setError("");
    try {
      const response = await api.openBrowser();
      setBrowserMessage(`${response.message}. После входа в Яндекс закройте окно перед запуском сбора.`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось открыть Chromium");
    } finally {
      setBrowserBusy(false);
    }
  }

  function updateFilter<Key extends keyof JobCreate["filters"]>(key: Key, value: JobCreate["filters"][Key]) {
    setForm((previous) => ({
      ...previous,
      filters: { ...previous.filters, [key]: value },
    }));
  }

  const navItems: Array<[ViewName, ReactNode, string]> = [
    ["new", <PlusCircle size={18} />, "Новый сбор"],
    ["results", <ListFilter size={18} />, "Результаты"],
    ["history", <History size={18} />, "История"],
    ["api", <Braces size={18} />, "API и CRM"],
    ["settings", <Settings2 size={18} />, "Настройки"],
  ];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark"><ScanSearch size={19} /></span>
          <span><strong>LeadMap</strong><small>Parser workspace</small></span>
        </div>
        <nav>
          {navItems.map(([name, icon, label]) => (
            <button className={view === name ? "active" : ""} key={name} onClick={() => setView(name)}>
              {icon}<span>{label}</span>
            </button>
          ))}
        </nav>
        <div className="agent-state">
          <span className="online-dot" />
          <div><strong>Локальный агент подключён</strong><small>{config?.demo_mode ? "Демо-режим · SQLite" : "Chromium готов · SQLite"}</small></div>
        </div>
      </aside>

      <main className="workspace">
        <header className="topbar">
          <div><h1>{viewCopy[view][0]}</h1><p>{viewCopy[view][1]}</p></div>
          <div className="topbar-actions">
            <button
              className="secondary-button browser-button"
              disabled={browserBusy || config?.browser_launch_available === false}
              onClick={() => void openParserBrowser()}
              title={config?.browser_launch_available === false ? "Запуск программ на вашем ПК недоступен из Vercel" : "Открыть профиль Chromium, используемый парсером"}
            >
              <MonitorUp size={17} />
              {browserBusy ? "Открываем…" : config?.browser_launch_available === false ? "Нужен локальный запуск" : "Открыть Chromium"}
            </button>
            <button className="secondary-button jobs-button" onClick={() => { setView("history"); void refreshJobs(); }}>
              <Activity size={17} /> Заданий: {jobs.length}
            </button>
          </div>
        </header>

        <div className="content">
          {error && <div className="error-banner">{error}<button onClick={() => setError("")}>Закрыть</button></div>}
          {browserMessage && <div className="info-banner">{browserMessage}<button onClick={() => setBrowserMessage("")}>Закрыть</button></div>}

          {view === "new" && (
            <form className="new-layout" onSubmit={startJob}>
              <div className="form-stack">
                <Panel title="Источник данных" caption="Можно объединить выдачу и удалить дубликаты" step={1}>
                  <div className="source-group">
                    {(["yandex", "two_gis", "both"] as JobSource[]).map((source) => (
                      <button
                        type="button"
                        key={source}
                        className={form.source === source ? "selected" : ""}
                        onClick={() => setForm((previous) => ({ ...previous, source }))}
                      >
                        <span className={`source-dot ${source}`} />{sourceLabel(source)}
                      </button>
                    ))}
                  </div>
                </Panel>

                <Panel title="География и категория" caption="Одна категория на задание — более чистая выдача" step={2}>
                  <div className="field-grid">
                    <label><span>Город</span><input value={form.city} onChange={(event) => setForm({ ...form, city: event.target.value })} required /></label>
                    <label><span>Категория</span><input list="category-list" value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })} required /></label>
                    <datalist id="category-list">{categories.map((category) => <option key={category}>{category}</option>)}</datalist>
                    <label className="full-field"><span>Максимум компаний <b>{form.limit.toLocaleString("ru-RU")}</b></span><input type="range" min="50" max="2000" step="50" value={form.limit} onChange={(event) => setForm({ ...form, limit: Number(event.target.value) })} /></label>
                  </div>
                </Panel>

                <Panel title="Фильтры лидов" caption="Применяются после объединения данных" step={3}>
                  <div className="primary-filter">
                    <div><strong>Только компании без сайта</strong><small>Соцсети и карточки агрегаторов не считаются сайтом</small></div>
                    <Toggle checked={form.filters.no_site} onChange={(value) => updateFilter("no_site", value)} label="Только без сайта" />
                  </div>
                  <div className="check-grid">
                    <label><input type="checkbox" checked={form.filters.require_phone} onChange={(event) => updateFilter("require_phone", event.target.checked)} />Обязательно есть телефон</label>
                    <label><input type="checkbox" checked={form.filters.require_social} onChange={(event) => updateFilter("require_social", event.target.checked)} />Есть социальные сети</label>
                    <label><input type="checkbox" checked={form.filters.require_email} onChange={(event) => updateFilter("require_email", event.target.checked)} />Есть email</label>
                    <label><input type="checkbox" checked={form.filters.open_now} onChange={(event) => updateFilter("open_now", event.target.checked)} />Работает сейчас</label>
                  </div>
                  <div className="field-grid filter-selects">
                    <label><span>Минимальный рейтинг</span><select value={form.filters.min_rating ?? ""} onChange={(event) => updateFilter("min_rating", event.target.value ? Number(event.target.value) : null)}><option value="">Любой</option><option value="3.5">от 3.5</option><option value="4">от 4.0</option><option value="4.5">от 4.5</option></select></label>
                    <label><span>Минимум отзывов</span><select value={form.filters.min_reviews ?? ""} onChange={(event) => updateFilter("min_reviews", event.target.value ? Number(event.target.value) : null)}><option value="">Любое количество</option><option value="5">от 5</option><option value="10">от 10</option><option value="50">от 50</option></select></label>
                  </div>
                </Panel>

                {currentJob && ["queued", "running", "paused", "action_required", "completed", "canceled", "failed"].includes(currentJob.status) && (
                  <Panel title={currentJob.status === "completed" ? "Сбор завершён" : currentJob.status === "canceled" ? "Сбор отменён" : "Текущее задание"} caption={currentJob.message}>
                    <div className="progress-head"><StatusBadge status={currentJob.status} /><strong>{currentJob.progress}%</strong></div>
                    <div className="progress-track"><span style={{ width: `${currentJob.progress}%` }} /></div>
                    <div className="stats-grid">
                      <div><strong>{currentJob.processed}</strong><small>обработано</small></div>
                      <div><strong>{currentJob.leads}</strong><small>лидов</small></div>
                      <div><strong>{currentJob.duplicates}</strong><small>дубликатов</small></div>
                      <div><strong>{currentJob.errors}</strong><small>ошибок</small></div>
                    </div>
                    <div className="progress-actions">
                      {["running", "paused", "action_required"].includes(currentJob.status) && <button type="button" className="secondary-button" onClick={() => void togglePause()}>{currentJob.status === "running" ? <><Pause size={16} />Пауза</> : <><Play size={16} />Продолжить</>}</button>}
                      {["queued", "running", "paused", "action_required"].includes(currentJob.status) && <button type="button" className="danger-button" disabled={cancelBusy} onClick={() => void cancelJob()}><Square size={15} />{cancelBusy ? "Отменяем…" : "Отменить сбор"}</button>}
                      {currentJob.status === "completed" && <button type="button" className="primary-button compact" onClick={() => void loadResults(currentJob)}><ListFilter size={16} />Открыть результаты</button>}
                    </div>
                  </Panel>
                )}
              </div>

              <aside className="summary-column">
                <Panel title="Параметры задачи" caption="Проверьте перед запуском">
                  <dl className="summary-list">
                    <div><dt>Источники</dt><dd>{sourceLabel(form.source)}</dd></div>
                    <div><dt>Локация</dt><dd>{form.city || "Не указана"}</dd></div>
                    <div><dt>Категория</dt><dd>{form.category || "Не указана"}</dd></div>
                    <div><dt>Лимит</dt><dd>{form.limit.toLocaleString("ru-RU")}</dd></div>
                    <div><dt>Главный фильтр</dt><dd>{form.filters.no_site ? "Нет сайта" : "Любые"}{form.filters.require_phone ? " + телефон" : ""}</dd></div>
                  </dl>
                  <div className="lead-estimate"><strong>≈ {expectedLeads}</strong><span>ожидаемых целевых лидов</span></div>
                  <button className="primary-button" disabled={busy || (currentJob ? ["queued", "running", "paused", "action_required"].includes(currentJob.status) : false)} type="submit"><Play size={17} />{busy ? "Запускаем…" : "Запустить сбор"}</button>
                </Panel>
              </aside>
            </form>
          )}

          {view === "results" && (
            <section>
              <div className="section-heading">
                <div><h2>{currentJob ? `${currentJob.category}: найденные лиды` : "Результаты"}</h2><p>{currentJob ? `${results.length} компаний · ${currentJob.city} · ${sourceLabel(currentJob.source)}` : "Сначала запустите сбор"}</p></div>
                {currentJob && <a className="primary-button compact" href={api.exportUrl(currentJob.id)}><FileSpreadsheet size={17} />Скачать Excel</a>}
              </div>
              <div className="panel table-panel">
                {results.length ? (
                  <><div className="table-scroll"><table><thead><tr><th>Компания</th><th>Телефон</th><th>Рейтинг</th><th>Сайт</th><th>Источник</th></tr></thead><tbody>{results.slice(0, visibleResults).map((company) => <tr key={`${company.source}-${company.source_id}`}><td><strong>{company.name}</strong><small>{company.address}</small></td><td>{company.phones.join(", ") || "—"}</td><td>{company.rating ? `${company.rating} · ${company.reviews ?? 0}` : "—"}</td><td>{company.website ? <a href={company.website} target="_blank" rel="noreferrer">Открыть</a> : <span className="no-site">Нет сайта</span>}</td><td><span className="source-badge">{sourceLabel(company.source)}</span></td></tr>)}</tbody></table></div>{visibleResults < results.length && <div className="table-more"><button className="secondary-button" onClick={() => setVisibleResults((count) => count + 100)}>Показать ещё 100</button><span>Показано {Math.min(visibleResults, results.length)} из {results.length}</span></div>}</>
                ) : <div className="empty-state"><ListFilter size={28} /><h3>Результатов пока нет</h3><p>Завершите первый сбор или откройте задание из истории.</p></div>}
              </div>
            </section>
          )}

          {view === "history" && (
            <section>
              <div className="section-heading"><div><h2>История заданий</h2><p>Локальные сборы и сохранённые результаты</p></div><button className="secondary-button" onClick={() => void refreshJobs()}><RefreshCw size={16} />Обновить</button></div>
              <div className="history-list">
                {jobs.map((job) => <button className="history-row" key={job.id} onClick={() => void loadResults(job)}><span><strong>{job.category}{job.filters.no_site ? " без сайта" : ""}</strong><small>{job.city} · {sourceLabel(job.source)}</small></span><StatusBadge status={job.status} /><span>{job.leads} лидов</span><time>{formatDate(job.updated_at)}</time></button>)}
                {!jobs.length && <div className="empty-state panel"><Clock3 size={28} /><h3>История пуста</h3><p>Запустите первое задание.</p></div>}
              </div>
            </section>
          )}

          {view === "api" && (
            <div className="api-layout">
              <Panel title="Ключ интеграции" caption="Хранится локально в .env и не попадает в GitHub">
                <div className="api-key-row"><code>{config?.api_key_configured ? "lp_live_••••••••••••••••" : "Ключ ещё не создан"}</code><span className="status status-completed">{config?.api_key_configured ? "Настроен" : "Не настроен"}</span></div>
                <p className="helper-copy">Новый ключ: <code>python launcher.py generate-api-key</code></p>
              </Panel>
              <Panel title="Пример запроса" caption="Создание задания из будущей CRM">
                <pre>{`POST /api/v1/jobs\nX-API-Key: lp_live_••••••••\nContent-Type: application/json\n\n{\n  "source": "both",\n  "city": "Москва",\n  "category": "Рестораны",\n  "filters": { "no_site": true, "require_phone": true }\n}`}</pre>
              </Panel>
            </div>
          )}

          {view === "settings" && (
            <Panel title="Настройки локального парсера" caption="Безопасные значения для стабильного сбора">
              <div className="settings-list">
                <div><span><strong>Режим браузера</strong><small>Видимый режим упрощает обработку капчи</small></span><select defaultValue={config?.browser_mode ?? "visible"}><option value="visible">Видимый</option><option value="headless">Headless</option></select></div>
                <div><span><strong>Задержка между карточками</strong><small>Небольшая пауза снижает вероятность ограничений</small></span><select defaultValue="2-4"><option value="1-2">1–2 сек.</option><option value="2-4">2–4 сек.</option><option value="4-7">4–7 сек.</option></select></div>
                <div><span><strong>Автовосстановление</strong><small>Продолжать с последней сохранённой карточки</small></span><Toggle checked onChange={() => undefined} label="Автовосстановление" /></div>
                <div><span><strong>Папка экспорта</strong><small>Excel-файлы и журналы заданий</small></span><code>exports/</code></div>
              </div>
            </Panel>
          )}
        </div>
      </main>
    </div>
  );
}
