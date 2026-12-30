import { useEffect, useState, useRef, type ReactNode } from "react";
import { request, stream, ApiError } from "./api";
import { Button, Dialog, Alert } from "./components";
import type { Locale, Job } from "./types";
import changesEn from "../../src/selfos/resources/locales/en/changes.json";
import changesZh from "../../src/selfos/resources/locales/zh-CN/changes.json";
import qualityEn from "../../src/selfos/resources/locales/en/quality.json";
import qualityZh from "../../src/selfos/resources/locales/zh-CN/quality.json";
import timelineEn from "../../src/selfos/resources/locales/en/timeline.json";
import timelineZh from "../../src/selfos/resources/locales/zh-CN/timeline.json";
import relationsEn from "../../src/selfos/resources/locales/en/relationships.json";
import relationsZh from "../../src/selfos/resources/locales/zh-CN/relationships.json";
import scheduleEn from "../../src/selfos/resources/locales/en/schedule.json";
import scheduleZh from "../../src/selfos/resources/locales/zh-CN/schedule.json";
import privacyEn from "../../src/selfos/resources/locales/en/privacy.json";
import privacyZh from "../../src/selfos/resources/locales/zh-CN/privacy.json";
import nativeEn from "../../src/selfos/resources/locales/en/native.json";
import nativeZh from "../../src/selfos/resources/locales/zh-CN/native.json";
import searchEn from "../../src/selfos/resources/locales/en/search.json";
import searchZh from "../../src/selfos/resources/locales/zh-CN/search.json";
export type Data = Record<string, any>;
const catalogs: Record<string, Record<string, string>[]> = {
  changes: [changesEn, changesZh],
  quality: [qualityEn, qualityZh],
  timeline: [timelineEn, timelineZh],
  relationships: [relationsEn, relationsZh],
  schedule: [scheduleEn, scheduleZh],
  privacy: [privacyEn, privacyZh],
  native: [nativeEn, nativeZh],
  search: [searchEn, searchZh],
};
export const say = (locale: Locale, en: string, zh: string) =>
  locale === "en" ? en : zh;
