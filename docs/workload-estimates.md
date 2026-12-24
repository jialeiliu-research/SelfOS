# Preview workload and measured tokens

Before organizing a local sample, selected uploads or an OpenCode preview, SelfOS displays the work for that pinned selection only. It does not estimate the entire archive or automatically start a model request.

The counts distinguish selected parts, unique parts, already published knowledge, reusable saved extraction and parts needing new extraction. Published parts and saved extraction are different: saved extraction can still require project synthesis or review. Metadata lookup is bounded; missing, corrupt or excessive history is reported as unknown.

The displayed token range is a UTF-8 source-excerpt heuristic for new extraction, not an exact tokenizer result, guaranteed bound or whole-run total. System prompts, policy instructions, model output, later synthesis, reviews and retries are extra. Different providers tokenize the same source differently. No prices are calculated.

Remaining requests are an allowance, not a prediction of required calls. Retries and review requests consume the same allowance. Provider-reported input, output and cache token counts stay in the existing usage panel during processing; absent provider usage remains unknown.

Upload estimates use the lower of the current request allowance and the pinned preview limit, including requests already consumed. Invalid budget metadata makes the remaining allowance unknown. Configuration reads used by estimation are limited to 64 KiB per file and contained in the vault or application root; oversized or redirected configuration makes the estimate unavailable.

Reopening an upload or OpenCode preview refreshes its estimate from pinned preview metadata and bounded checkpoint records, without rereading original source contents. Changed policy or selection settings require a new preview. Upload model settings also belong to its existing admission identity. Source contents are checked again at explicit start, so an estimate does not certify source freshness.

Estimation does not change original sources, canonical knowledge, preview receipts or request consumption. Existing stop/resume and explicit request-limit controls apply when organization actually starts.

## 中文说明

本地样本、选中文件和 OpenCode 预览会显示本次选中内容的工作量，区分已发布知识、可复用的提取结果和需要新提取的片段。历史记录读取有上限；无法确认时显示“未知”。

token 区间仅是新提取源文本的粗略估算，不是精确分词结果，也不是整个任务的总消耗。提示词、输出、后续归并、复核和重试会额外消耗。不计算价格。处理期间仍显示模型实际报告的用量；缺失用量不当作零。

重新打开上传或 OpenCode 预览只刷新元数据估算，不重新扫描源内容，也不调用模型。设置变化需要重新准备；真正开始整理时再次检查来源。估算不会消耗额度或修改知识库。停止与恢复仍保留原有进度和请求额度。
