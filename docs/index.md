---
hide:
  - navigation
  - toc
---

<div class="hs-home">
<div class="hs-top">
<div>
<p class="hs-kicker">Hemisphere-specific neuroimaging toolkit</p>
<h1>HemiSpec</h1>
<p class="hs-credit"><img src="assets/images/amansbrainhole-mark.svg" alt="" width="16" height="16"><span>by <strong>阿瞒的脑洞 · A MAN'S BRAINHOLE</strong></span></p>
<p class="hs-credit hs-credit--lab"><img src="assets/images/cognomics-lab-mark.svg" alt="" width="20" height="20"><a href="https://github.com/cognomicslab">Cognomics Lab @ZJU</a></p>
</div>
<div>
<p class="hs-intro">HemiSpec is a research-software toolkit for converting preprocessed gray-matter maps into bilateral reconstruction-derived hemispheric measures: <strong>ANS</strong> (absolute neuroanatomical specificity) and <strong>RNS</strong> (relative neuroanatomical specificity).</p>
<p class="hs-cta"><a class="hs-btn hs-btn--primary" href="quickstart/">Quick start</a><a class="hs-btn" href="input-preprocessing/">Input &amp; preprocessing</a><a class="hs-more" href="installation/">Installation →</a></p>
</div>
</div>
<div class="hs-shot">
<div class="hs-shot__bar">HemiSpec — ANS/RNS Generation Workbench</div>
<img class="hs-on-light" src="assets/figures/hemispec-gui-light.png" alt="HemiSpec desktop workbench: settings on the left; on the right, the current step above a brain section that is colored in as scans finish" width="1550" height="1000">
<img class="hs-on-dark" loading="lazy" src="assets/figures/hemispec-gui-dark.png" alt="HemiSpec desktop workbench: settings on the left; on the right, the current step above a brain section that is colored in as scans finish" width="1550" height="1000">
</div>
<p class="hs-shot__note">Screenshot staged for demonstration: placeholder paths, a simulated run, and the environment strip shown as ready.</p>
<div class="hs-boundary"><b>Input boundary</b><p>HemiSpec does <strong>not</strong> accept raw T1-weighted MRI directly as DGN input. First convert each T1 image into an MNI152 1.5 mm masked gray-matter map (<code>*_GM_masked.nii.gz</code>) using the documented FSL preprocessing workflow.</p></div>
<h2 class="hs-h2">One run, start to finish</h2>
<figure class="hs-fig hs-video">
<video class="hs-on-light" controls playsinline preload="none" width="1920" height="1080" poster="assets/video/hemispec-demo-en-light.jpg" aria-label="HemiSpec demo video: choose the maps, start the run, reconstruct both directions, get the results"><source src="assets/video/hemispec-demo-en-light.mp4" type="video/mp4"><track kind="captions" src="assets/video/hemispec-demo-en.vtt" srclang="en" label="English"></video>
<video class="hs-on-dark" controls playsinline preload="none" width="1920" height="1080" poster="assets/video/hemispec-demo-en-dark.jpg" aria-label="HemiSpec demo video: choose the maps, start the run, reconstruct both directions, get the results"><source src="assets/video/hemispec-demo-en-dark.mp4" type="video/mp4"><track kind="captions" src="assets/video/hemispec-demo-en.vtt" srclang="en" label="English"></video>
<figcaption>45 seconds of the real interface, with narration and captions. The run is simulated, time is compressed, and no real data were used. The voice is synthetic.</figcaption>
</figure>
<h2 class="hs-h2">End-to-end workflow</h2>
<div class="hs-flow">
<div class="hs-flow__step"><span class="hs-flow__num">01</span><h3>Prepare the input</h3><p>T1w NIfTI → FSL BET, FAST, affine MNI registration, GM threshold and mask → masked GM map.</p></div>
<div class="hs-flow__step"><span class="hs-flow__num">02</span><h3>Reconstruct both directions</h3><p>The packaged bilateral DGN performs left-to-right and right-to-left inference on the same preprocessed gray-matter grid.</p></div>
<div class="hs-flow__step"><span class="hs-flow__num">03</span><h3>Compute ANS and RNS</h3><p>Voxel-wise comparison yields ANS and RNS; both directions merge into bilateral target-hemisphere maps.</p></div>
<div class="hs-flow__step"><span class="hs-flow__num">04</span><h3>Summarize or validate</h3><p>Optionally aggregate with a compatible atlas, run hemisphere-classifier validation, or estimate test–retest reliability.</p></div>
</div>
<h2 class="hs-h2">Asymmetry metrics</h2>
<div class="hs-metrics">
<div class="hs-metrics__cell"><span class="hs-tag">ANS</span><p class="hs-metrics__name">absolute neuroanatomical specificity</p><p class="hs-fx">|Act<sub>i</sub> − Recon<sub>i</sub>|</p></div>
<div class="hs-metrics__cell"><span class="hs-tag">RNS</span><p class="hs-metrics__name">relative neuroanatomical specificity</p><p class="hs-fx">|(Act<sub>i</sub> − Recon<sub>i</sub>) / (Act<sub>i</sub> + Recon<sub>i</sub>)|</p></div>
</div>
<p class="hs-source">Wang et al. 2024, <a href="https://doi.org/10.1016/j.patter.2024.100930">Patterns 5:100930</a></p>
<p class="hs-fine">ANS and RNS are non-negative reconstruction-error-derived quantities, not distances in millimetres, and not direct measurements of neuronal function, causal lateralization, or tissue pathology. The published definitions come from Wang et al. (2024); see <a href="methods/ans-rns-metrics/">ANS and RNS metrics</a> for the exact software interpretation.</p>
<h2 class="hs-h2">The method at a glance</h2>
<div class="hs-method">
<figure class="hs-fig">
<a href="assets/figures/wang2024-patterns-graphical-abstract.jpg"><img src="assets/figures/wang2024-patterns-graphical-abstract.jpg" alt="Graphical abstract of Wang et al. (2024): cross-hemispheric reconstruction with a context encoder and ANS/RNS maps" width="996" height="996" loading="lazy"></a>
<figcaption>Graphical abstract of the cross-hemispheric reconstruction framework. Reproduced without changes from Wang, G. et al. (2024), “Using a deep generation network reveals neuroanatomical specificity in hemispheres,” <em>Patterns</em> 5(4):100930, <a href="https://doi.org/10.1016/j.patter.2024.100930">doi:10.1016/j.patter.2024.100930</a>, under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.</figcaption>
</figure>
<div class="hs-method__side">
<figure class="hs-fig">
<a class="hs-on-light" href="assets/figures/hemispec-study-design.png"><img src="assets/figures/hemispec-study-design.png" alt="Cross-hemispheric reconstruction and ANS/RNS definitions" width="1534" height="424" loading="lazy"></a>
<a class="hs-on-dark" href="assets/figures/hemispec-study-design-dark.png"><img src="assets/figures/hemispec-study-design-dark.png" alt="Cross-hemispheric reconstruction and ANS/RNS definitions" width="1534" height="424" loading="lazy"></a>
<figcaption>Figure: Ma, Q. et al., “Reconstruction-derived hemispheric specificity captures distributed structural information related to handedness” (manuscript in preparation). Conceptual reconstruction framework and ANS/RNS definitions from Wang et al. (2024). HemiSpec starts from FSL-preprocessed GM maps. ANS/RNS are non-negative GM-derived measures, not distances in millimetres.</figcaption>
</figure>
<div class="hs-tablewrap">
<table class="hs-table">
<thead>
<tr><th>Stage</th><th>Input</th><th>Main operation</th><th>Output</th></tr>
</thead>
<tbody>
<tr><td>Preprocessing</td><td>T1-weighted NIfTI</td><td>FSL brain extraction, tissue segmentation, affine MNI registration, GM threshold/mask</td><td><code>*_GM_masked.nii.gz</code></td></tr>
<tr><td>Reconstruction</td><td>Preprocessed GM map</td><td>Left-to-right and right-to-left DGN inference</td><td>Reconstructed target hemispheres</td></tr>
<tr><td>Metric computation</td><td>Actual and reconstructed GM</td><td>ANS/RNS residual metrics</td><td><code>ANS.L</code>, <code>ANS.R</code>, <code>RNS.L</code>, <code>RNS.R</code> maps</td></tr>
<tr><td>Optional summaries</td><td>Voxel maps + compatible atlas</td><td>ROI aggregation</td><td>Long and wide ROI tables</td></tr>
<tr><td>Optional validation</td><td>Maps/ROI features</td><td>Hemisphere classification and/or TRT analysis</td><td>Validation tables and plots</td></tr>
</tbody>
</table>
</div>
</div>
</div>
<h2 class="hs-h2">Original method vs HemiSpec additions</h2>
<div class="hs-versus">
<div class="hs-versus__card"><h3>Original method (Wang et al. 2024)</h3><ul class="hs-list"><li><span>Cross-hemispheric DGN reconstruction framework</span></li><li><span>ANS and RNS definitions</span></li><li><span>Published scientific evidence and terminology</span></li></ul></div>
<div class="hs-versus__card hs-versus__card--added"><h3>Added by HemiSpec</h3><ul class="hs-list hs-list--teal"><li><span>Installable API, CLI, and GUI workflow</span></li><li><span>Model-asset discovery and bilateral map export</span></li><li><span>ROI summaries, validation utilities, documentation, and release tooling</span></li></ul></div>
</div>
<h2 class="hs-h2">Choose your path</h2>
<div class="hs-routes">
<a class="hs-route" href="quickstart/"><h3>Quick start<span aria-hidden="true">→</span></h3><p>Install the source checkout, inspect model readiness, and run the GUI or bilateral CLI.</p></a>
<a class="hs-route" href="methods/"><h3>Methods<span aria-hidden="true">→</span></h3><p>Read the reconstruction framework, metric definitions, and implementation details.</p></a>
<a class="hs-route" href="data-and-models/"><h3>Data and models<span aria-hidden="true">→</span></h3><p>Learn how DGN checkpoints, classifier bundles, and optional ROI atlases are resolved.</p></a>
</div>
<h2 class="hs-h2">How to cite</h2>
<div class="hs-refs">
<p>If you use HemiSpec, cite the original framework and record the software release.</p>
<p class="hs-refs__entry">Wang, G., Jiang, N., Ma, Y., Suo, D., Liu, T., Funahashi, S., &amp; Yan, T. (2024). Using a deep generation network reveals neuroanatomical specificity in hemispheres. <em>Patterns, 5</em>(4), 100930.</p>
<p>Paper DOI: <a class="hs-refs__doi" href="https://doi.org/10.1016/j.patter.2024.100930">10.1016/j.patter.2024.100930</a> · Zenodo record: <a class="hs-refs__doi" href="https://doi.org/10.5281/zenodo.10466961">10.5281/zenodo.10466961</a></p>
<p>For software and downstream citations, see <a href="citation/">Citation</a>.</p>
</div>
<h2 class="hs-h2">Current scope</h2>
<div class="hs-limits">
<div><h3>Supported now</h3><ul class="hs-list hs-list--teal"><li><span>Voxel-wise ANS and RNS maps</span></li><li><span>Optional ROI tables when an atlas on the input grid is available</span></li><li><span>Optional hemisphere-classifier validation with the compatible Glasser atlas and labels</span></li><li><span>Optional test–retest reliability</span></li><li><span>Source checkout installation; the PyPI project is not public yet</span></li></ul></div>
<div><h3>Not in scope</h3><ul class="hs-list hs-list--dash"><li><span>Raw T1-weighted images as direct DGN input</span></li><li><span>Behavioral-phenotype modeling as a built-in command</span></li><li><span>Anatomical interpretation of synthetic quickstart outputs</span></li><li><span>Unpublished study results</span></li></ul></div>
</div>
<div class="hs-limits__note">
<p><strong>Source of truth.</strong> This site documents version <code>0.3.0</code> and the current <code>main</code> checkout. The archived <code>v0.1.0</code> release predates some commands shown here.</p>
<p><strong>Runs.</strong> Use a new or empty output directory for each run. The GUI warns when the output folder is not empty and lets you continue or cancel; continuing may overwrite existing files. In the CLI, <code>hemispec quickstart</code> refuses a non-empty <code>--out-dir</code> unless you pass <code>--force</code>, which deletes and regenerates that directory; <code>hemispec workflow</code> and the single-step commands do not check, so choose a fresh folder yourself.</p>
</div>
<p class="site-credits">HemiSpec · by <strong>阿瞒的脑洞 · A MAN'S BRAINHOLE</strong> · <a href="https://github.com/cognomicslab">Cognomics Lab @ZJU</a> · Source: <a href="https://github.com/cognomicslab/HemiSpec">github.com/cognomicslab/HemiSpec</a> · Documentation built with <a href="https://squidfunk.github.io/mkdocs-material/">Material for MkDocs</a>.</p>
</div>
