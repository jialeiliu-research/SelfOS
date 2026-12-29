import type { Locale } from "./types";
const pairs = {
  title: ["Your knowledge. A little clearer.", "你的知识，清晰一点。"],
  intro: [
    "Keep the facts, choices and experience that matter. Start with your own sources.",
    "保留重要的事实、选择和经验，从你自己的资料开始。",
  ],
  local: [
    "Local knowledge · Original sources preserved",
    "本地知识 · 保留原始来源",
  ],
  import: ["Import sources", "导入资料"],
  ask: ["Ask your knowledge", "向知识提问"],
  search: ["Search your knowledge", "搜索你的知识"],
  query: [
    "Search decisions, experience and next steps",
    "搜索决策、经验和下一步",
  ],
  all: ["All", "全部"],
  projects: ["Projects", "项目"],
  lessons: ["Experience", "经验"],
  personal_facts: ["Personal facts", "个人事实"],
  preferences: ["Preferences", "偏好"],
  history: ["History", "历史"],
  settings: ["Settings", "设置"],
  theme: ["Change theme", "切换主题"],
  language: ["Language", "语言"],
  model: ["Model and network", "模型与网络"],
  moreTools: ["More tools", "更多工具"],
  close: ["Close", "关闭"],
  back: ["Back", "返回"],
  loading: ["Loading…", "加载中…"],
  empty: [
    "No knowledge yet. Import a small sample to get started.",
    "尚无知识，先导入一个小样本开始。",
  ],
  noMatches: [
    "No matching records. Try a different search.",
    "没有匹配的记录，请调整搜索条件。",
  ],
  failed: [
    "Unable to complete the request. Check the service or model settings and retry.",
    "暂时无法完成，请检查服务或模型设置后重试。",
  ],
  cancelled: ["Cancelled", "已取消"],
  retry: ["Retry", "重试"],
  loadMore: ["Load more", "加载更多"],
  allProjects: ["All projects", "全部项目"],
  allSources: ["All sources", "全部来源"],
  from: ["From date", "开始日期"],
  to: ["To date", "结束日期"],
  clear: ["Clear filters", "清除筛选"],
  details: ["Knowledge record", "知识记录"],
  sources: ["Original sources", "原始来源"],
  source: ["Original source", "原文"],
  quote: ["Supporting quote", "支持引文"],
  decisions: ["Decisions", "决策"],
  blockers: ["Blockers", "阻碍"],
  next_steps: ["Next steps", "下一步"],
  unverified: ["Unverified", "未经验证"],
  conflict: ["Conflicting records", "存在冲突"],
  historical: ["Historical", "历史记录"],
  inference: ["Interpretation", "推断"],
  insufficient: ["Insufficient evidence", "证据不足"],
  context: ["Context record", "上下文记录"],
  login: ["Sign in", "登录"],
  setup: ["Create your password", "设置密码"],
  password: ["Password", "密码"],
  passwordHint: [
    "Use at least 12 characters. Your knowledge stays on this device.",
    "至少 12 个字符，知识保存在这台设备上。",
  ],
  passwordAgain: ["Confirm password", "确认密码"],
  passwordMismatch: ["Passwords do not match.", "两次密码不一致。"],
  signout: ["Sign out", "退出登录"],
  changePassword: ["Change password", "修改密码"],
  currentPassword: ["Current password", "当前密码"],
  recovery: [
    "Local account recovery is required. See the authentication guide.",
    "账户需要在本机恢复，请查看认证说明。",
  ],
  guide: ["Authentication guide", "认证说明"],
  save: ["Save", "保存"],
  saved: ["Saved", "已保存"],
  test: ["Test connection", "测试连接"],
  connected: ["Connection passed", "连接正常"],
  provider: ["Provider", "供应商"],
  baseUrl: ["API endpoint", "API 地址"],
  apiKey: ["API key", "API 密钥"],
  keepKey: ["Leave blank to keep the saved key.", "留空保留已保存密钥。"],
  clearKey: ["Remove saved key", "删除已保存密钥"],
  proxy: ["Proxy mode", "代理模式"],
  proxyUrl: ["Proxy URL", "代理地址"],
  direct: ["Direct", "直连"],
  auto: ["System settings", "使用系统设置"],
  manual: ["Custom proxy", "自定义代理"],
  rootFolders: [
    "Source folders, one absolute path per line",
    "来源文件夹，每行一个绝对路径",
  ],
  exclusions: ["Excluded paths, one per line", "排除路径，每行一个"],
  saveSources: ["Save source selection", "保存来源选择"],
  preview: ["Preview a sample", "预览小样本"],
  previewNotice: [
    "Preview reads a bounded sample without model calls.",
    "预览读取有限样本，不调用模型。",
  ],
  start: ["Start processing", "开始整理"],
  confirmStart: [
    "Selected context will be sent to your configured provider. Start this sample?",
    "选中的内容将发送给已配置的模型供应商。是否开始整理这个样本？",
  ],
  stop: ["Stop processing", "停止整理"],
  running: ["Processing…", "正在整理…"],
  stopping: [
    "Stopping after the current request…",
    "正在停止，将保留当前请求的结果…",
  ],
  completed: ["Processing completed", "整理完成"],
  upload: ["Upload documents", "上传文档"],
  uploadNotice: [
    "Originals are saved locally. Preview and start processing explicitly.",
    "原文保存在本机，预览后再明确启动整理。",
  ],
  documents: ["Uploaded documents", "已上传文档"],
  previewDocuments: ["Preview selected documents", "预览所选文档"],
  noSources: ["No sources selected", "尚未选择来源"],
  sampleReady: ["Sample ready", "样本已就绪"],
  messages: ["Conversation", "对话"],
  knowledge: ["Grounded knowledge", "基于知识回答"],
  conversation: ["General conversation", "普通对话"],
  question: ["Ask about your knowledge…", "向你的知识提问…"],
  send: ["Send", "发送"],
  cancel: ["Cancel request", "取消请求"],
  thinking: ["Thinking…", "思考中…"],
  chatNotice: [
    "Questions use selected knowledge and your configured model.",
    "问题会使用选定知识及已配置的模型。",
  ],
  total: ["Knowledge records", "知识记录"],
  viewSource: ["Read original", "查看原文"],
  sourceNote: [
    "Originals are verified before display. Missing or changed sources stay unavailable.",
    "展示前会验证原文，缺失或已变更的来源不展示。",
  ],
  sourceUnavailable: [
    "This original is missing, changed or excluded.",
    "原文缺失、已变更或被排除。",
  ],
  checkpoint: ["Saved checkpoints", "已保存检查点"],
  cancelNotice: [
    "Request cancelled. An already sent model request may finish.",
    "请求已取消，已经发出的模型请求可能仍会完成。",
  ],
  toolsNotice: [
    "Timeline, corrections, privacy, scheduling, backups and other tools remain available here.",
    "时间线、更正、隐私、调度、备份等完整工具仍可在此使用。",
  ],
  found: ["records found", "条记录"],
  available: ["Available", "可用"],
  unavailable: ["Unavailable", "不可用"],
  keySaved: ["A key is saved", "已保存密钥"],
  keyMissing: ["No key saved", "尚未保存密钥"],
  previewSummary: ["Preview details", "预览详情"],
  refresh: ["Refresh", "刷新"],
} as const;
export type Key = keyof typeof pairs;
export const translate = (locale: Locale, key: Key) =>
  pairs[key][locale === "zh-CN" ? 1 : 0];
export function storage(key: string, fallback: string) {
  try {
    return localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}
export function store(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {}
}
