import { useState } from "react";
import { request, upload } from "./api";
import { Button, Dialog, Alert } from "./components";
import {
  say,
  useResource,
  useAction,
  State,
  Original,
  Run,
  Estimate,
  blocked,
  type Props,
  type Data,
} from "./advanced-common";
export function Documents({ locale, onClose, onDone }: Props) {
  const [revision, setRevision] = useState(0),
    [offset, setOffset] = useState(0),
    [selected, setSelected] = useState<string[]>([]),
    [source, setSource] = useState(""),
    [preview, setPreview] = useState<Data>(),
    [run, setRun] = useState("");
  const { data, error } = useResource(
    "/__knowledge_uploads__?" +
      new URLSearchParams({ offset: String(offset), limit: "50" }),
    revision,
  );
  const action = useAction();
  return (
    <Dialog wide title={say(locale, "Documents", "文档")} onClose={onClose}>
      <State locale={locale} data={data} error={error} />
      <Alert locale={locale} error={action.error} />
      <label>
        {say(locale, "Upload documents", "上传文档")}
        <input
          type="file"
          multiple
          disabled={action.busy}
          onChange={(e) => {
            const files = Array.from(e.target.files || []);
            e.target.value = "";
            action.act(async () => {
              for (const file of files) await upload(file);
              setRevision((x) => x + 1);
              onDone?.();
            });
          }}
        />
      </label>
      {data?.items.map((item: Data) => (
        <article key={item.id} className="tool-card">
          <label className="check">
            <input
              type="checkbox"
              checked={selected.includes(item.id)}
              disabled={action.busy}
              onChange={(e) => {
                setSelected(
                  e.target.checked
                    ? [...selected, item.id]
                    : selected.filter((x) => x !== item.id),
                );
                setPreview(undefined);
              }}
            />
            {item.original_filename}
          </label>
          <p>
            {item.status} · {item.uploaded_at}
          </p>
          <Button onClick={() => setSource(item.id)}>
            {say(locale, "Read original", "查看原文")}
          </Button>
        </article>
      ))}
      {data && !data.items.length && (
        <p>{say(locale, "No documents yet.", "暂无文档。")}</p>
      )}
      <div className="actions">
        <Button
          disabled={!offset || action.busy}
          onClick={() => setOffset(Math.max(0, offset - 50))}
        >
          {say(locale, "Back", "上一页")}
        </Button>
        <Button
          disabled={!data?.has_more || action.busy}
          onClick={() => setOffset(offset + 50)}
        >
          {say(locale, "Read more", "加载更多")}
        </Button>
        <Button
          primary
          disabled={!selected.length || action.busy}
          onClick={() =>
            action.act(async () => {
              const value = await request<Data>(
                "/__knowledge_upload_preview__",
                { ids: selected },
              );
              value.workload = await request(
                "/__knowledge_preview_estimate__?" +
                  new URLSearchParams({ kind: "upload", id: value.id }),
              );
              setPreview(value);
            })
          }
        >
          {say(locale, "Preview selected documents", "预览所选文档")}
        </Button>
      </div>
      {preview && (
        <section className="tool-card">
          <p>
            {preview.sessions?.length ?? 0}{" "}
            {say(locale, "selected parts", "个已选片段")}
          </p>
          <Estimate locale={locale} value={preview.workload} />
          <Button
            primary
            disabled={
              action.busy ||
              !preview.sessions?.length ||
              blocked(preview.workload)
            }
            onClick={() =>
              setRun("/__knowledge_stream__?upload_preview=" + preview.id)
            }
          >
            {say(locale, "Start processing", "开始整理")}
          </Button>
        </section>
      )}
      {source && (
        <Original
          locale={locale}
          path={
            "/__knowledge_upload_source__?" +
            new URLSearchParams({ id: source, limit: "24000" })
          }
          onClose={() => setSource("")}
        />
      )}{" "}
      {run && (
        <Run
          locale={locale}
          path={run}
          onClose={() => setRun("")}
          onDone={() => {
            setPreview(undefined);
            setRevision((x) => x + 1);
            onDone?.();
          }}
        />
      )}
    </Dialog>
  );
}