export function tr(
  locale: Locale,
  namespace: string,
  key: string,
  values: Data = {},
) {
  const value =
    catalogs[namespace]?.[locale === "en" ? 0 : 1]?.[key] ||
    key.replaceAll("_", " ");
  return value.replace(/\{([^}]+)\}/g, (_, k) => String(values[k] ?? "—"));
}
export async function relationshipRequest<T>(
  path: string,
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  for (let attempt = 0; attempt < 6; attempt++) {
    try {
      return await request<T>(path, body, signal);
    } catch (e) {
      if (
        signal?.aborted ||
        !(e instanceof ApiError) ||
        e.code !== "relationships_busy" ||
        attempt === 5
      )
        throw e;
      await new Promise((resolve) =>
        setTimeout(resolve, Math.min(50 * 2 ** attempt, 400)),
      );
    }
  }
  throw Error("relationships_unavailable");
}
export function useResource<T = Data>(path: string | null, revision = 0) {
  const [data, setData] = useState<T>(),
    [error, setError] = useState<unknown>();
  useEffect(() => {
    const c = new AbortController();
    setError(undefined);
    setData(undefined);
    if (!path) return () => c.abort();
    const read = async () => {
      if (path.startsWith("/__knowledge_relationships__"))
        return relationshipRequest<T>(path, undefined, c.signal);
      for (let attempt = 0; attempt < 6; attempt++) {
        try {
          return await request<T>(path, undefined, c.signal);
        } catch (e) {
          if (
            c.signal.aborted ||
            !(e instanceof ApiError) ||
            e.status !== 503 ||
            attempt === 5
          )
            throw e;
          await new Promise((resolve) =>
            setTimeout(resolve, Math.min(50 * 2 ** attempt, 400)),
          );
        }
      }
      throw Error("unavailable");
    };
    read()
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
export function useAction() {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState<unknown>(),
    [notice, setNotice] = useState("");
  const act = async (fn: () => Promise<void>) => {
    if (busy) return;
    setBusy(true);
    setError(undefined);
    setNotice("");
    try {
      await fn();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, setError, notice, setNotice, act };
}
export type Props = {
  locale: Locale;
  onClose: () => void;
  onDone?: () => void;
};
export function State({
  locale,
  data,
  error,
}: {
  locale: Locale;
  data: unknown;
  error: unknown;
}) {
  return (
    <>
      <Alert locale={locale} error={error} />
      {!data && !error && (
        <p role="status">{say(locale, "Loading…", "加载中…")}</p>
      )}
    </>
  );
}
export function Confirm({
  locale,
  title,
  children,
  onClose,
  onConfirm,
}: {
  locale: Locale;
  title: string;
  children: ReactNode;
  onClose: () => void;
  onConfirm: () => void;
}) {
  return (
    <Dialog title={title} onClose={onClose}>
      <p className="prose">{children}</p>
      <div className="actions">
        <Button primary onClick={onConfirm}>
          {say(locale, "Confirm", "确认")}
        </Button>
        <Button onClick={onClose}>{say(locale, "Cancel", "取消")}</Button>
      </div>
    </Dialog>
  );
}
export function Snapshot({
  value,
  locale,
}: {
  value: unknown;
  locale: Locale;
}) {
  if (value === null || value === undefined) return <span>—</span>;
  if (Array.isArray(value))
    return (
      <ul>
        {value.map((x, i) => (
          <li key={i}>
            <Snapshot value={x} locale={locale} />
          </li>
        ))}
      </ul>
    );
  if (typeof value === "object")
    return (
      <dl className="facts">
        {Object.entries(value as Data)
          .filter(
            ([k]) =>
              !["source_ids", "id", "project_id", "record_id"].includes(k),
          )
          .map(([k, v]) => (
            <div key={k}>
              <dt>
                {say(
                  locale,
                  k.replaceAll("_", " "),
                  (
                    {
                      title: "标题",
                      text: "内容",
                      intent: "目标",
                      value: "值",
                      status: "状态",
                      decisions: "决策",
                      blockers: "阻碍",
                      next_steps: "下一步",
                      observed_at: "观察时间",
                      scope: "范围",
                      valid_from: "生效时间",
                      valid_until: "失效时间",
                      verified: "已验证",
                    } as Data
                  )[k] || k.replaceAll("_", " "),
                )}
              </dt>
              <dd>
                <Snapshot value={v} locale={locale} />
              </dd>
            </div>
          ))}
      </dl>
    );
  return (
    <span className="prose">
      {typeof value === "boolean"
        ? say(locale, value ? "Yes" : "No", value ? "是" : "否")
        : String(value)}
    </span>
  );
}
export function Original({
  locale,
  id,
  path,
  onClose,
}: Props & { id?: string; path?: string }) {
  const [offset, setOffset] = useState(0);
  const route = path
    ? path + "&offset=" + offset
    : "/__knowledge_source__?" +
      new URLSearchParams({
        id: id || "",
        offset: String(offset),
        limit: "24000",
      });
  const { data, error } = useResource(route);
  return (
    <Dialog
      wide
      title={say(locale, "Original source", "原文")}
      onClose={onClose}
    >
      <State locale={locale} data={data} error={error} />
      {data && (
        <>
          <p>{data.file || data.source}</p>
          {data.status && data.status !== "verified" ? (
            <p role="status">{tr(locale, "changes", data.status)}</p>
          ) : (
            <pre className="source-text">{data.text}</pre>
          )}
          <div className="actions">
            <Button
              disabled={!offset}
              onClick={() => setOffset(Math.max(0, offset - 24000))}
            >
              {say(locale, "Back", "上一页")}
            </Button>
            <Button
              disabled={
                data.next_offset === null || data.next_offset === undefined
              }
              onClick={() => setOffset(data.next_offset)}
            >
              {say(locale, "Read more", "继续阅读")}
            </Button>
          </div>
        </>
      )}
    </Dialog>
  );
}
export function Run({
  locale,
  path,
  onClose,
  onDone,
}: Props & { path: string }) {
  const controller = useRef<AbortController | undefined>(undefined);
  useEffect(() => () => controller.current?.abort(), []);
  const [running, setRunning] = useState(false),
    [confirm, setConfirm] = useState(false),
    [logs, setLogs] = useState<string[]>([]),
    [job, setJob] = useState<Job>(),
    [error, setError] = useState<unknown>();
  useEffect(() => {
    let alive = true;
    const read = () =>
      request<Job>("/__knowledge_run__")
        .then((x) => {
          if (alive) setJob(x);
        })
        .catch(() => {});
    read();
    const timer = setInterval(read, 1500);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);
  const start = async () => {
    setConfirm(false);
    if (running || job?.running) return;
    setRunning(true);
    setError(undefined);
    const c = new AbortController();
    controller.current = c;
    try {
      if (!/^\/__(knowledge|harvest)_stream__(\?|$)/.test(path))
        throw Error("invalid_run");
      await stream(
        path,
        (e) => {
          if (e.line) setLogs((x) => [...x.slice(-99), e.line!]);
          if (e.done) {
            setLogs((x) => [
              ...x,
              say(
                locale,
                e.cancelled ? "Stopped" : e.ok ? "Completed" : "Failed",
                e.cancelled ? "已停止" : e.ok ? "完成" : "失败",
              ),
            ]);
            onDone?.();
          }
        },
        c.signal,
      );
    } catch (e) {
      setError(e);
    } finally {
      setRunning(false);
      setJob(
        await request<Job>("/__knowledge_run__").catch(() => ({
          running: false,
        })),
      );
    }
  };
  return (
    <Dialog
      wide
      title={say(locale, "Processing and progress", "整理与进度")}
      onClose={() => {
        if (!running) onClose();
      }}
    >
      <Alert locale={locale} error={error} />
      <p className="muted">
        {say(
          locale,
          "Selected content will be sent to your configured model. Completed results are saved locally.",
          "选定内容将发送到已配置的模型，完成的结果保存在本地。",
        )}
      </p>
      <p role="status">
        {running || job?.running
          ? say(locale, "Processing…", "正在整理…")
          : say(locale, "Ready", "就绪")}{" "}
        {job?.completed ?? ""} {job?.total ? " / " + job.total : ""}
      </p>
      <div className="actions">
        <Button
          primary
          disabled={running || job?.running}
          onClick={() => setConfirm(true)}
        >
          {say(locale, "Start processing", "开始整理")}
        </Button>
        <Button
          disabled={!job?.running}
          onClick={async () => {
            try {
              await request("/__knowledge_stop__", { job_id: job?.job_id });
              setLogs((x) => [
                ...x,
                say(
                  locale,
                  "Stopping after the current request…",
                  "将在当前请求结束后停止…",
                ),
              ]);
            } catch (e) {
              setError(e);
            }
          }}
        >
          {say(locale, "Stop", "停止")}
        </Button>
      </div>
      <pre className="logs" role="log">
        {logs.join("\n")}
      </pre>
      {confirm && (
        <Confirm
          locale={locale}
          title={say(locale, "Start processing", "开始整理")}
          onClose={() => setConfirm(false)}
          onConfirm={start}
        >
          {say(
            locale,
            "Send the selected context to the configured provider and start this operation?",
            "是否将选定内容发送给已配置的供应商，并启动本次操作？",
          )}
        </Confirm>
      )}
    </Dialog>
  );
}
export const lines = (value: string) =>
  value
    .split("\n")
    .map((x) => x.trim())
    .filter(Boolean);
export function updateRoots(
  selection: Data | undefined,
  roots: string,
  exclusions: string,
) {
  const paths = lines(roots),
    excluded = lines(exclusions);
  if (selection?.version === 2) {
    const entries = [
      ...paths.map((path) => ({ kind: "directory", path })),
      ...(selection.entries || []).filter((x: Data) => x.kind !== "directory"),
    ];
    return { ...selection, roots: paths, entries, exclusions: excluded };
  }
  return { ...selection, version: 1, roots: paths, exclusions: excluded };
}
export const uuid = () => crypto.randomUUID().replaceAll("-", "");
export const blocked = (value: Data | undefined) =>
  !value ||
  value.status !== "ready" ||
  !value.remaining_requests ||
  value.diagnostics?.includes("request_allowance_unknown");
export function Estimate({ locale, value }: { locale: Locale; value?: Data }) {
  return (
    <div className="muted">
      {value?.status === "ready" ? (
        <>
          <p>
            {say(locale, "Selected parts", "已选片段")}: {value.selected_parts}{" "}
            · {say(locale, "New parts", "新增片段")}:{" "}
            {value.new_extraction_parts}
          </p>
          <p>
            {say(locale, "Remaining request allowance", "剩余请求额度")}:{" "}
            {value.remaining_requests ?? "—"}
          </p>
        </>
      ) : (
        <p>
          {say(
            locale,
            "Estimate unavailable; refresh before starting.",
            "估算不可用，请刷新后再开始。",
          )}
        </p>
      )}
    </div>
  );
}
