import { useEffect, useRef, useState } from "react";
import { request } from "./api";
import { Button, Dialog, Alert } from "./components";
import {
  say,
  tr,
  useResource,
  useAction,
  State,
  Confirm,
  Snapshot,
  Original,
  uuid,
  relationshipRequest,
  type Props,
  type Data,
} from "./advanced-common";

export function Timeline({ id, locale, onClose }: Props & { id: string }) {
  const [category, setCategory] = useState("all"),
    [offset, setOffset] = useState(0),
    [seal, setSeal] = useState(""),
    [source, setSource] = useState("");
  const { data, error } = useResource(
    "/__knowledge_timeline__?" +
      new URLSearchParams({
        id,
        category,
        offset: String(offset),
        limit: "20",
        revision: seal,
      }),
  );
  useEffect(() => {
    if (data?.reset_required) {
      setOffset(0);
      setSeal(data.revision || "");
    }
  }, [data]);
  return (
    <Dialog wide title={tr(locale, "timeline", "title")} onClose={onClose}>
      <State locale={locale} data={data} error={error} />
      <label>
        {say(locale, "Category", "类别")}
        <select
          aria-label={say(locale, "Timeline category", "时间线类别")}
          value={category}
          onChange={(e) => {
            setCategory(e.target.value);
            setOffset(0);
            setSeal("");
          }}
        >
          {["all", "goals", "decisions", "progress", "blockers"].map((k) => (
            <option key={k} value={k}>
              {tr(locale, "timeline", k)}
            </option>
          ))}
        </select>
      </label>
      {data && (
        <>
          <section className="tool-card">
            <h3>{say(locale, "Current state", "当前状态")}</h3>
            <Snapshot locale={locale} value={data.current} />
          </section>
          <div className="timeline-list">
            {data.items.map((item: Data) => (
              <article className="tool-card" key={item.id}>
                <p className="eyebrow">
                  {tr(locale, "timeline", item.type)} ·{" "}
                  {item.observed_at ||
                    item.event_time ||
                    say(locale, "Undated context", "未注明日期的上下文")}
                </p>
                <p className="prose">{item.text}</p>
                <p className="muted">
                  {tr(
                    locale,
                    "timeline",
                    item.source_scope || "session_context",
                  )}
                </p>
                {item.sources?.map((s: Data) => (
                  <Button key={s.id} onClick={() => setSource(s.id)}>
                    {s.file || s.source} ↗
                  </Button>
                ))}
                {item.unavailable_source_count > 0 && (
                  <p>{tr(locale, "timeline", "source_error")}</p>
                )}
              </article>
            ))}
          </div>
          {!data.items.length && <p>{tr(locale, "timeline", "empty")}</p>}
          <div className="actions">
            <Button
              disabled={!offset}
              onClick={() => {
                setSeal(data.revision);
                setOffset(Math.max(0, offset - 20));
              }}
            >
              {say(locale, "Back", "上一页")}
            </Button>
            <Button
              disabled={offset + data.items.length >= data.total}
              onClick={() => {
                setSeal(data.revision);
                setOffset(offset + 20);
              }}
            >
              {say(locale, "Read more", "加载更多")}
            </Button>
          </div>
        </>
      )}
      {source && (
        <Original id={source} locale={locale} onClose={() => setSource("")} />
      )}
    </Dialog>
  );
}

