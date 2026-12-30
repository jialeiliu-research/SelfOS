import { useEffect, useRef, useState } from "react";
import { request, stream, upload } from "./api";
import { Button, Dialog, Alert, Highlight } from "./components";
import { Tools } from "./Tools";
import { Timeline, Corrections, Relations, Changes } from "./RecordTools";
import { type Data, Estimate, blocked, updateRoots } from "./advanced-common";
import { storage, store, translate } from "./i18n";
import type { Key } from "./i18n";
import type {
  Locale,
  AuthStatus,
  LibraryPage,
  Category,
  Summary,
  Detail,
  Source,
  Model,
  Answer,
  Context,
  Onboarding,
  Preview,
  ImportCenter,
  Job,
} from "./types";

function useLoad<T>(path: string, revision = 0) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<unknown>();
  useEffect(() => {
    const c = new AbortController();
    setData(undefined);
    setError(undefined);
    request<T>(path, undefined, c.signal)
      .then((x) => {
        if (!c.signal.aborted) setData(x);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(e);
      });
    return () => c.abort();
  }, [path, revision]);
  return { data, error };
}
type PanelProps = { locale: Locale; onClose: () => void };
export default function App() {
  const [locale, setLocale] = useState<Locale>(
    storage("selfos-lang", "en") === "zh-CN" ? "zh-CN" : "en",
  );
  const t = (k: Key) => translate(locale, k);
  const [theme, setTheme] = useState(storage("selfos-theme", "light"));
  const [auth, setAuth] = useState<AuthStatus>();
  const [error, setError] = useState<unknown>();
  const [panel, setPanel] = useState(
    ["/life", "/legacy"].includes(window.location.pathname) ? "tools" : "",
  );
  const [toolRecord, setToolRecord] = useState("");
  const [initialQuestion, setInitialQuestion] = useState("");
  const [revision, setRevision] = useState(0);
  const refreshAuth = () =>
    request<AuthStatus>("/auth/status").then(setAuth).catch(setError);
  useEffect(() => {
    refreshAuth();
    const expired = () => {
      setAuth(undefined);
      setPanel("");
      setToolRecord("");
      setInitialQuestion("");
      refreshAuth();
    };
    window.addEventListener("selfos-auth-required", expired);
    const updated = () => setRevision((x) => x + 1);
    window.addEventListener("selfos-knowledge-updated", updated);
    return () => {
      window.removeEventListener("selfos-auth-required", expired);
      window.removeEventListener("selfos-knowledge-updated", updated);
    };
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.lang = locale;
    store("selfos-theme", theme);
    store("selfos-lang", locale);
  }, [theme, locale]);
  return (
    <>
      <header className="topbar">
        <a className="brand" href="/">
          SelfOS<span>PERSONAL KNOWLEDGE</span>
        </a>
        <nav>
          <Button onClick={() => setLocale(locale === "en" ? "zh-CN" : "en")}>
            {locale === "en" ? "中文" : "English"}
          </Button>
          <Button
            aria-label={t("theme")}
            onClick={() => setTheme(theme === "light" ? "dark" : "light")}
          >
            {theme === "light" ? "◐" : "◑"}
          </Button>
          {auth?.authenticated && (
            <>
              <Button onClick={() => setPanel("model")}>{t("model")}</Button>
              <Button onClick={() => setPanel("password")}>
                {t("changePassword")}
              </Button>
              <Button
                onClick={async () => {
                  try {
                    await request("/auth/logout", {});
                    setPanel("");
                    setAuth({ state: "ready", authenticated: false });
                  } catch (e) {
                    setError(e);
                  }
                }}
              >
                {t("signout")}
              </Button>
            </>
          )}
        </nav>
      </header>
      <main>
        <Alert error={error} locale={locale} />
        {!auth ? (
          <p>
            {t("loading")} <Button onClick={refreshAuth}>{t("retry")}</Button>
          </p>
        ) : !auth.authenticated ? (
          <Auth locale={locale} state={auth.state} onDone={refreshAuth} />
        ) : (
          <>
            <section className="hero">
              <p className="eyebrow">{t("local")}</p>
              <h1>{t("title")}</h1>
              <p>{t("intro")}</p>
              <div className="actions">
                <Button primary onClick={() => setPanel("import")}>
                  {t("import")}
                </Button>
                <Button onClick={() => setPanel("chat")}>{t("ask")}</Button>
                <Button onClick={() => setPanel("tools")}>
                  {locale === "en" ? "Tools" : "工具"} ↗
                </Button>
              </div>
            </section>
            <Library locale={locale} revision={revision} />
          </>
        )}
      </main>
      {auth?.authenticated && panel === "model" && (
        <Models locale={locale} onClose={() => setPanel("")} />
      )}{" "}
      {auth?.authenticated && panel === "password" && (
        <Auth
          locale={locale}
          state="change"
          onDone={() => {
            setPanel("");
            refreshAuth();
          }}
          onClose={() => setPanel("")}
        />
      )}{" "}
      {auth?.authenticated && panel === "chat" && (
        <Chat
          locale={locale}
          onClose={() => {
            setPanel("");
            setInitialQuestion("");
          }}
          initialQuestion={initialQuestion}
        />
      )}{" "}
      {auth?.authenticated && panel === "import" && (
        <Import
          locale={locale}
          onClose={() => setPanel("")}
          onDone={() => setRevision((x) => x + 1)}
          onTools={() => setPanel("tools")}
        />
      )}
      {auth?.authenticated && panel === "tools" && (
        <Tools
          locale={locale}
          onClose={() => setPanel("")}
          onDone={() => setRevision((x) => x + 1)}
          onRecord={setToolRecord}
          initialPanel={window.location.pathname === "/life" ? "life" : ""}
          onAsk={(text) => {
            setInitialQuestion(text);
            setPanel("chat");
          }}
        />
      )}
      {auth?.authenticated && toolRecord && (
        <RecordDetail
          id={toolRecord}
          locale={locale}
          onClose={() => setToolRecord("")}
        />
      )}
      <footer>SelfOS · {t("local")}</footer>
    </>
  );
}
function Auth({
  locale,
  state,
  onDone,
  onClose,
}: {
  locale: Locale;
  state: string;
  onDone: () => void;
  onClose?: () => void;
}) {
  const t = (k: Key) => translate(locale, k);
  const [password, setPassword] = useState(""),
    [again, setAgain] = useState(""),
    [current, setCurrent] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState<unknown>(),
    [mismatch, setMismatch] = useState(false);
  const setup = state === "setup",
    change = state === "change";
  const title = t(change ? "changePassword" : setup ? "setup" : "login");
  const form = (
    <form
      className="auth-form"
      onSubmit={async (e) => {
        e.preventDefault();
        if ((setup || change) && password !== again) {
          setMismatch(true);
          return;
        }
        setBusy(true);
        setError(undefined);
        try {
          await request(
            "/auth/" + (change ? "change" : setup ? "setup" : "login"),
            { password, ...(change ? { current_password: current } : {}) },
          );
          onDone();
        } catch (e) {
          setError(e);
        } finally {
          setPassword("");
          setAgain("");
          setCurrent("");
          setBusy(false);
        }
      }}
    >
      <p>{t("passwordHint")}</p>
      {change && (
        <label>
          {t("currentPassword")}
          <input
            type="password"
            autoComplete="current-password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            required
          />
        </label>
      )}
      <label>
        {t("password")}
        <input
          type="password"
          autoComplete={setup || change ? "new-password" : "current-password"}
          minLength={setup || change ? 12 : undefined}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
      </label>
      {(setup || change) && (
        <label>
          {t("passwordAgain")}
          <input
            type="password"
            autoComplete="new-password"
            value={again}
            onChange={(e) => {
              setAgain(e.target.value);
              setMismatch(false);
            }}
            required
          />
        </label>
      )}
      {mismatch && <p role="alert">{t("passwordMismatch")}</p>}
      <Alert error={error} locale={locale} />
      <Button primary type="submit" disabled={busy}>
        {busy ? t("loading") : title}
      </Button>
    </form>
  );
  if (!["ready", "setup", "change"].includes(state))
    return (
      <section className="auth-card">
        <h1>{t("recovery")}</h1>
      </section>
    );
  return onClose ? (
    <Dialog title={title} onClose={onClose}>
      {form}
    </Dialog>
  ) : (
    <section className="auth-card">
      <p className="eyebrow">SelfOS</p>
      <h1>{title}</h1>
      {form}
    </section>
  );
}
function Library({ locale, revision }: { locale: Locale; revision: number }) {
  const t = (k: Key) => translate(locale, k);
  const [query, setQuery] = useState(""),
    [category, setCategory] = useState<Category>("all"),
    [project, setProject] = useState(""),
    [source, setSource] = useState(""),
    [from, setFrom] = useState(""),
    [to, setTo] = useState(""),
    [offset, setOffset] = useState(0),
    [record, setRecord] = useState("");
  const params = new URLSearchParams({
    query,
    category,
    project,
    source,
    date_from: from,
    date_to: to,
    offset: String(offset),
    limit: "20",
  });
  const { data, error } = useLoad<LibraryPage>(
    "/__knowledge__?" + params,
    revision,
  );
  const summary = useLoad<Summary>("/__knowledge_summary__", revision);
  const filters = useLoad<LibraryPage>("/__knowledge__?limit=1", revision);
  const change = (fn: () => void) => {
    fn();
    setOffset(0);
  };
  return (
    <>
      <div className="stats">
        {(
          ["projects", "lessons", "personal_facts", "preferences"] as const
        ).map((k) => (
          <button
            key={k}
            className={category === k ? "stat selected" : "stat"}
            onClick={() => change(() => setCategory(k))}
          >
            <strong>
              {summary.data?.counts[k === "projects" ? "cards" : k] ?? "—"}
            </strong>
            <span>{t(k)}</span>
          </button>
        ))}
      </div>
      <section className="library">
        <div className="section-heading">
          <h2>{t("search")}</h2>
          <Button
            onClick={() =>
              change(() => {
                setQuery("");
                setCategory("all");
                setProject("");
                setSource("");
                setFrom("");
                setTo("");
              })
            }
          >
            {t("clear")}
          </Button>
        </div>
        <label className="search">
          <span className="sr-only">{t("search")}</span>
          <input
            type="search"
            placeholder={t("query")}
            value={query}
            onChange={(e) => change(() => setQuery(e.target.value))}
          />
        </label>
        <div className="tabs">
          {(
            [
              "all",
              "projects",
              "lessons",
              "personal_facts",
              "preferences",
              "history",
            ] as Category[]
          ).map((k) => (
            <Button
              key={k}
              className={k === category ? "active" : ""}
              onClick={() => change(() => setCategory(k))}
            >
              {t(k)}
            </Button>
          ))}
        </div>
        <div className="filters">
          <label>
            {t("allProjects")}
            <select
              value={project}
              onChange={(e) => change(() => setProject(e.target.value))}
            >
              <option value="">{t("allProjects")}</option>
              {filters.data?.filters?.projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("allSources")}
            <select
              value={source}
              onChange={(e) => change(() => setSource(e.target.value))}
            >
              <option value="">{t("allSources")}</option>
              {filters.data?.filters?.sources.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </label>
          <label>
            {t("from")}
            <input
              type="date"
              value={from}
              onChange={(e) => change(() => setFrom(e.target.value))}
            />
          </label>
          <label>
            {t("to")}
            <input
              type="date"
              value={to}
              onChange={(e) => change(() => setTo(e.target.value))}
            />
          </label>
        </div>
        <Alert
          error={error || summary.error || filters.error}
          locale={locale}
        />
        {!data && !error && <p role="status">{t("loading")}</p>}
        {data && (
          <>
            <p className="muted">
              {data.total} {t("found")}
            </p>
            <div className="records">
              {data.items.map((item) => (
                <button
                  className="record"
                  key={item.id}
                  onClick={() => setRecord(item.id)}
                >
                  <div className="record-meta">
                    {t(item.category)} · {item.date}
                    <span>
                      {item.conflict
                        ? t("conflict")
                        : !item.verified
                          ? t("unverified")
                          : item.status}
                    </span>
                  </div>
                  <h3>{item.title}</h3>
                  <p>
                    <Highlight
                      text={item.match_excerpt || item.summary}
                      ranges={item.match_ranges}
                    />
                  </p>
                  <span className="muted">
                    {item.source_count ?? 0} {t("sources")} →
                  </span>
                </button>
              ))}
            </div>
            {!data.items.length && (
              <p className="empty">
                {t(query || category !== "all" ? "noMatches" : "empty")}
              </p>
            )}
            <div className="pagination">
              <Button
                disabled={!offset}
                onClick={() => setOffset((x) => Math.max(0, x - 20))}
              >
                {t("back")}
              </Button>
              <span>
                {offset + 1}–{Math.min(offset + 20, data.total)} / {data.total}
              </span>
              <Button
                disabled={offset + 20 >= data.total}
                onClick={() => setOffset((x) => x + 20)}
              >
                {t("loadMore")}
              </Button>
            </div>
          </>
        )}
      </section>
      {record && (
        <RecordDetail
          id={record}
          locale={locale}
          onClose={() => setRecord("")}
        />
      )}
    </>
  );
}
function RecordDetail({
  id,
  revision = "",
  locale,
  onClose,
}: PanelProps & { id: string; revision?: string }) {
  const t = (k: Key) => translate(locale, k);
  const [offset, setOffset] = useState(0),
    [source, setSource] = useState("");
  const [tool, setTool] = useState(""),
    [related, setRelated] = useState(""),
    [refresh, setRefresh] = useState(0);
  const { data, error } = useLoad<Detail>(
    "/__knowledge_item__?" +
      new URLSearchParams({
        id,
        qa_revision: revision,
        source_offset: String(offset),
      }),
    refresh,
  );
  return (
    <Dialog wide title={t("details")} onClose={onClose}>
      <Alert error={error} locale={locale} />
      {!data && !error && <p>{t("loading")}</p>}
      {data && (
        <>
          <h2>{data.item.title}</h2>
          <div className="actions">
            {data.item.category === "projects" && (
              <Button onClick={() => setTool("timeline")}>
                {locale === "en" ? "Project timeline" : "项目时间线"}
              </Button>
            )}
            {!revision && (
              <Button onClick={() => setTool("correction")}>
                {locale === "en" ? "Correct knowledge" : "更正知识"}
              </Button>
            )}
            <Button onClick={() => setTool("relations")}>
              {locale === "en" ? "Related knowledge" : "关联知识"}
            </Button>
            <Button onClick={() => setTool("changes")}>
              {locale === "en" ? "Record changes" : "记录变更"}
            </Button>
          </div>
          <p className="prose">{data.item.summary}</p>
          {data.item.conflict && <p className="alert">{t("conflict")}</p>}
          {!data.item.verified && <p className="muted">{t("unverified")}</p>}
          {data.item.evidence && (
            <>
              <h3>{t("quote")}</h3>
              <blockquote>{data.item.evidence}</blockquote>
            </>
          )}
          {(["decisions", "blockers", "next_steps"] as const).map((k) =>
            data.item[k]?.length ? (
              <section key={k}>
                <h3>{t(k)}</h3>
                <ul>
                  {data.item[k]?.map((x, i) => (
                    <li key={i}>{x}</li>
                  ))}
                </ul>
              </section>
            ) : null,
          )}
          <h3>{t("sources")}</h3>
          <p className="muted">{t("sourceNote")}</p>
          {data.sources.map((s) => (
            <Button
              className="source-link"
              key={s.id}
              onClick={() => setSource(s.id)}
            >
              {s.file || s.source} →
            </Button>
          ))}
          <div className="actions">
            <Button
              disabled={!offset}
              onClick={() => setOffset(Math.max(0, offset - 50))}
            >
              {t("back")}
            </Button>
            <Button
              disabled={offset + data.sources.length >= data.source_count}
              onClick={() => setOffset(offset + 50)}
            >
              {t("loadMore")}
            </Button>
          </div>
        </>
      )}
      {source && (
        <SourceDetail
          id={source}
          record={id}
          revision={revision}
          locale={locale}
          onClose={() => setSource("")}
        />
      )}
      {tool === "timeline" && (
        <Timeline id={id} locale={locale} onClose={() => setTool("")} />
      )}
      {tool === "correction" && (
        <Corrections
          id={id}
          locale={locale}
          onClose={() => setTool("")}
          onDone={() => {
            setRefresh((x) => x + 1);
            window.dispatchEvent(new Event("selfos-knowledge-updated"));
          }}
        />
      )}
      {tool === "relations" && (
        <Relations
          id={id}
          locale={locale}
          onClose={() => setTool("")}
          onRecord={setRelated}
          onDone={() => setRefresh((x) => x + 1)}
        />
      )}
      {tool === "changes" && (
        <Changes record={id} locale={locale} onClose={() => setTool("")} />
      )}
      {related && (
        <RecordDetail
          id={related}
          locale={locale}
          onClose={() => setRelated("")}
        />
      )}
    </Dialog>
  );
}
function SourceDetail({
  id,
  record,
  revision,
  locale,
  onClose,
}: PanelProps & { id: string; record: string; revision: string }) {
  const [offset, setOffset] = useState(0);
  const { data, error } = useLoad<Source>(
    "/__knowledge_source__?" +
      new URLSearchParams({
        id,
        qa_record: record,
        qa_revision: revision,
        offset: String(offset),
        limit: "24000",
      }),
  );
  const t = (k: Key) => translate(locale, k);
  return (
    <Dialog wide title={t("source")} onClose={onClose}>
      <Alert error={error} locale={locale} />
      {data ? (
        <>
          <p>{data.file}</p>
          <pre className="source-text">{data.text}</pre>
          <div className="actions">
            <Button
              disabled={!offset}
              onClick={() => setOffset(Math.max(0, offset - 24000))}
            >
              {t("back")}
            </Button>
            <Button
              disabled={!data.has_more}
              onClick={() => setOffset(data.next_offset ?? offset + 24000)}
            >
              {t("loadMore")}
            </Button>
          </div>
        </>
      ) : (
        !error && <p>{t("loading")}</p>
      )}
    </Dialog>
  );
}
function Models({ locale, onClose }: PanelProps) {
  const t = (k: Key) => translate(locale, k);
  const [model, setModel] = useState<Model>(),
    [key, setKey] = useState(""),
    [clear, setClear] = useState(false),
    [error, setError] = useState<unknown>(),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState("");
  const [available, setAvailable] = useState<string[]>([]);
  useEffect(() => {
    const c = new AbortController();
    request<Model>("/__model_settings__", undefined, c.signal)
      .then(setModel)
      .catch((e) => {
        if (!c.signal.aborted) setError(e);
      });
    return () => c.abort();
  }, []);
  const act = async (test: boolean) => {
    if (!model) return;
    setBusy(true);
    setError(undefined);
    setNotice("");
    try {
      const body = {
        provider: model.provider,
        model: model.model,
        base_url: model.base_url,
        proxy_mode: model.proxy_mode,
        proxy_url: model.proxy_url || "",
        api_key: key,
        clear_api_key: clear,
      };
      // The backend tests saved settings. Save the visible draft first.
      await request("/__model_settings__", body);
      setModel(await request<Model>("/__model_settings__"));
      setKey("");
      setClear(false);
      const result = test
        ? await request<{ ok?: boolean }>("/__model_test__", {})
        : { ok: true };
      if (test && result.ok !== true) throw Error("invalid_connection_result");
      setNotice(t(test ? "connected" : "saved"));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog title={t("model")} onClose={onClose}>
      <Alert error={error} locale={locale} />
      {model ? (
        <fieldset
          className="form-grid"
          disabled={busy}
          onChange={() => {setNotice('');setAvailable([]);}}
        >
          <label>
            {t("provider")}
            <select
              aria-label={t("provider")}
              value={model.provider}
              onChange={(e) => {
                setKey("");
                setClear(false);
                setNotice("");
                setModel({
                  ...model,
                  provider: e.target.value as Model["provider"],
                  model: "",
                  base_url: "",
                  has_api_key: false,
                });
              }}
            >
              <option value="anthropic">Anthropic</option>
              <option value="openai">OpenAI compatible</option>
            </select>
          </label>
          <label>
            {t("model")}
            <input
              value={model.model}
              onChange={(e) => setModel({ ...model, model: e.target.value })}
            />
          </label>
          <label>
            {t("baseUrl")}
            <input
              value={model.base_url}
              onChange={(e) => setModel({ ...model, base_url: e.target.value })}
            />
          </label>
          <label>
            {t("apiKey")}
            <input
              type="password"
              autoComplete="off"
              aria-label={t("apiKey")}
              value={key}
              onChange={(e) => setKey(e.target.value)}
            />
            <small>
              {t(model.has_api_key ? "keySaved" : "keyMissing")} ·{" "}
              {t("keepKey")}
            </small>
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={clear}
              onChange={(e) => setClear(e.target.checked)}
            />
            {t("clearKey")}
          </label>
          <label>
            {t("proxy")}
            <select
              value={model.proxy_mode}
              onChange={(e) =>
                setModel({ ...model, proxy_mode: e.target.value })
              }
            >
              {(["auto", "direct", "manual"] as const).map((k) => (
                <option key={k} value={k}>
                  {t(k)}
                </option>
              ))}
            </select>
          </label>
          {model.proxy_mode === "manual" && (
            <label>
              {t("proxyUrl")}
              <input
                value={model.proxy_url || ""}
                onChange={(e) =>
                  setModel({ ...model, proxy_url: e.target.value })
                }
              />
            </label>
          )}
          <p role="status" className="success">
            {notice && "✓ " + notice}
          </p>
          <div className="actions">
            <Button primary disabled={busy} onClick={() => act(false)}>
              {t("save")}
            </Button>
            <Button disabled={busy} onClick={() => act(true)}>
              {locale === "en" ? "Save & test connection" : "保存并测试连接"}
            </Button>
            <Button
              disabled={busy}
              onClick={async () => {
                if (!model) return;
                setBusy(true);
                setError(undefined);
                try {
                  const result = await request<{ models: string[] }>(
                    "/__model_list__",
                    {
                      provider: model.provider,
                      model: model.model,
                      base_url: model.base_url,
                      api_key: key,
                      clear_api_key: clear,
                      proxy_mode: model.proxy_mode,
                      proxy_url: model.proxy_url || "",
                    },
                  );
                  if (
                    !Array.isArray(result.models) ||
                    result.models.some((x) => typeof x !== "string")
                  )
                    throw Error("invalid_models");
                  setAvailable(result.models);
                } catch (e) {
                  setError(e);
                } finally {
                  setBusy(false);
                }
              }}
            >
              {locale === "en" ? "Load available models" : "加载可用模型"}
            </Button>
          </div>
          {available.length > 0 && (
            <label>
              {locale === "en" ? "Available models" : "可用模型"}
              <select
                value=""
                onChange={(e) => {
                  setModel({ ...model, model: e.target.value });
                  setNotice("");
                }}
              >
                <option value="">
                  {locale === "en" ? "Choose a model" : "选择模型"}
                </option>
                {available.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          )}
        </fieldset>
      ) : (
        <p>{t("loading")}</p>
      )}
    </Dialog>
  );
}
function Chat({
  locale,
  onClose,
  initialQuestion = "",
}: PanelProps & { initialQuestion?: string }) {
  const t = (k: Key) => translate(locale, k);
  const [mode, setMode] = useState("knowledge"),
    [project, setProject] = useState(""),
    [question, setQuestion] = useState(initialQuestion),
    [messages, setMessages] = useState<
      { role: string; content: string; answer?: Answer }[]
    >([]),
    [busy, setBusy] = useState(false),
    [error, setError] = useState<unknown>(),
    [citation, setCitation] = useState<{ id: string; revision: string }>();
  const controller = useRef<AbortController | undefined>(undefined);
  const { data } = useLoad<{ projects: Context[] }>(
    "/__knowledge_qa_context__",
  );
  useEffect(() => () => controller.current?.abort(), []);
  return (
    <Dialog wide title={t("messages")} onClose={onClose}>
      <div className="actions">
        <Button
          disabled={busy}
          className={mode === "knowledge" ? "active" : ""}
          onClick={() => {
            setMode("knowledge");
            setMessages([]);
          }}
        >
          {t("knowledge")}
        </Button>
        <Button
          disabled={busy}
          className={mode === "conversation" ? "active" : ""}
          onClick={() => {
            setMode("conversation");
            setMessages([]);
          }}
        >
          {t("conversation")}
        </Button>
      </div>
      {mode === "knowledge" && (
        <label>
          {t("allProjects")}
          <select
            disabled={busy}
            value={project}
            onChange={(e) => setProject(e.target.value)}
          >
            <option value="">{t("allProjects")}</option>
            {data?.projects?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.title}
              </option>
            ))}
          </select>
        </label>
      )}
      <p className="muted">{t("chatNotice")}</p>
      <div className="messages" aria-live="polite">
        {messages.map((m, i) => (
          <article key={i} className={"message " + m.role}>
            <small>{m.role === "user" ? "You" : "SelfOS"}</small>
            <p className="prose">{m.content}</p>
            {m.answer?.answer_kind && m.answer.answer_kind !== "grounded" && (
              <p className="muted">
                {m.answer.answer_kind === "insufficient_evidence"
                  ? t("insufficient")
                  : t("inference")}
              </p>
            )}
            {m.answer?.references?.map((r) => (
              <Button
                key={r.id}
                onClick={async () => {
                  try {
                    await request(
                      "/__knowledge_qa_citation__?" +
                        new URLSearchParams({
                          record: r.id,
                          revision: r.revision,
                        }),
                    );
                    setCitation({ id: r.id, revision: r.revision });
                  } catch (e) {
                    setError(e);
                  }
                }}
              >
                {r.title} ·{" "}
                {r.conflict
                  ? t("conflict")
                  : r.historical
                    ? t("historical")
                    : !r.verified
                      ? t("unverified")
                      : t("context")}
              </Button>
            ))}
            {m.answer?.inferences?.map((x, j) => (
              <p className="muted" key={j}>
                {t("inference")}: {x.text}
              </p>
            ))}
          </article>
        ))}
      </div>
      <Alert error={error} locale={locale} />
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy || !question.trim()) return;
          const q = question.trim(),
            previous = messages;
          setQuestion("");
          setMessages([...previous, { role: "user", content: q }]);
          setBusy(true);
          setError(undefined);
          const c = new AbortController();
          controller.current = c;
          try {
            const answer = await request<Answer>(
              mode === "knowledge" ? "/__knowledge_qa__" : "/chat",
              mode === "knowledge"
                ? { question: q, project, locale }
                : {
                    messages: [
                      ...previous.map((m) => ({
                        role: m.role,
                        content: m.content,
                      })),
                      { role: "user", content: q },
                    ],
                  },
              c.signal,
            );
            if (!c.signal.aborted)
              setMessages((x) => [
                ...x,
                { role: "assistant", content: answer.reply, answer },
              ]);
          } catch (e) {
            if (!c.signal.aborted) setError(e);
          } finally {
            if (!c.signal.aborted) setBusy(false);
          }
        }}
      >
        <label>
          {t("question")}
          <textarea
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            maxLength={12000}
            required
          />
        </label>
        <div className="actions">
          <Button type="submit" primary disabled={busy || !question.trim()}>
            {busy ? t("thinking") : t("send")}
          </Button>
          {busy && (
            <Button
              onClick={() => {
                controller.current?.abort();
                setBusy(false);
                setMessages((x) => [
                  ...x,
                  { role: "assistant", content: t("cancelNotice") },
                ]);
              }}
            >
              {t("cancel")}
            </Button>
          )}
        </div>
      </form>
      {citation && (
        <RecordDetail
          {...citation}
          locale={locale}
          onClose={() => setCitation(undefined)}
        />
      )}
    </Dialog>
  );
}
function Import({
  locale,
  onClose,
  onDone,
  onTools,
}: PanelProps & { onDone: () => void; onTools: () => void }) {
  const t = (k: Key) => translate(locale, k);
  const [roots, setRoots] = useState(""),
    [exclusions, setExclusions] = useState(""),
    [preview, setPreview] = useState<Preview>(),
    [kind, setKind] = useState("local"),
    [revision, setRevision] = useState(0),
    [error, setError] = useState<unknown>(),
    [busy, setBusy] = useState(false),
    [logs, setLogs] = useState<string[]>([]),
    [job, setJob] = useState<Job>({ running: false }),
    [selected, setSelected] = useState<string[]>([]),
    [confirm, setConfirm] = useState(false);
  const c = useRef<AbortController | undefined>(undefined);
  const initialized = useRef(false);
  const selection = useRef<Data | undefined>(undefined);
  const center = useLoad<ImportCenter>("/__import_center__", revision);
  useEffect(() => {
    const a = new AbortController();
    request<Onboarding>("/__onboarding__", undefined, a.signal)
      .then((x) => {
        if (!a.signal.aborted && !initialized.current) {
          selection.current = x.sources;
          setRoots(x.sources.roots.join("\n"));
          setExclusions(x.sources.exclusions.join("\n"));
          initialized.current = true;
        }
      })
      .catch((e) => {
        if (!a.signal.aborted) setError(e);
      });
    return () => a.abort();
  }, []);
  useEffect(() => {
    let alive = true;
    const poll = () =>
      request<Job>("/__knowledge_run__")
        .then((x) => {
          if (alive) setJob(x);
        })
        .catch(() => {});
    poll();
    const timer = setInterval(poll, 1500);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);
  useEffect(() => () => c.current?.abort(), []);
  const act = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(undefined);
    try {
      await fn();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const start = () =>
    act(async () => {
      if (!preview) return;
      setConfirm(false);
      setLogs([]);
      setJob({ running: true });
      c.current = new AbortController();
      let path =
        "/__knowledge_stream__?upload_preview=" +
        encodeURIComponent(preview.id);
      if (kind === "local") {
        const x = await request<Onboarding>("/__onboarding__", {
          action: "start",
          preview_id: preview.id,
        });
        if (!x.stream_url) throw Error("missing stream");
        path = x.stream_url;
      }
      if (!path.startsWith("/__knowledge_stream__?"))
        throw Error("invalid stream");
      try {
        await stream(
          path,
          (e) => {
            if (e.line) setLogs((x) => [...x.slice(-99), e.line!]);
            if (e.done) {
              setLogs((x) => [
                ...x,
                t(e.cancelled ? "cancelled" : e.ok ? "completed" : "failed"),
              ]);
              setJob({ running: false });
              setPreview(undefined);
              onDone();
              setRevision((x) => x + 1);
            }
          },
          c.current.signal,
        );
      } finally {
        setJob(await request<Job>("/__knowledge_run__"));
      }
    });
  return (
    <Dialog
      wide
      title={t("import")}
      onClose={() => {
        if (!busy) onClose();
      }}
    >
      {busy && job.running && (
        <p role="status">
          {t("running")} · {t("stop")}
        </p>
      )}
      <p className="muted">{t("previewNotice")}</p>
      <Alert error={error || center.error} locale={locale} />
      <div className="form-grid">
        <label>
          {t("rootFolders")}
          <textarea
            value={roots}
            onChange={(e) => {
              setRoots(e.target.value);
              setPreview(undefined);
            }}
            disabled={busy || job.running || !initialized.current}
          />
        </label>
        <label>
          {t("exclusions")}
          <textarea
            value={exclusions}
            onChange={(e) => {
              setExclusions(e.target.value);
              setPreview(undefined);
            }}
            disabled={busy || job.running || !initialized.current}
          />
        </label>
        <div className="actions">
          <Button
            disabled={busy || job.running || !initialized.current}
            onClick={() =>
              act(async () => {
                await request("/__onboarding__", {
                  action: "save_sources",
                  sources: updateRoots(selection.current, roots, exclusions),
                });
                setPreview(undefined);
                setRevision((x) => x + 1);
              })
            }
          >
            {t("saveSources")}
          </Button>
          <Button
            disabled={busy || job.running || !initialized.current}
            onClick={() =>
              act(async () => {
                await request("/__onboarding__", {
                  action: "save_sources",
                  sources: updateRoots(selection.current, roots, exclusions),
                });
                const x = await request<Onboarding>("/__onboarding__", {
                  action: "preview",
                });
                setPreview(x.preview || undefined);
                selection.current = x.sources;
                setKind("local");
              })
            }
          >
            {t("preview")}
          </Button>
        </div>
        <h3>{t("documents")}</h3>
        <p className="muted">{t("uploadNotice")}</p>
        <label>
          {t("upload")}
          <input
            type="file"
            multiple
            disabled={busy || job.running}
            onChange={(e) => {
              const files = Array.from(e.target.files || []);
              e.target.value = "";
              act(async () => {
                for (const file of files) await upload(file);
                setRevision((x) => x + 1);
              });
            }}
          />
        </label>
        {center.data?.uploads?.items.map((x) => (
          <label key={x.id} className="check">
            <input
              type="checkbox"
              checked={selected.includes(x.id)}
              disabled={busy || job.running}
              onChange={(e) =>
                setSelected(
                  e.target.checked
                    ? [...selected, x.id]
                    : selected.filter((id) => id !== x.id),
                )
              }
            />
            {x.original_filename} · {x.status}
          </label>
        ))}
        {center.data?.uploads?.has_more && (
          <Button disabled={busy} onClick={onTools}>
            {locale === "en" ? "Tools" : "工具"} ↗
          </Button>
        )}
        <Button
          disabled={!selected.length || busy || job.running}
          onClick={() =>
            act(async () => {
              setPreview(
                await request<Preview>("/__knowledge_upload_preview__", {
                  ids: selected,
                }),
              );
              setKind("upload");
            })
          }
        >
          {t("previewDocuments")}
        </Button>
        {preview && (
          <section className="preview">
            <h3>{t("sampleReady")}</h3>
            <Estimate
              locale={locale}
              value={preview.workload as Data | undefined}
            />
            <div className="actions">
              <Button
                disabled={busy || job.running}
                onClick={() =>
                  act(async () => {
                    setPreview({
                      ...preview,
                      workload: await request(
                        "/__knowledge_preview_estimate__?" +
                          new URLSearchParams({
                            kind: kind === "local" ? "local" : "upload",
                            id: preview.id,
                          }),
                      ),
                    });
                  })
                }
              >
                {locale === "en" ? "Refresh estimate" : "刷新估算"}
              </Button>
              {kind === "local" && (
                <Button
                  disabled={busy || job.running}
                  onClick={() =>
                    act(async () => {
                      const result = await request<Onboarding>(
                        "/__onboarding__",
                        { action: "new_allowance", preview_id: preview.id },
                      );
                      setPreview(result.preview || undefined);
                    })
                  }
                >
                  {locale === "en"
                    ? "Prepare a new sample allowance"
                    : "准备新的样本额度"}
                </Button>
              )}
            </div>
            <p>
              {preview.sessions?.length ?? "—"}{" "}
              {locale === "en" ? "selected sessions" : "个已选会话"}
            </p>
            <Button
              primary
              disabled={
                busy ||
                job.running ||
                !preview.sessions?.length ||
                blocked(preview.workload as Data | undefined)
              }
              onClick={() => setConfirm(true)}
            >
              {t("start")}
            </Button>
          </section>
        )}
        {job.running && (
          <div role="status">
            <p>
              {t("running")} {job.completed ?? 0} / {job.total ?? "—"}
            </p>
            <Button
              onClick={async () => {
                try {
                  await request("/__knowledge_stop__", { job_id: job.job_id });
                  setLogs((x) => [...x, t("stopping")]);
                } catch (e) {
                  setError(e);
                }
              }}
            >
              {t("stop")}
            </Button>
          </div>
        )}
        <pre className="logs" aria-live="polite" role="log">
          {logs.join("\n")}
        </pre>
        <p className="muted">
          <Button disabled={busy} onClick={onTools}>
            {locale === "en" ? "Tools" : "工具"} ↗
          </Button>
        </p>
      </div>
      {confirm && (
        <Dialog title={t("start")} onClose={() => setConfirm(false)}>
          <p>{t("confirmStart")}</p>
          <Button primary onClick={start}>
            {t("start")}
          </Button>
        </Dialog>
      )}
    </Dialog>
  );
}
