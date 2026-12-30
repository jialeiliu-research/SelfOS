import { useEffect, useState } from "react";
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
  Run,
  Estimate,
  blocked,
  lines,
  type Props,
  type Data,
} from "./advanced-common";
import { Changes, Corrections } from "./RecordTools";
import { Documents } from "./Documents";

export function Tools({
  locale,
  onClose,
  onDone,
  onRecord,
  onAsk,
  initialPanel = "",
}: Props & {
  onRecord: (id: string) => void;
  onAsk: (text: string) => void;
  initialPanel?: string;
}) {
  const [panel, setPanel] = useState('');
  useEffect(()=>{if(initialPanel)setPanel(initialPanel);},[initialPanel]);
  const [source, setSource] = useState("");
  const close = () => setPanel("");
  const entries = [
    [
      "documents",
      "Documents",
      "文档",
      "Manage uploaded originals and preview processing.",
      "管理上传原文与整理预览。",
    ],
    [
      "changes",
      "Knowledge changes",
      "知识变更",
      "Saved operations and their original evidence.",
      "已保存的操作与原始证据。",
    ],
    [
      "corrections",
      "Correction history",
      "更正历史",
      "Review and undo your corrections.",
      "查看并撤销知识更正。",
    ],
    [
      "schedule",
      "Scheduled processing",
      "定时整理",
      "Choose sources, frequency and request limits.",
      "选择来源、频率与请求上限。",
    ],
    [
      "privacy",
      "Privacy and migration",
      "隐私与迁移",
      "Manage exclusions and portable exports.",
      "管理排除规则与可迁移导出。",
    ],
    [
      "preferences",
      "Import settings and recovery",
      "导入设置与恢复",
      "Retention preferences, allowance and saved work.",
      "整理偏好、请求额度和已保存工作。",
    ],
    [
      "native",
      "Native sources",
      "原生来源",
      "OpenCode databases and DeepSeek conversation folders.",
      "OpenCode 数据库与 DeepSeek 对话文件夹。",
    ],
    [
      "quality",
      "Retention diagnostics",
      "保留诊断",
      "Inspect metadata and source coverage.",
      "检查整理过程与来源覆盖情况。",
    ],
    [
      "staging",
      "Pending updates",
      "待审核更新",
      "Review proposed vault file changes before applying.",
      "审核知识库文件更新后再应用。",
    ],
    [
      "life",
      "Life overview",
      "生活概览",
      "Inspect existing dimension scores and their history.",
      "查看已有的维度评分与历史。",
    ],
  ];
  return (
    <Dialog wide title={say(locale, "Tools", "工具")} onClose={onClose}>
      <div className="tools-grid">
        {entries.map(([key, en, zh, description, descriptionZh]) => (
          <button className="record" key={key} onClick={() => setPanel(key)}>
            <h3>{say(locale, en, zh)}</h3>
            <p>{say(locale, description, descriptionZh)}</p>
            <span>↗</span>
          </button>
        ))}
      </div>
      {panel === "changes" && <Changes locale={locale} onClose={close} />}{" "}
      {panel === "corrections" && (
        <Corrections locale={locale} onClose={close} onDone={onDone} />
      )}{" "}
      {panel === "schedule" && <Schedule locale={locale} onClose={close} />}{" "}
      {panel === "privacy" && (
        <Privacy locale={locale} onClose={close} onDone={onDone} />
      )}{" "}
      {panel === "preferences" && (
        <ImportPreferences locale={locale} onClose={close} onDone={onDone} />
      )}{" "}
      {panel === "documents" && (
        <Documents locale={locale} onClose={close} onDone={onDone} />
      )}
      {panel === "native" && (
        <NativeSources locale={locale} onClose={close} onDone={onDone} />
      )}{" "}
      {panel === "quality" && (
        <Quality
          locale={locale}
          onClose={close}
          onRecord={onRecord}
          onSource={setSource}
        />
      )}{" "}
      {panel === "staging" && (
        <Staging locale={locale} onClose={close} onDone={onDone} />
      )}{" "}
      {panel === "life" && (
        <Life locale={locale} onClose={close} onAsk={onAsk} />
      )}{" "}
      {source && (
        <Original id={source} locale={locale} onClose={() => setSource("")} />
      )}
    </Dialog>
  );
}

