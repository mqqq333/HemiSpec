# GUI 用户指南

安装包提供的 `hemispec-gui` 命令用于启动标准 HemiSpec 双向工作流。请从同时安装了 HemiSpec 和 PyTorch 的同一 Python 环境启动。

## 启动

从 `main` 的 Git LFS 源码检出安装当前 GUI：

```bash
git lfs install
git clone https://github.com/cognomicslab/HemiSpec.git
cd HemiSpec
git lfs pull
python -m pip install -e ".[gui,model,classifier]"
git rev-parse HEAD
hemispec-gui
```

请将输出的 commit 哈希与分析记录一同保存。当前 PyPI 项目尚未公开，本指南不使用已归档的 v0.1.0 wheel。打包好的版本见 [GitHub Releases 页面](https://github.com/cognomicslab/HemiSpec/releases)。

## 打开 GUI 前

每名受试者应准备一张 DGN 可用的 GM 图。原始 T1 加权图像必须先通过 FSL 预处理：

```text
T1 加权 NIfTI -> process_single_subject.sh -> *_GM_masked.nii.gz
```

详见[输入与预处理](../input-preprocessing.md)。

## 窗口布局

窗口左侧为设置栏，右侧为运行区。语言切换和浅色/深色按钮位于设置栏顶部。运行期间设置会被锁定。

## 设置

### 灰质图

选择目录，或输入类似下面的 glob：

```text
derivatives/*_GM_masked.nii.gz
```

匹配的文件数显示在分区标题旁。

### 结果保存到

每次运行选择一个新的空输出目录。最终图写入 `voxel_maps/`，表格和可选验证结果写入各自子目录。**打开**按钮用于打开该文件夹。

### 可选内容

- **ROI 表** — 需要图谱；没有标签表时脑区只有编号。开关下方显示当前使用的图谱，点击**更换图谱**可展开**图谱（NIfTI）**和**标签表**两个字段。Atlas 必须与输入图具有相同网格和 affine。自定义 atlas 可用于仅 ROI 导出；已发布分类器则要求兼容的 Glasser 1.5 mm atlas，左侧标签为 `1..180`，右侧为 `1001..1180`。
- **半球分类器验证**需要兼容的 Glasser ROI 特征，以及 Git LFS 检出中的本地分类器包；开启后会同时开启 ROI 表。当前分类器缓存下载不完整；详见[数据与模型](../data-and-models.md)。
- **重测信度**至少需要 2 名受试者、每名 2 次扫描。GUI 使用封装的默认模式，例如 `sub-MSC001_run-01_GM_masked.nii.gz` 和 `sub-MSC001_run-02_GM_masked.nii.gz`；如果文件名为 `sub-001_run-01_GM_masked.nii.gz` 并需要显式 regex/session 参数，请使用 CLI。
- **保留中间文件**会保存用于调试的重建图和方向特定图，并保存供后续独立验证使用的 `intermediate/combined_maps/`。方向特定图使用不同的后缀契约。

### 运行环境

确认 DGN 模型和 PyTorch 已就绪。脑区图谱和分类器仅在启用对应选项时才是必需项。部分缺失或缺失的项目会显示状态词和说明；环境变化后点击**重新检查**。最严重的问题会显示在**开始运行**按钮上方，点击**详情**可滚动到此列表。

## 运行

**开始运行**启动工作流，按钮上会显示将处理多少份扫描。**停止**发出停止请求，处理完当前文件后生效。

运行区显示：

- **标题** — 当前步骤，或上一次运行的结果。
- **进度行** — 已完成份数、本步骤的百分比和已用时间。百分比只针对当前步骤，不是整个任务。
- **步骤条** — 先重建右半球（L→R），再重建左半球（R→L），然后是合并、ROI 表和汇总。`✓` 为已完成，`●` 为进行中，`–` 为已跳过，`■` 为已停止，`!` 为失败。
- **脑切片** — 每侧随扫描完成逐步染色。颜色只表示进度，不是 ANS 或 RNS 数值。

运行结束后，点击**打开结果**可打开输出文件夹，最终图位于 `voxel_maps/`。

### 运行失败或停止时

失败时，标题会指出步骤和第几份扫描，下一行显示错误信息，日志会自动打开并停在末尾。已写入的文件保留在输出文件夹中。目前没有续跑功能：重新运行会从第一份扫描开始，因此请选择新的文件夹，或在覆盖提示中确认。

### 日志与命令

**显示日志**打开工作流输出，可使用**复制日志**和**清空日志**。**显示命令**打开与当前设置对应的 CLI 命令，可使用**复制命令**。

## 可复现性

将**显示命令**中的命令连同 HemiSpec commit/版本、预处理脚本版本、模型包、atlas 版本和已启用的可选验证步骤一起记录到研究方案中。

ANS/RNS 与跨半球 DGN 框架源自 Wang 等人（2024），详见[引用](../citation.md)。