export function Corrections({
  id,
  locale,
  onClose,
  onDone,
}: Props & { id?: string }) {
  const [revision, setRevision] = useState(0),
    [text, setText] = useState(""),
    [value, setValue] = useState(""),
    [merge, setMerge] = useState<string[]>([]),
    [operation, setOperation] = useState(""),
    [source, setSource] = useState("");
  const detail = useResource(
    id
      ? "/__knowledge_item__?id=" + encodeURIComponent(id)
      : "/__knowledge_corrections__",
    revision,
  );
  const history = useResource("/__knowledge_corrections__", revision);
  const action = useAction();
  const receipts = useRef(new Map<string, string>());
  useEffect(() => {
    if (detail.data?.corrections) {
      setText(detail.data.corrections.text || "");
      setValue(detail.data.corrections.value || "");
    }
  }, [detail.data]);
  const mutate = (body: Data) =>
    action.act(async () => {
      const fingerprint = JSON.stringify(body);
      if (!receipts.current.has(fingerprint))
        receipts.current.set(fingerprint, crypto.randomUUID());
      await request("/__knowledge_correct__", {
        ...body,
        request_id: receipts.current.get(fingerprint),
      });
      setOperation("");
      setMerge([]);
      setRevision((x) => x + 1);
      onDone?.();
      action.setNotice(say(locale, "Saved", "已保存"));
    });
  const opts = detail.data?.corrections;
  return (
    <Dialog
      wide
      title={say(locale, "Knowledge corrections", "知识更正")}
      onClose={onClose}
    >
      <State
        locale={locale}
        data={detail.data}
        error={detail.error || history.error}
      />
      <Alert error={action.error} locale={locale} />
      <p className="muted">
        {say(
          locale,
          "Your corrections override retained summaries. Original source files are preserved.",
          "你的更正会覆盖整理后的摘要，原始来源文件会保留。",
        )}
      </p>
      {id && opts?.editable && (
        <fieldset disabled={action.busy} className="form-grid">
          <h3>{detail.data?.item.title}</h3>
          <label>
            {say(locale, "Corrected text", "更正内容")}
            <textarea
              value={text}
              maxLength={2000}
              required
              onChange={(e) => setText(e.target.value)}
            />
          </label>
          {["personal_facts", "preferences"].includes(
            detail.data?.item.category,
          ) && (
            <label>
              {say(locale, "Value", "值")}
              <input
                value={value}
                maxLength={2000}
                onChange={(e) => setValue(e.target.value)}
              />
            </label>
          )}
          {opts.compatible?.length > 0 && (
            <label>
              {say(locale, "Merge compatible records", "合并兼容记录")}
              <select
                multiple
                value={merge}
                onChange={(e) =>
                  setMerge(Array.from(e.target.selectedOptions, (x) => x.value))
                }
              >
                {opts.compatible.map((x: Data) => (
                  <option key={x.id} value={x.id}>
                    {x.title}
                  </option>
                ))}
              </select>
            </label>
          )}
          <div className="actions">
            <Button
              primary
              disabled={!text.trim()}
              onClick={() => setOperation("edit")}
            >
              {say(locale, "Save correction", "保存更正")}
            </Button>
            <Button
              disabled={!merge.length || !text.trim()}
              onClick={() => setOperation("merge")}
            >
              {say(locale, "Merge", "合并")}
            </Button>
            <Button onClick={() => setOperation("delete")}>
              {say(locale, "Delete record", "删除记录")}
            </Button>
          </div>
        </fieldset>
      )}
      {id && opts && !opts.editable && (
        <p>
          {say(
            locale,
            "This record cannot be edited. Inspect its original or correct an eligible record.",
            "此记录无法编辑，可查看原文或更正支持编辑的记录。",
          )}
        </p>
      )}
      <p role="status">{action.notice}</p>
      <h3>{say(locale, "Correction history", "更正历史")}</h3>
      {history.data?.actions?.map((item: Data) => (
        <article className="tool-card" key={item.id}>
          <p>
            {item.action} · {item.at || item.created_at || item.recorded_at}
          </p>
          {item.originals?.map((original: Data, i: number) => (
            <details key={i}>
              <summary>{say(locale, "Original record", "原始记录")}</summary>
              <p className="prose">{original.text || original.value}</p>
              {original.evidence && (
                <blockquote>{original.evidence}</blockquote>
              )}
              {original.source_ids?.map((sid: string) => (
                <Button key={sid} onClick={() => setSource(sid)}>
                  {say(locale, "Read original", "查看原文")} ↗
                </Button>
              ))}
            </details>
          ))}
          {item.can_undo && (
            <Button
              disabled={action.busy}
              onClick={() => setOperation("undo:" + item.id)}
            >
              {say(locale, "Undo correction", "撤销更正")}
            </Button>
          )}
        </article>
      ))}
      {history.data && !history.data.actions?.length && (
        <p>{say(locale, "No corrections yet.", "暂无更正。")}</p>
      )}
      {operation && (
        <Confirm
          locale={locale}
          title={say(locale, "Confirm correction", "确认更正")}
          onClose={() => setOperation("")}
          onConfirm={() => {
            if (operation.startsWith("undo:"))
              mutate({ action: "undo", action_id: operation.slice(5) });
            else
              mutate({
                action: operation,
                ids: operation === "merge" ? [id, ...merge] : [id],
                ...(operation === "delete"
                  ? {}
                  : {
                      patch: {
                        text,
                        ...(["personal_facts", "preferences"].includes(
                          detail.data?.item.category,
                        )
                          ? { value }
                          : {}),
                      },
                    }),
              });
          }}
        >
          {say(
            locale,
            operation === "delete"
              ? "Remove this retained record? Its original remains unchanged."
              : "Apply this correction to your retained knowledge?",
            operation === "delete"
              ? "删除这条整理后的记录？原始来源会保留。"
              : "将这次更正应用到知识库？",
          )}
        </Confirm>
      )}
      {source && (
        <Original id={source} locale={locale} onClose={() => setSource("")} />
      )}
    </Dialog>
  );
}