function Schedule({ locale, onClose }: Props) {
  const [revision, setRevision] = useState(0),
    [config, setConfig] = useState<Data>(),
    [confirm, setConfirm] = useState(false),
    [live, setLive] = useState<Data>();
  const { data, error } = useResource("/__knowledge_schedule__", revision);
  const action = useAction();
  useEffect(() => {
    if (data) {
      setConfig(data.config);
      setLive(data);
    }
  }, [data]);
  useEffect(() => {
    let alive = true;
    const timer = setInterval(
      () =>
        request<Data>("/__knowledge_schedule__")
          .then((x) => {
            if (alive) setLive(x);
          })
          .catch(() => {}),
      5000,
    );
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);
  const toggle = (entry: Data, checked: boolean) => {
    if (!config) return;
    setConfig({
      ...config,
      entries: checked
        ? [...config.entries, entry]
        : config.entries.filter(
            (x: Data) => x.path !== entry.path || x.kind !== entry.kind,
          ),
    });
  };
  const save = () =>
    action.act(async () => {
      setConfirm(false);
      await request("/__knowledge_schedule__", config);
      setRevision((x) => x + 1);
      action.setNotice(say(locale, "Schedule saved", "定时设置已保存"));
    });
  return (
    <Dialog wide title={tr(locale, "schedule", "title")} onClose={onClose}>
      <State locale={locale} data={data} error={error} />
      <Alert locale={locale} error={action.error} />
      {config && (
        <fieldset className="form-grid" disabled={action.busy}>
          <p className="muted">
            {say(
              locale,
              "When enabled, selected sources are processed automatically by your configured model while SelfOS is running.",
              "开启后，SelfOS 运行期间会自动使用已配置模型整理所选来源。",
            )}
          </p>
          <label className="check">
            <input
              type="checkbox"
              checked={config.enabled}
              onChange={(e) =>
                setConfig({ ...config, enabled: e.target.checked })
              }
            />
            {tr(locale, "schedule", "enabled")}
          </label>
          <div className="filters">
            <label>
              {tr(locale, "schedule", "frequency")}
              <select
                value={config.interval_minutes}
                onChange={(e) =>
                  setConfig({
                    ...config,
                    interval_minutes: Number(e.target.value),
                  })
                }
              >
                {[15, 60, 360, 1440].map((n) => (
                  <option key={n} value={n}>
                    {tr(locale, "schedule", "every_" + n)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {say(locale, "Maximum requests per run", "每次运行的请求上限")}
              <input
                type="number"
                min={1}
                max={10000}
                value={config.max_requests}
                onChange={(e) =>
                  setConfig({ ...config, max_requests: Number(e.target.value) })
                }
              />
            </label>
          </div>
          <h3>{tr(locale, "schedule", "sources")}</h3>
          {data?.available.map((entry: Data) => (
            <label className="check" key={entry.kind + entry.path}>
              <input
                type="checkbox"
                checked={config.entries.some(
                  (x: Data) => x.kind === entry.kind && x.path === entry.path,
                )}
                onChange={(e) => toggle(entry, e.target.checked)}
              />
              <span>
                {tr(locale, "schedule", entry.kind)}
                <small className="source-path">{entry.path}</small>
              </span>
            </label>
          ))}
          {!data?.available.length && (
            <p>{tr(locale, "schedule", "no_sources")}</p>
          )}
          <Button primary onClick={() => setConfirm(true)}>
            {say(locale, "Save schedule", "保存定时设置")}
          </Button>
        </fieldset>
      )}
      {live && (
        <section className="tool-card">
          <p>
            {say(locale, "Next run", "下次运行")}:{" "}
            {live.state.next_run
              ? new Date(live.state.next_run * 1000).toLocaleString(locale)
              : "—"}
          </p>
          <p>
            {say(locale, "Last result", "上次结果")}:{" "}
            {live.state.last_result
              ? tr(
                  locale,
                  "schedule",
                  "outcome." + live.state.last_result.status,
                )
              : tr(locale, "schedule", "never")}
          </p>
          <Button
            disabled={!live.job.running}
            onClick={() =>
              action.act(async () => {
                await request("/__knowledge_stop__", {
                  job_id: live.job.job_id,
                });
                action.setNotice(tr(locale, "schedule", "stopping"));
              })
            }
          >
            {say(locale, "Stop current run", "停止当前整理")}
          </Button>
        </section>
      )}
      <p role="status">{action.notice}</p>
      {confirm && (
        <Confirm
          locale={locale}
          title={say(locale, "Save schedule", "保存定时设置")}
          onClose={() => setConfirm(false)}
          onConfirm={save}
        >
          {config?.enabled
            ? say(
                locale,
                "Enable automatic model processing for these selected sources?",
                "启用所选来源的自动模型整理？",
              )
            : say(
                locale,
                "Save this disabled schedule?",
                "保存此设置并关闭自动整理？",
              )}
        </Confirm>
      )}
    </Dialog>
  );
}

function Privacy({ locale, onClose, onDone }: Props) {
  const [revision, setRevision] = useState(0),
    [selection, setSelection] = useState<Data>(),
    [rules, setRules] = useState(""),
    [originals, setOriginals] = useState(false),
    [backups, setBackups] = useState(false),
    [audit, setAudit] = useState("none"),
    [recent, setRecent] = useState(20),
    [prepared, setPrepared] = useState<Data>(),
    [file, setFile] = useState<File>(),
    [report,setReport]=useState<Data>(),
    [confirm, setConfirm] = useState("");
  const { data, error } = useResource("/__privacy__", revision);
  const action = useAction();
  useEffect(() => {
    if (data) {
      setSelection(data.selection);
      setRules(
        [
          ...(data.selection.exclusions || []),
          ...(data.selection.privacy_exclusions || []),
        ].join("\n"),
      );
    }
  }, [data]);
  const invalidate = () => setPrepared(undefined);
  const save = () =>
    action.act(async () => {
      setConfirm("");
      if (!selection) return;
      await request("/__privacy__", {
        action: "save",
        selection: {
          ...selection,
          exclusions: [],
          privacy_exclusions: lines(rules),
        },
      });
      invalidate();
      setRevision((x) => x + 1);
      onDone?.();
      action.setNotice(tr(locale, "privacy", "saved"));
    });
  const importFile = () =>
    action.act(async () => {
      setConfirm("");
      if (!file || file.size > 90 * 1024 * 1024)
        throw Error("package_too_large");
      const value = JSON.parse(await file.text());
      const imported=await request<Data>("/__privacy__", { action: "import", package: value });
      setReport(imported.sources);
      setFile(undefined);
      setRevision((x) => x + 1);
      onDone?.();
      action.setNotice(tr(locale, "privacy", "imported"));
    });
  return (
    <Dialog wide title={tr(locale, "privacy", "title")} onClose={onClose}>
      <State locale={locale} data={data} error={error} />
      <Alert locale={locale} error={action.error} />
      <p className="muted">{tr(locale, "privacy", "transmission")}</p>
      <p className="muted">{tr(locale, "privacy", "effect")}</p>
      {selection && (
        <fieldset className="form-grid" disabled={action.busy}>
          <p>
            {say(locale, "Model destination", "模型目标")}:{" "}
            {data?.destination.provider} · {data?.destination.model} ·{" "}
            {data?.destination.base_url}
          </p>
          <p>
            {say(locale, "Withheld sources", "已排除来源")}:{" "}
            {data?.withheld_sources}
          </p>
          <label>
            {tr(locale, "privacy", "rules")}
            <textarea
              value={rules}
              onChange={(e) => {
                setRules(e.target.value);
                invalidate();
              }}
            />
          </label>
          <Button primary onClick={() => setConfirm("save")}>
            {tr(locale, "privacy", "save")}
          </Button>
          <section className="tool-card">
            <h3>{say(locale, "Portable export", "迁移导出")}</h3>
            <p className="muted">{tr(locale, "privacy", "export_note")}</p>
            <label className="check">
              <input
                type="checkbox"
                checked={originals}
                onChange={(e) => {
                  setOriginals(e.target.checked);
                  invalidate();
                }}
              />
              {tr(locale, "privacy", "originals")}
            </label>
            <label className="check">
              <input
                type="checkbox"
                checked={backups}
                onChange={(e) => {
                  setBackups(e.target.checked);
                  invalidate();
                }}
              />
              {tr(locale, "privacy", "backups")}
            </label>
            <label>
              {say(locale, "Operation history", "操作历史")}
              <select
                value={audit}
                onChange={(e) => {
                  setAudit(e.target.value);
                  invalidate();
                }}
              >
                {["none", "recent", "all"].map((k) => (
                  <option key={k} value={k}>
                    {say(
                      locale,
                      k === "none"
                        ? "No history"
                        : k === "recent"
                          ? "Recent operations"
                          : "All operations",
                      k === "none"
                        ? "不包含历史"
                        : k === "recent"
                          ? "近期操作"
                          : "全部操作",
                    )}
                  </option>
                ))}
              </select>
            </label>
            {audit === "recent" && (
              <label>
                {say(locale, "Recent operation count", "近期操作数量")}
                <input
                  type="number"
                  min={1}
                  max={1000}
                  value={recent}
                  onChange={(e) => {
                    setRecent(Number(e.target.value));
                    invalidate();
                  }}
                />
              </label>
            )}
            <Button
              onClick={() =>
                action.act(async () => {
                  setPrepared(
                    await request("/__privacy__", {
                      action: "export",
                      originals,
                      backups,
                      audit,
                      audit_recent: recent,
                    }),
                  );
                })
              }
            >
              {say(locale, "Prepare export", "准备导出")}
            </Button>
            {prepared && (
              <>
                <p role="status">
                  {say(
                    locale,
                    "Export ready. Review inclusion options before downloading.",
                    "导出已准备，请核对包含内容后下载。",
                  )}
                </p>
                <Button
                  primary
                  onClick={() => {
                    const url = URL.createObjectURL(
                      new Blob([JSON.stringify(prepared, null, 2)], {
                        type: "application/json",
                      }),
                    );
                    const link = document.createElement("a");
                    link.href = url;
                    link.download = "selfos-portable.json";
                    link.click();
                    setTimeout(() => URL.revokeObjectURL(url), 1000);
                  }}
                >
                  {say(locale, "Download package", "下载迁移包")}
                </Button>
              </>
            )}
          </section>
          <section className="tool-card">
            <h3>{say(locale, "Import a portable package", "导入迁移包")}</h3>
            <p className="muted">
              {say(
                locale,
                "Use an empty knowledge vault. Account credentials and API keys are not imported.",
                "请使用空知识库。迁移包不会导入账户凭据和 API 密钥。",
              )}
            </p>
            <input
              type="file"
              accept=".json"
              onChange={(e) => {
                setFile(e.target.files?.[0]);
                e.target.value = "";
                invalidate();
              }}
            />
            {file && (
              <>
                <p>{file.name}</p>
                <Button onClick={() => setConfirm("import")}>
                  {say(locale, "Import package", "导入迁移包")}
                </Button>
              </>
            )}
          </section>
        </fieldset>
      )}
      <p role="status">{action.notice}</p>
      {report&&<section className="tool-card"><h3>{say(locale,'Source resolution report','来源解析报告')}</h3><Snapshot locale={locale} value={report}/></section>}
      {confirm && (
        <Confirm
          locale={locale}
          title={say(locale, "Confirm change", "确认更改")}
          onClose={() => setConfirm("")}
          onConfirm={confirm === "save" ? save : importFile}
        >
          {confirm === "save"
            ? say(
                locale,
                "Save these exclusions for future model requests?",
                "保存这些排除规则，应用于后续模型请求？",
              )
            : say(
                locale,
                "Import this package into the current empty knowledge vault?",
                "将此迁移包导入当前空知识库？",
              )}
        </Confirm>
      )}
    </Dialog>
  );
}

function ImportPreferences({ locale, onClose, onDone }: Props) {
  const [revision, setRevision] = useState(0),
    [domains, setDomains] = useState(""),
    [detail, setDetail] = useState("balanced"),
    [limit, setLimit] = useState(1),
    [confirm, setConfirm] = useState(""),
    [run, setRun] = useState("");
  const { data, error } = useResource("/__knowledge_settings__", revision);
  const usage = useResource("/__knowledge_usage__", revision);
  const action = useAction();
  useEffect(() => {
    if (data) {
      setDomains(data.settings.domains.join(", "));
      setDetail(data.settings.detail);
      setLimit(data.usage?.budget?.max_requests ?? 1);
    }
  }, [data]);
  return (
    <Dialog
      wide
      title={say(locale, "Import settings and recovery", "导入设置与恢复")}
      onClose={onClose}
    >
      <State locale={locale} data={data} error={error || usage.error} />
      <Alert locale={locale} error={action.error} />
      {data && (
        <>
          <fieldset className="form-grid" disabled={action.busy}>
            <p className="muted">
              {say(
                locale,
                "Domains choose what to retain; detail controls context depth. Original conversations are preserved.",
                "领域决定保留什么，细节等级控制上下文深度。原始对话会保留。",
              )}
            </p>
            <label>
              {say(locale, "Domains, separated by commas", "领域，以逗号分隔")}
              <input
                value={domains}
                onChange={(e) => setDomains(e.target.value)}
                maxLength={1000}
              />
            </label>
            <label>
              {say(locale, "Detail", "细节等级")}
              <select
                value={detail}
                onChange={(e) => setDetail(e.target.value)}
              >
                {["concise", "balanced", "detailed"].map((k) => (
                  <option key={k} value={k}>
                    {say(
                      locale,
                      k,
                      k === "concise"
                        ? "简洁"
                        : k === "balanced"
                          ? "均衡"
                          : "详细",
                    )}
                  </option>
                ))}
              </select>
            </label>
            <div className="actions">
              <Button
                primary
                onClick={() =>
                  action.act(async () => {
                    await request("/__knowledge_settings__", {
                      domains: [
                        ...new Set(
                          domains
                            .split(/[,，]/)
                            .map((x) => x.trim())
                            .filter(Boolean),
                        ),
                      ],
                      detail,
                    });
                    setRevision((x) => x + 1);
                    onDone?.();
                    action.setNotice(
                      say(locale, "Settings saved", "设置已保存"),
                    );
                  })
                }
              >
                {say(locale, "Save settings", "保存设置")}
              </Button>
              <Button onClick={() => setConfirm("rebuild")}>
                {say(locale, "Save and rebuild", "保存并重新整理")}
              </Button>
              <Button
                disabled={!data.last_operation?.id}
                onClick={() => setConfirm("restore")}
              >
                {say(locale, "Undo last import", "撤销上次导入")}
              </Button>
            </div>
            <label>
              {say(
                locale,
                "Maximum model requests per operation",
                "每次操作的模型请求上限",
              )}
              <input
                type="number"
                min={1}
                max={10000}
                value={limit}
                onChange={(e) => setLimit(Number(e.target.value))}
              />
            </label>
            <Button
              onClick={() =>
                action.act(async () => {
                  await request("/__knowledge_budget__", {
                    max_requests: limit,
                  });
                  setRevision((x) => x + 1);
                  action.setNotice(
                    say(locale, "Allowance saved", "额度已保存"),
                  );
                })
              }
            >
              {say(locale, "Save request allowance", "保存请求额度")}
            </Button>
          </fieldset>
          <p role="status">{action.notice}</p>
          {data.needs_rebuild && (
            <p className="muted">
              {say(
                locale,
                "Settings changed; the next import rebuilds automatically.",
                "设置已改变，下次导入会自动重新整理。",
              )}
            </p>
          )}
          <section className="tool-card">
            <h3>{say(locale, "Saved work", "已保存工作")}</h3>
            <p>
              {say(locale, "Saved checkpoints", "已保存检查点")}:{" "}
              {data.saved_checkpoints}
            </p>
            {data.publication?.operations?.map((item: Data) => (
              <article className="tool-card" key={item.id}>
                <h4>{item.id}</h4>
                <p>
                  {item.status} · {item.phase}
                </p>
                {item.checkpoint && (
                  <p>
                    {say(locale, "Checkpoint", "检查点")}: {item.checkpoint}
                  </p>
                )}
                {item.resume_eligible && (
                  <Button onClick={() => setRun("/__knowledge_stream__")}>
                    {say(
                      locale,
                      "Continue saved processing",
                      "继续已保存的整理",
                    )}
                  </Button>
                )}
              </article>
            ))}
            <Button onClick={() => setRevision((x) => x + 1)}>
              {say(locale, "Refresh status", "刷新状态")}
            </Button>
          </section>
          <section className="tool-card">
            <h3>{say(locale, "Request usage", "请求用量")}</h3>
            {usage.data?.runs?.map((item: Data, i: number) => (
              <div key={item.id || i}>
                <p>
                  {say(locale, "Requests", "请求")}: {item.used} / {item.limit}{" "}
                  · {say(locale, "Failed attempts", "失败尝试")}:{" "}
                  {item.failed_attempts}
                </p>
                <p>
                  {say(locale, "Input / output tokens", "输入 / 输出 token")}:{" "}
                  {item.input_tokens} / {item.output_tokens} ·{" "}
                  {say(locale, "Seconds", "秒")}: {item.elapsed_seconds}
                </p>
                {item.missing_usage > 0 && (
                  <p>
                    {say(
                      locale,
                      "Some provider usage is unavailable.",
                      "部分供应商用量数据不可用。",
                    )}
                  </p>
                )}
              </div>
            ))}
            {!usage.data?.runs?.length && (
              <p>{say(locale, "No recorded usage.", "暂无用量记录。")}</p>
            )}
          </section>
        </>
      )}
      {confirm && (
        <Confirm
          locale={locale}
          title={say(locale, "Confirm operation", "确认操作")}
          onClose={() => setConfirm("")}
          onConfirm={() =>
            action.act(async () => {
              const operation = confirm;
              setConfirm("");
              if (operation === "restore") {
                await request("/__knowledge_restore__", {
                  operation_id: data?.last_operation.id,
                });
                setRevision((x) => x + 1);
                onDone?.();
                action.setNotice(
                  say(
                    locale,
                    "Last import restored; backups retained.",
                    "已撤销上次导入，备份保留。",
                  ),
                );
              } else {
                await request("/__knowledge_settings__", {
                  domains: [
                    ...new Set(
                      domains
                        .split(/[,，]/)
                        .map((x) => x.trim())
                        .filter(Boolean),
                    ),
                  ],
                  detail,
                });
                setRun("/__knowledge_stream__?action=rebuild");
              }
            })
          }
        >
          {confirm === "restore"
            ? say(
                locale,
                "Restore the previous knowledge state? Backups remain available.",
                "恢复到上次导入之前的知识状态？备份会保留。",
              )
            : say(
                locale,
                "Save these settings and rebuild all selected sources using your configured model?",
                "保存设置并使用已配置模型重新整理所有已选来源？",
              )}
        </Confirm>
      )}
      {run && (
        <Run
          locale={locale}
          path={run}
          onClose={() => setRun("")}
          onDone={() => {
            setRevision((x) => x + 1);
            onDone?.();
          }}
        />
      )}
    </Dialog>
  );
}

function NativeSources({ locale, onClose, onDone }: Props) {
  const [revision, setRevision] = useState(0),
    [selection, setSelection] = useState<Data>(),
    [entries, setEntries] = useState<Data[]>([]),
    [path, setPath] = useState(""),
    [kind, setKind] = useState("opencode_database"),
    [exclusions, setExclusions] = useState(""),
    [active, setActive] = useState<Data>(),
    [preview, setPreview] = useState<Data>(),
    [run, setRun] = useState("");
  const privacy = useResource("/__privacy__", revision);
  const onboarding = useResource("/__onboarding__", revision);
  const action = useAction();
  useEffect(() => {
    if (privacy.data) {
      const selected = privacy.data.selection;
      setSelection(selected);
      setEntries(
        selected.entries ||
          selected.roots.map((p: string) => ({ kind: "directory", path: p })),
      );
      setExclusions((selected.project_exclusions || []).join("\n"));
    }
  }, [privacy.data]);
  const isDirty =
    JSON.stringify(entries) !==
      JSON.stringify(
        selection?.entries ||
          selection?.roots?.map((path: string) => ({
            kind: "directory",
            path,
          })) ||
          [],
      ) ||
    JSON.stringify(lines(exclusions)) !==
      JSON.stringify(selection?.project_exclusions || []);
  const save = () =>
    action.act(async () => {
      await request("/__privacy__", {
        action: "save",
        selection: {
          ...selection,
          version: 2,
          entries,
          roots: entries
            .filter((x) => x.kind === "directory")
            .map((x) => x.path),
          project_exclusions: lines(exclusions),
        },
      });
      setRevision((x) => x + 1);
      setPreview(undefined);
      action.setNotice(say(locale, "Source selection saved", "来源选择已保存"));
    });
  const prepare = (entry: Data, restart = false) =>
    action.act(async () => {
      setActive(entry);
      setPreview(undefined);
      const p = await request<Data>("/__knowledge_native_preview__", {
        entry,
        restart,
      });
      p.workload = await request(
        "/__knowledge_preview_estimate__?" +
          new URLSearchParams({ kind: "native", id: p.id }),
      );
      setPreview(p);
    });
  return (
    <Dialog
      wide
      title={say(locale, "Native sources", "原生来源")}
      onClose={onClose}
    >
      <State
        locale={locale}
        data={privacy.data}
        error={privacy.error || onboarding.error}
      />
      <Alert locale={locale} error={action.error} />
      {selection && (
        <fieldset className="form-grid" disabled={action.busy}>
          <p className="muted">
            {say(
              locale,
              "Save the selected source before previewing. Preview does not call a model.",
              "预览前请保存来源选择。预览不会调用模型。",
            )}
          </p>
          <div className="filters">
            <label>
              {say(locale, "Source type", "来源类型")}
              <select value={kind} onChange={(e) => setKind(e.target.value)}>
                <option value="opencode_database">OpenCode</option>
                <option value="deepseek_directory">DeepSeek</option>
                <option value="directory">Claude / Codex</option>
              </select>
            </label>
            <label>
              {say(locale, "Absolute source path", "来源绝对路径")}
              <input value={path} onChange={(e) => setPath(e.target.value)} />
            </label>
            <Button
              disabled={!path.trim()}
              onClick={() => {
                if (
                  !entries.some(
                    (x) => x.kind === kind && x.path === path.trim(),
                  )
                )
                  setEntries([...entries, { kind, path: path.trim() }]);
                setPath("");
                setPreview(undefined);
              }}
            >
              {say(locale, "Add source", "添加来源")}
            </Button>
          </div>
          {entries.map((entry: Data) => (
            <div className="tool-card" key={entry.kind + entry.path}>
              <p className="source-path">
                {entry.kind} · {entry.path}
              </p>
              <div className="actions">
                <Button
                  onClick={() => {
                    setEntries(entries.filter((x) => x !== entry));
                    setPreview(undefined);
                  }}
                >
                  {say(locale, "Remove from selection", "移出选择")}
                </Button>
                {entry.kind !== "directory" && (
                  <Button
                    disabled={
                      isDirty ||
                      !privacy.data?.selection.entries?.some(
                        (x: Data) =>
                          x.path === entry.path && x.kind === entry.kind,
                      )
                    }
                    onClick={() => prepare(entry)}
                  >
                    {say(locale, "Preview sample", "预览样本")}
                  </Button>
                )}
              </div>
            </div>
          ))}
          {onboarding.data?.availability
            ?.filter((x: Data) => x.kind && x.kind !== "directory")
            .map((entry: Data, i: number) => (
              <Button
                key={i}
                disabled={entries.some((x) => x.path === entry.path)}
                onClick={() =>
                  setEntries([
                    ...entries,
                    { kind: entry.kind, path: entry.path },
                  ])
                }
              >
                {say(locale, "Add discovered source", "添加发现的来源")}:{" "}
                {entry.kind} · {entry.path}
              </Button>
            ))}
          <label>
            {say(
              locale,
              "Excluded project directories, one absolute path per line",
              "排除的项目目录，每行一个绝对路径",
            )}
            <textarea
              value={exclusions}
              onChange={(e) => {
                setExclusions(e.target.value);
                setPreview(undefined);
              }}
            />
          </label>
          <Button primary onClick={save}>
            {say(locale, "Save source selection", "保存来源选择")}
          </Button>
          <p role="status">{action.notice}</p>
          {preview && (
            <section className="tool-card">
              <h3>{say(locale, "Sample preview", "样本预览")}</h3>
              <p>
                {preview.sessions?.length ?? 0}{" "}
                {say(locale, "session parts", "个会话片段")}
              </p>
              <Estimate locale={locale} value={preview.workload} />
              {preview.sessions?.map((session: Data, i: number) => (
                <details key={i}>
                  <summary>
                    {session.project_id || say(locale, "Session", "会话")}
                  </summary>
                  {session.messages?.map((message: Data, j: number) => (
                    <pre className="source-text" key={j}>
                      {message.role} · {message.timestamp}
                      {"\n"}
                      {message.text}
                    </pre>
                  ))}
                </details>
              ))}
              <div className="actions">
                <Button
                  primary
                  disabled={
                    !preview.sessions?.length || blocked(preview.workload)
                  }
                  onClick={() =>
                    setRun(
                      "/__knowledge_stream__?native_preview=" +
                        encodeURIComponent(preview.id),
                    )
                  }
                >
                  {say(locale, "Start processing", "开始整理")}
                </Button>
                <Button onClick={() => active && prepare(active)}>
                  {say(locale, "Next sample", "下一份样本")}
                </Button>
                <Button onClick={() => active && prepare(active, true)}>
                  {say(locale, "Restart preview", "重新预览")}
                </Button>
                <Button
                  onClick={() =>
                    action.act(async () => {
                      setPreview({
                        ...preview,
                        workload: await request(
                          "/__knowledge_preview_estimate__?" +
                            new URLSearchParams({
                              kind: "native",
                              id: preview.id,
                            }),
                        ),
                      });
                    })
                  }
                >
                  {say(locale, "Refresh estimate", "刷新估算")}
                </Button>
              </div>
            </section>
          )}
        </fieldset>
      )}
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

function Quality({
  locale,
  onClose,
  onRecord,
  onSource,
}: Props & { onRecord: (id: string) => void; onSource: (id: string) => void }) {
  const [revision, setRevision] = useState(0);
  const { data, error } = useResource("/__knowledge_quality__", revision);
  return (
    <Dialog wide title={tr(locale, "quality", "title")} onClose={onClose}>
      <p className="muted">{tr(locale, "quality", "boundary")}</p>
      <p className="muted">{tr(locale, "quality", "limits")}</p>
      <Button onClick={() => setRevision((x) => x + 1)}>
        {tr(locale, "quality", "refresh")}
      </Button>
      <State locale={locale} data={data} error={error} />
      {data && (
        <>
          {data.incomplete && (
            <p className="alert">{tr(locale, "quality", "incomplete")}</p>
          )}
          {data.scoped && <p>{tr(locale, "quality", "scoped")}</p>}
          <section className="tool-card">
            <h3>{tr(locale, "quality", "current")}</h3>
            {Object.entries(data.counts).map(([k, v]) => (
              <p key={k}>
                {tr(locale, "search", k === "cards" ? "projects" : k)}:{" "}
                {String(v)}
              </p>
            ))}
          </section>
          {Object.entries(data.categories).map(([k, value]) => (
            <section className="tool-card" key={k}>
              <h3>{tr(locale, "search", k)}</h3>
              <p>{tr(locale, "quality", (value as Data).explanation)}</p>
              <p>
                {tr(locale, "quality", "coverage", {
                  count: (value as Data).reviewed_session_parts,
                })}
              </p>
            </section>
          ))}
          <section className="tool-card">
            <h3>{tr(locale, "quality", "stages")}</h3>
            {Object.entries(data.stages).map(([k, value]) => (
              <p key={k}>
                {tr(locale, "quality", k)}: {(value as Data).total}{" "}
                {tr(locale, "quality", (value as Data).unit)}
              </p>
            ))}
          </section>
          <h3>{tr(locale, "quality", "examples")}</h3>
          {data.examples.map((item: Data, i: number) => (
            <article className="tool-card" key={i}>
              <p>
                {tr(locale, "quality", item.stage)} ·{" "}
                {tr(locale, "quality", item.reason)}
              </p>
              <div className="actions">
                {item.record_id && (
                  <Button onClick={() => onRecord(item.record_id)}>
                    {tr(locale, "quality", "record")}
                  </Button>
                )}
                {item.source_ids.map((sid: string) =>
                  item.source_available === false ? (
                    <p key={sid}>
                      {tr(locale, "quality", "source_unavailable")}
                    </p>
                  ) : (
                    <Button key={sid} onClick={() => onSource(sid)}>
                      {tr(locale, "quality", "source")} ↗
                    </Button>
                  ),
                )}
              </div>
            </article>
          ))}
          <h3>{tr(locale, "quality", "jobs")}</h3>
          <p className="muted">{tr(locale, "quality", "staging")}</p>
          {data.jobs.map((job: Data) => (
            <p key={job.id}>
              {job.id} · {job.status}{" "}
              {job.retryable ? tr(locale, "quality", "retryable") : ""}
            </p>
          ))}
        </>
      )}
    </Dialog>
  );
}

function Staging({ locale, onClose, onDone }: Props) {
  const [revision, setRevision] = useState(0),
    [selected, setSelected] = useState<string[]>([]),
    [confirm, setConfirm] = useState(false);
  const { data, error } = useResource("/__staging__", revision);
  const action = useAction();
  return (
    <Dialog
      wide
      title={say(locale, "Pending updates", "待审核更新")}
      onClose={onClose}
    >
      <State locale={locale} data={data} error={error} />
      <Alert locale={locale} error={action.error} />
      <p className="muted">
        {say(
          locale,
          "Review each proposed file. Applying replaces the target vault file and removes the pending proposal.",
          "逐项审核文件更新。应用后会替换目标知识库文件，并移除待审核提案。",
        )}
      </p>
      {data?.files.map((item: Data) => (
        <article className="tool-card" key={item.name}>
          <label className="check">
            <input
              type="checkbox"
              checked={selected.includes(item.name)}
              disabled={action.busy}
              onChange={(e) =>
                setSelected(
                  e.target.checked
                    ? [...selected, item.name]
                    : selected.filter((x) => x !== item.name),
                )
              }
            />
            {item.name}
          </label>
          <p className="muted">
            {say(locale, "Target", "目标")}: {item.target}
          </p>
          <pre className="source-text">{item.content}</pre>
        </article>
      ))}
      {data && !data.files.length && (
        <p>{say(locale, "No pending updates.", "暂无待审核更新。")}</p>
      )}
      <Button
        primary
        disabled={!selected.length || action.busy}
        onClick={() => setConfirm(true)}
      >
        {say(locale, "Apply selected updates", "应用所选更新")}
      </Button>
      <p role="status">{action.notice}</p>
      {confirm && (
        <Confirm
          locale={locale}
          title={say(locale, "Apply updates", "应用更新")}
          onClose={() => setConfirm(false)}
          onConfirm={() =>
            action.act(async () => {
              setConfirm(false);
              const result = await request<Data>("/__staging__/apply", {
                files: selected,
              });
              setSelected([]);
              setRevision((x) => x + 1);
              onDone?.();
              action.setNotice(
                say(locale, "Applied", "已应用") +
                  ": " +
                  result.applied.join(", "),
              );
              if (result.errors?.length)
                action.setError(Error(result.errors.join("\n")));
            })
          }
        >
          {say(
            locale,
            "Replace these target vault files with the selected proposals?",
            "用已选提案替换对应的知识库目标文件？",
          )}
        </Confirm>
      )}
    </Dialog>
  );
}

function Life({
  locale,
  onClose,
  onAsk,
}: Props & { onAsk: (text: string) => void }) {
  const [revision, setRevision] = useState(0),
    [run, setRun] = useState("");
  const { data, error } = useResource("/__life_overview__", revision);
  const names: Data = {
    career: ["Career", "职业"],
    work: ["Work", "工作"],
    health: ["Health", "健康"],
    learning: ["Learning", "学习"],
    research: ["Research", "研究"],
    life: ["Life", "生活"],
    family: ["Family", "家庭"],
  };
  return (
    <Dialog
      wide
      title={say(locale, "Life overview", "生活概览")}
      onClose={onClose}
    >
      <State locale={locale} data={data} error={error} />
      <p className="muted">
        {say(
          locale,
          "These are existing local dimension estimates, not objective health or performance measurements. Missing scores stay blank.",
          "这些是已有的本地维度估计，并非客观健康或绩效测量，缺失评分保持空白。",
        )}
      </p>
      {data && (
        <>
          <div className="tools-grid">
            {data.dimensions.map((item: Data) => (
              <section className="tool-card" key={item.key}>
                <h3>
                  {names[item.key]?.[locale === "en" ? 0 : 1] || item.key}
                </h3>
                <p className="score">{item.score ?? "—"}</p>
                <p className="muted">{item.date || "—"}</p>
                <Button
                  onClick={() =>
                    onAsk(
                      say(
                        locale,
                        "Help me review my " +
                          (names[item.key]?.[0] || item.key) +
                          " based on my permitted knowledge.",
                        "请根据允许使用的知识，帮我复盘" +
                          (names[item.key]?.[1] || item.key) +
                          "。",
                      ),
                    )
                  }
                >
                  {say(locale, "Discuss", "讨论")}
                </Button>
              </section>
            ))}
          </div>
          <h3>{say(locale, "Score history", "评分历史")}</h3>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>{say(locale, "Date", "日期")}</th>
                  {data.dimensions.map((d: Data) => (
                    <th key={d.key}>
                      {names[d.key]?.[locale === "en" ? 0 : 1] || d.key}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.history.map((row: Data, i: number) => (
                  <tr key={i}>
                    <td>{row.date}</td>
                    {data.dimensions.map((d: Data) => (
                      <td key={d.key}>
                        {typeof row[d.key] === "number" ? row[d.key] : "—"}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="actions">
            <Button onClick={() => setRun("/__harvest_stream__?full=0")}>
              {say(locale, "Update from recent sources", "从近期来源更新")}
            </Button>
            <Button onClick={() => setRun("/__harvest_stream__?full=1")}>
              {say(locale, "Rebuild from all sources", "从所有来源重新整理")}
            </Button>
            <Button onClick={() => setRevision((x) => x + 1)}>
              {say(locale, "Refresh", "刷新")}
            </Button>
          </div>
        </>
      )}
      {run && (
        <Run
          locale={locale}
          path={run}
          onClose={() => setRun("")}
          onDone={() => setRevision((x) => x + 1)}
        />
      )}
    </Dialog>
  );
}
