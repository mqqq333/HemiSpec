---
hide:
  - navigation
  - toc
---

<div class="hs-home">
<div class="hs-top">
<div>
<p class="hs-kicker">半球特异性神经影像工具包</p>
<h1>HemiSpec</h1>
<p class="hs-credit"><img src="../assets/images/amansbrainhole-mark.svg" alt="" width="16" height="16"><span>由 <strong>阿瞒的脑洞 · A MAN'S BRAINHOLE</strong> 出品</span></p>
<p class="hs-credit hs-credit--lab"><img src="../assets/images/cognomics-lab-mark.svg" alt="" width="20" height="20"><a href="https://github.com/cognomicslab">Cognomics Lab @ZJU</a></p>
</div>
<div>
<p class="hs-intro">HemiSpec 是一个科研软件工具包，将预处理后的灰质图转换为双侧重建衍生的半球指标：<strong>ANS</strong>（absolute neuroanatomical specificity，绝对神经解剖特异性）与 <strong>RNS</strong>（relative neuroanatomical specificity，相对神经解剖特异性）。</p>
<p class="hs-cta"><a class="hs-btn hs-btn--primary" href="quickstart/">快速开始</a><a class="hs-btn" href="input-preprocessing/">输入与预处理</a><a class="hs-more" href="installation/">安装 →</a></p>
</div>
</div>
<div class="hs-shot">
<div class="hs-shot__bar">HemiSpec — ANS/RNS Generation Workbench</div>
<img class="hs-on-light" src="../assets/figures/hemispec-gui-light-zh.png" alt="HemiSpec 桌面工作台：左侧为设置；右侧上方为当前步骤，下方的脑切片随扫描完成逐步染色" width="1550" height="1000">
<img class="hs-on-dark" loading="lazy" src="../assets/figures/hemispec-gui-dark-zh.png" alt="HemiSpec 桌面工作台：左侧为设置；右侧上方为当前步骤，下方的脑切片随扫描完成逐步染色" width="1550" height="1000">
</div>
<p class="hs-shot__note">演示截图：使用占位符路径和模拟运行，运行环境状态显示为全部就绪。</p>
<div class="hs-boundary"><b>输入边界</b><p>HemiSpec 的 DGN <strong>不能直接接收原始 T1 加权 MRI</strong>。每个 T1 图像必须先通过文档中的 FSL 预处理流程，转换为 MNI152 1.5 mm 空间的掩膜灰质图（<code>*_GM_masked.nii.gz</code>）。</p></div>
<h2 class="hs-h2">一次运行，从头到尾</h2>
<figure class="hs-fig hs-video">
<video class="hs-on-light" controls playsinline preload="none" width="1920" height="1080" poster="../assets/video/hemispec-demo-zh-light.jpg" aria-label="HemiSpec 演示视频：选择灰质图、开始运行、双向重建、得到结果"><source src="../assets/video/hemispec-demo-zh-light.mp4" type="video/mp4"><track kind="captions" src="../assets/video/hemispec-demo-zh.vtt" srclang="zh" label="中文"></video>
<video class="hs-on-dark" controls playsinline preload="none" width="1920" height="1080" poster="../assets/video/hemispec-demo-zh-dark.jpg" aria-label="HemiSpec 演示视频：选择灰质图、开始运行、双向重建、得到结果"><source src="../assets/video/hemispec-demo-zh-dark.mp4" type="video/mp4"><track kind="captions" src="../assets/video/hemispec-demo-zh.vtt" srclang="zh" label="中文"></video>
<figcaption>43 秒，真实软件界面，有旁白和字幕。运行过程是模拟的，时间已压缩，未使用真实数据；旁白为合成语音。</figcaption>
</figure>
<h2 class="hs-h2">端到端工作流</h2>
<div class="hs-flow">
<div class="hs-flow__step"><span class="hs-flow__num">01</span><h3>准备输入</h3><p>T1w NIfTI → FSL BET、FAST、MNI 仿射配准、灰质阈值与掩膜 → 掩膜灰质图。</p></div>
<div class="hs-flow__step"><span class="hs-flow__num">02</span><h3>双向重建</h3><p>随包提供的双侧 DGN 在同一预处理灰质网格上执行左到右与右到左推理。</p></div>
<div class="hs-flow__step"><span class="hs-flow__num">03</span><h3>计算 ANS 与 RNS</h3><p>逐体素比较得到 ANS 与 RNS；两个方向合并为目标半球的双侧指标图。</p></div>
<div class="hs-flow__step"><span class="hs-flow__num">04</span><h3>汇总或验证</h3><p>可选地使用兼容 atlas 聚合、运行半球分类器验证，或估计重测信度。</p></div>
</div>
<h2 class="hs-h2">非对称指标</h2>
<div class="hs-metrics">
<div class="hs-metrics__cell"><span class="hs-tag">ANS</span><p class="hs-metrics__name">absolute neuroanatomical specificity · 绝对神经解剖特异性</p><p class="hs-fx">|Act<sub>i</sub> − Recon<sub>i</sub>|</p></div>
<div class="hs-metrics__cell"><span class="hs-tag">RNS</span><p class="hs-metrics__name">relative neuroanatomical specificity · 相对神经解剖特异性</p><p class="hs-fx">|(Act<sub>i</sub> − Recon<sub>i</sub>) / (Act<sub>i</sub> + Recon<sub>i</sub>)|</p></div>
</div>
<p class="hs-source">Wang et al. 2024, <a href="https://doi.org/10.1016/j.patter.2024.100930">Patterns 5:100930</a></p>
<p class="hs-fine">ANS 与 RNS 是非负的重建误差衍生指标，既不是以毫米计量的距离，也不是神经元功能、因果偏侧化或组织病理的直接测量。原始定义来自 Wang 等人（2024）；精确的软件实现解释见 <a href="methods/ans-rns-metrics/">ANS/RNS 指标</a>。</p>
<h2 class="hs-h2">方法一览</h2>
<div class="hs-method">
<figure class="hs-fig">
<a href="../assets/figures/wang2024-patterns-graphical-abstract.jpg"><img src="../assets/figures/wang2024-patterns-graphical-abstract.jpg" alt="Wang 等（2024）图文摘要：基于 context encoder 的跨半球重建与 ANS/RNS 图" width="996" height="996" loading="lazy"></a>
<figcaption>跨半球重建框架的图文摘要。原样转载自 Wang, G. 等（2024），“Using a deep generation network reveals neuroanatomical specificity in hemispheres”，<em>Patterns</em> 5(4):100930，<a href="https://doi.org/10.1016/j.patter.2024.100930">doi:10.1016/j.patter.2024.100930</a>，遵循 <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> 许可。</figcaption>
</figure>
<div class="hs-method__side">
<figure class="hs-fig">
<a class="hs-on-light" href="../assets/figures/hemispec-study-design-zh.png"><img src="../assets/figures/hemispec-study-design-zh.png" alt="跨半球重建与 ANS/RNS 定义" width="1534" height="424" loading="lazy"></a>
<a class="hs-on-dark" href="../assets/figures/hemispec-study-design-dark-zh.png"><img src="../assets/figures/hemispec-study-design-dark-zh.png" alt="跨半球重建与 ANS/RNS 定义" width="1534" height="424" loading="lazy"></a>
<figcaption>图：Ma, Q. 等，“Reconstruction-derived hemispheric specificity captures distributed structural information related to handedness”（稿件准备中）。基于 Wang 等人（2024）重建框架与 ANS/RNS 定义的原理示意。HemiSpec 从 FSL 预处理后的 GM 图开始；ANS/RNS 为非负的 GM 衍生指标，不是以毫米计量的距离。图中标签译自英文原图。</figcaption>
</figure>
<div class="hs-tablewrap">
<table class="hs-table">
<thead>
<tr><th>阶段</th><th>输入</th><th>主要处理</th><th>输出</th></tr>
</thead>
<tbody>
<tr><td>预处理</td><td>T1 加权 NIfTI</td><td>FSL 去颅骨、组织分割、MNI 仿射配准、GM 阈值与掩膜</td><td><code>*_GM_masked.nii.gz</code></td></tr>
<tr><td>重建</td><td>预处理 GM 图</td><td>左到右与右到左 DGN 推理</td><td>目标半球重建图</td></tr>
<tr><td>指标计算</td><td>实际 GM 与重建 GM</td><td>ANS/RNS 残差指标</td><td><code>ANS.L</code>、<code>ANS.R</code>、<code>RNS.L</code>、<code>RNS.R</code></td></tr>
<tr><td>可选汇总</td><td>体素图 + 兼容 atlas</td><td>ROI 聚合</td><td>ROI 长表与宽表</td></tr>
<tr><td>可选验证</td><td>图或 ROI 特征</td><td>半球分类和/或 TRT 分析</td><td>验证表格与图</td></tr>
</tbody>
</table>
</div>
</div>
</div>
<h2 class="hs-h2">原始方法与 HemiSpec 新增</h2>
<div class="hs-versus">
<div class="hs-versus__card"><h3>原始方法（Wang et al. 2024）</h3><ul class="hs-list"><li><span>跨半球 DGN 重建框架</span></li><li><span>ANS 与 RNS 定义</span></li><li><span>已发表科学证据与术语</span></li></ul></div>
<div class="hs-versus__card hs-versus__card--added"><h3>HemiSpec 新增</h3><ul class="hs-list hs-list--teal"><li><span>可安装的 API、CLI 与 GUI 工作流</span></li><li><span>模型资产发现与双侧图导出</span></li><li><span>ROI 汇总、验证工具、文档与发布流程</span></li></ul></div>
</div>
<h2 class="hs-h2">选择使用路径</h2>
<div class="hs-routes">
<a class="hs-route" href="quickstart/"><h3>快速开始<span aria-hidden="true">→</span></h3><p>安装源码检出，检查模型就绪状态，运行 GUI 或双向 CLI。</p></a>
<a class="hs-route" href="methods/"><h3>方法<span aria-hidden="true">→</span></h3><p>阅读重建框架、指标定义与具体实现细节。</p></a>
<a class="hs-route" href="data-and-models/"><h3>数据与模型<span aria-hidden="true">→</span></h3><p>了解 DGN 检查点、分类器包和可选 ROI atlas 的定位方式。</p></a>
</div>
<h2 class="hs-h2">如何引用</h2>
<div class="hs-refs">
<p>使用 HemiSpec 时，请引用原始框架并记录软件发布版本。</p>
<p class="hs-refs__entry">Wang, G., Jiang, N., Ma, Y., Suo, D., Liu, T., Funahashi, S., &amp; Yan, T. (2024). Using a deep generation network reveals neuroanatomical specificity in hemispheres. <em>Patterns, 5</em>(4), 100930.</p>
<p>论文 DOI：<a class="hs-refs__doi" href="https://doi.org/10.1016/j.patter.2024.100930">10.1016/j.patter.2024.100930</a> · Zenodo 记录：<a class="hs-refs__doi" href="https://doi.org/10.5281/zenodo.10466961">10.5281/zenodo.10466961</a></p>
<p>软件与下游研究引用见<a href="citation/">引用</a>页面。</p>
</div>
<h2 class="hs-h2">当前范围</h2>
<div class="hs-limits">
<div><h3>当前支持</h3><ul class="hs-list hs-list--teal"><li><span>体素级 ANS 与 RNS 图</span></li><li><span>具有输入网格兼容 atlas 时的可选 ROI 表</span></li><li><span>使用兼容 Glasser atlas 与标签的可选半球分类器验证</span></li><li><span>可选重测信度</span></li><li><span>源码检出安装；PyPI 项目尚未公开</span></li></ul></div>
<div><h3>不在范围</h3><ul class="hs-list hs-list--dash"><li><span>将原始 T1 加权图像直接作为 DGN 输入</span></li><li><span>将行为表型建模作为内置命令</span></li><li><span>对合成 quickstart 输出作解剖学解释</span></li><li><span>未发表的研究结果</span></li></ul></div>
</div>
<div class="hs-limits__note">
<p><strong>文档对应版本。</strong>本站对应 <code>0.3.0</code> 版本和当前 <code>main</code> 源码检出；归档 <code>v0.1.0</code> 发行包早于本站部分命令。</p>
<p><strong>运行。</strong>每次运行应使用新的或空的输出目录。输出文件夹非空时，GUI 会弹窗提醒，可选择继续或取消，继续运行可能覆盖已有文件；在命令行中，<code>hemispec quickstart</code> 遇到非空 <code>--out-dir</code> 时会拒绝运行，除非传入 <code>--force</code>（该选项会删除并重新生成该目录）；<code>hemispec workflow</code> 与各单步命令不做此检查，请自行选择新文件夹。</p>
</div>
<p class="site-credits">HemiSpec · 由 <strong>阿瞒的脑洞 · A MAN'S BRAINHOLE</strong> 出品 · <a href="https://github.com/cognomicslab">Cognomics Lab @ZJU</a> · 源码：<a href="https://github.com/cognomicslab/HemiSpec">github.com/cognomicslab/HemiSpec</a> · 文档基于 <a href="https://squidfunk.github.io/mkdocs-material/">Material for MkDocs</a> 构建。</p>
</div>