export function Relations({
  id,
  locale,
  onClose,
  onRecord,
  onDone,
}: Props & { id: string; onRecord: (id: string) => void }) {
  const [revision, setRevision] = useState(0),
    [offset, setOffset] = useState(0),
    [query, setQuery] = useState(""),
    [pick, setPick] = useState(false),
    [candidateOffset, setCandidateOffset] = useState(0),
    [chosen, setChosen] = useState(""),
    [type, setType] = useState("related_to"),
    [note, setNote] = useState(""),
    [pending, setPending] = useState<Data>();
  const view = useResource(
    "/__knowledge_relationships__?" +
      new URLSearchParams({ record: id, offset: String(offset) }),
    revision,
  );
  const candidates = useResource(
    pick
      ? "/__knowledge_relationships__?" +
          new URLSearchParams({
            record: id,
            mode: "candidates",
            query,
            offset: String(candidateOffset),
          })
      : null,
    revision,
  );
  const action = useAction();
  const mutate = () =>
    action.act(async () => {
      if (!pending) return;
      await relationshipRequest("/__knowledge_relationships__", pending);
      setPending(undefined);
      setPick(false);
      setRevision((x) => x + 1);
      action.setNotice(
        say(locale, "Connection change saved", "关联变更已保存"),
      );
      onDone?.();
    });
  const prepare = (operation: string, extra: Data = {}) => {
    if (!view.data) return;
    setPending({
      operation,
      revision:
        operation === "add" ? candidates.data?.revision : view.data.revision,
      request_id: uuid(),
      ...extra,
    });
  };
  return (
    <Dialog wide title={tr(locale, "relationships", "title")} onClose={onClose}>
      <p className="muted">{tr(locale, "relationships", "intro")}</p>
      <State
        locale={locale}
        data={view.data}
        error={view.error || candidates.error}
      />
      <Alert locale={locale} error={action.error} />
      <p role="status">{action.notice}</p>
      {view.data && (
        <>
          <div className="tool-list">
            {view.data.items.map((item: Data) => (
              <article className="tool-card" key={item.id}>
                <p className="eyebrow">
                  {tr(locale, "relationships", item.origin)} ·{" "}
                  {tr(locale, "relationships", item.status)}
                </p>
                {item.availability === "current" ? (
                  <Button onClick={() => onRecord(item.target.id)}>
                    {item.target.title}
                  </Button>
                ) : (
                  <p>{tr(locale, "relationships", item.availability)}</p>
                )}
                <p>{tr(locale, "relationships", item.type)}</p>
                {item.note && <p>{item.note}</p>}
                <div className="actions">
                  {item.status === "proposed" && (
                    <>
                      <Button
                        disabled={action.busy}
                        onClick={() => prepare("accept", { target: item.id })}
                      >
                        {tr(locale, "relationships", "accept")}
                      </Button>
                      <Button
                        disabled={action.busy}
                        onClick={() => prepare("reject", { target: item.id })}
                      >
                        {tr(locale, "relationships", "reject")}
                      </Button>
                    </>
                  )}
                  {item.origin === "structural" && item.status === "active" && (
                    <Button
                      disabled={action.busy}
                      onClick={() => prepare("reject", { edge: item.edge })}
                    >
                      {tr(locale, "relationships", "reject")}
                    </Button>
                  )}
                  {item.origin !== "structural" &&
                    !["removed", "rejected"].includes(item.status) && (
                      <Button
                        disabled={action.busy}
                        onClick={() => prepare("remove", { target: item.id })}
                      >
                        {tr(locale, "relationships", "remove")}
                      </Button>
                    )}
                  {item.action_id && (
                    <Button
                      disabled={action.busy}
                      onClick={() =>
                        prepare("undo", { target: item.action_id })
                      }
                    >
                      {tr(locale, "relationships", "undo")}
                    </Button>
                  )}
                </div>
              </article>
            ))}
          </div>
          {!view.data.items.length && (
            <p>{tr(locale, "relationships", "empty")}</p>
          )}
          <div className="actions">
            <Button
              disabled={!offset}
              onClick={() => setOffset(Math.max(0, offset - 20))}
            >
              {say(locale, "Back", "上一页")}
            </Button>
            <Button
              disabled={!view.data.has_more}
              onClick={() => setOffset(offset + 20)}
            >
              {say(locale, "Read more", "加载更多")}
            </Button>
            <Button onClick={() => setPick(!pick)}>
              {tr(locale, "relationships", "pick")}
            </Button>
            <Button
              disabled={action.busy}
              onClick={() => prepare("suggest", { record: id })}
            >
              {tr(locale, "relationships", "suggest")}
            </Button>
          </div>
        </>
      )}
      {pick && (
        <fieldset className="form-grid" disabled={action.busy}>
          <label>
            {tr(locale, "relationships", "search")}
            <input
              type="search"
              maxLength={160}
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setCandidateOffset(0);
                setChosen("");
              }}
            />
          </label>
          <label>
            {tr(locale, "relationships", "target")}
            <select value={chosen} onChange={(e) => setChosen(e.target.value)}>
              <option value="">
                {say(locale, "Choose a record", "选择记录")}
              </option>
              {candidates.data?.items.map((item: Data) => (
                <option key={item.id} value={item.id}>
                  {item.title}
                </option>
              ))}
            </select>
          </label>
          <div className="actions">
            <Button
              disabled={!candidateOffset}
              onClick={() => {
                setCandidateOffset(Math.max(0, candidateOffset - 20));
                setChosen("");
              }}
            >
              {say(locale, "Back", "上一页")}
            </Button>
            <Button
              disabled={!candidates.data?.has_more}
              onClick={() => {
                setCandidateOffset(candidateOffset + 20);
                setChosen("");
              }}
            >
              {say(locale, "Read more", "加载更多")}
            </Button>
          </div>
          <label>
            {tr(locale, "relationships", "type")}
            <select value={type} onChange={(e) => setType(e.target.value)}>
              {["related_to", "derived_from", "applies_to"].map((k) => (
                <option key={k} value={k}>
                  {tr(locale, "relationships", k)}
                </option>
              ))}
            </select>
          </label>
          <label>
            {tr(locale, "relationships", "note")}
            <textarea
              value={note}
              maxLength={400}
              onChange={(e) => setNote(e.target.value)}
            />
          </label>
          <Button
            disabled={!chosen || !candidates.data}
            onClick={() =>
              prepare("add", { from_id: id, to_id: chosen, type, note })
            }
          >
            {tr(locale, "relationships", "add")}
          </Button>
        </fieldset>
      )}
      {pending && (
        <Confirm
          locale={locale}
          title={tr(locale, "relationships", pending.operation)}
          onClose={() => setPending(undefined)}
          onConfirm={mutate}
        >
          {pending.operation === "suggest"
            ? say(
                locale,
                "Selected knowledge context will be sent to the configured model to propose relationships. Start?",
                "选定的知识上下文将发送给已配置模型以生成关联建议，是否开始？",
              )
            : say(
                locale,
                "Apply this relationship change?",
                "应用此次知识关联变更？",
              )}
        </Confirm>
      )}
    </Dialog>
  );
}

export function Changes({
  locale,
  onClose,
  record,
}: Props & { record?: string }) {
  const [category, setCategory] = useState("all"),
    [action, setAction] = useState("all"),
    [conflict, setConflict] = useState(false),
    [cursors, setCursors] = useState<string[]>([""]),
    [event, setEvent] = useState(""),
    [proof, setProof] = useState(""),
    [revision, setRevision] = useState(0);
  const list = useResource(
    "/__knowledge_changes__?" +
      new URLSearchParams({
        category,
        action,
        conflict: String(conflict),
        cursor: cursors.at(-1) || "",
      }),
    revision,
  );
  const current = useResource(
    record
      ? "/__knowledge_record_changes__?" +
          new URLSearchParams({ record, cursor: proof })
      : null,
  );
  const reset = () => {
    setCursors([""]);
    setEvent("");
    setRevision((x) => x + 1);
  };
  return (
    <Dialog wide title={tr(locale, "changes", "title")} onClose={onClose}>
      <p className="muted">{tr(locale, "changes", "historical")}</p>
      {record && (
        <section className="tool-card">
          <State locale={locale} data={current.data} error={current.error} />
          {current.data && (
            <>
              <p>{tr(locale, "changes", current.data.status)}</p>
              {current.data.id && (
                <Button
                  onClick={() => {
                    setEvent(current.data!.id);
                    setProof(current.data!.cursor);
                  }}
                >
                  {say(
                    locale,
                    "View the operation behind this record",
                    "查看此记录对应的操作",
                  )}
                </Button>
              )}
              {current.data.has_more && (
                <Button onClick={() => setProof(current.data!.cursor)}>
                  {say(locale, "Continue verification", "继续验证")}
                </Button>
              )}
            </>
          )}
        </section>
      )}
      <div className="filters">
        <label>
          {tr(locale, "changes", "category")}
          <select
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              reset();
            }}
          >
            {[
              "all",
              "projects",
              "lessons",
              "personal_facts",
              "preferences",
              "history",
            ].map((k) => (
              <option key={k} value={k}>
                {tr(locale, "search", k)}
              </option>
            ))}
          </select>
        </label>
        <label>
          {tr(locale, "changes", "action")}
          <select
            value={action}
            onChange={(e) => {
              setAction(e.target.value);
              reset();
            }}
          >
            {[
              "all",
              "added",
              "updated",
              "removed",
              "invalidated",
              "superseded",
              "merged",
              "restored",
            ].map((k) => (
              <option key={k} value={k}>
                {tr(locale, "changes", k)}
              </option>
            ))}
          </select>
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={conflict}
            onChange={(e) => {
              setConflict(e.target.checked);
              reset();
            }}
          />
          {tr(locale, "changes", "conflicts")}
        </label>
        <Button onClick={reset}>{say(locale, "Refresh", "刷新")}</Button>
      </div>
      <State locale={locale} data={list.data} error={list.error} />
      {list.data && (
        <>
          <p role="status">{tr(locale, "changes", list.data.status)}</p>
          {list.data.items?.map((item: Data) => (
            <button
              className="record"
              key={item.id}
              onClick={() => {
                setEvent(item.id);
                setProof(list.data!.cursor);
              }}
            >
              <p>
                {tr(locale, "changes", item.kind)} ·{" "}
                {tr(locale, "changes", item.state)} · {item.recorded_at}
              </p>
              <p>
                {Object.entries(item.counts || {})
                  .map(([k, v]) => tr(locale, "changes", k) + ": " + v)
                  .join(" · ")}
              </p>
              {item.conflict_count > 0 && (
                <p>
                  {tr(locale, "changes", "conflict")}: {item.conflict_count}
                </p>
              )}
            </button>
          ))}
          {!list.data.items?.length && <p>{tr(locale, "changes", "empty")}</p>}
          <div className="actions">
            <Button
              disabled={cursors.length <= 1}
              onClick={() => setCursors(cursors.slice(0, -1))}
            >
              {say(locale, "Back", "上一页")}
            </Button>
            <Button
              disabled={!list.data.has_more}
              onClick={() => setCursors([...cursors, list.data!.cursor])}
            >
              {say(locale, "Read more", "加载更多")}
            </Button>
          </div>
        </>
      )}
      {event && (
        <ChangeDetail
          id={event}
          proof={proof}
          locale={locale}
          onClose={() => setEvent("")}
        />
      )}
    </Dialog>
  );
}
function ChangeDetail({
  id,
  proof,
  locale,
  onClose,
}: Props & { id: string; proof: string }) {
  const [cursor, setCursor] = useState(proof),
    [source, setSource] = useState("");
  const { data, error } = useResource(
    "/__knowledge_change__?" + new URLSearchParams({ id, cursor }),
  );
  return (
    <Dialog
      wide
      title={say(locale, "Operation details", "操作详情")}
      onClose={onClose}
    >
      <State locale={locale} data={data} error={error} />
      {data && (
        <>
          <p>
            {tr(locale, "changes", data.status)} · {data.recorded_at}
          </p>
          {data.items?.map((change: Data, i: number) => (
            <section className="tool-card" key={i}>
              <h3>
                {tr(locale, "search", change.category)} ·{" "}
                {tr(locale, "changes", change.action)}
              </h3>
              <p>{tr(locale, "changes", change.reason)}</p>
              {change.conflict && (
                <p className="alert">{tr(locale, "changes", "conflict")}</p>
              )}
              <div className="compare-grid">
                {["before", "after"].map((side) => (
                  <div key={side}>
                    <h4>{tr(locale, "changes", side)}</h4>
                    {change[side]?.map((snap: Data, j: number) => (
                      <div key={j}>
                        <Snapshot value={snap.record} locale={locale} />
                        {snap.source_ids?.map((sid: string) => (
                          <Button key={sid} onClick={() => setSource(sid)}>
                            {tr(locale, "changes", "source")} ↗
                          </Button>
                        ))}
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            </section>
          ))}
          {data.status === "verified" && !data.items?.length && (
            <p>
              {say(
                locale,
                "No record snapshots are included in this operation.",
                "此操作未包含记录快照。",
              )}
            </p>
          )}
          {data.has_more && (
            <Button onClick={() => setCursor(data.cursor)}>
              {say(locale, "Continue verification", "继续验证")}
            </Button>
          )}
        </>
      )}
      {source && (
        <Original
          locale={locale}
          path={
            "/__knowledge_change_source__?" +
            new URLSearchParams({ id, source, cursor: data?.cursor || cursor })
          }
          onClose={() => setSource("")}
        />
      )}
    </Dialog>
  );
}
