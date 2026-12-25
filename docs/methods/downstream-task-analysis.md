# Downstream task analysis

HemiSpec treats reconstruction-derived ANS/RNS maps as intermediate representations that can be used in downstream analyses of hemispheric structure and behavioral phenotypes. The method page is framed around this broader downstream-task layer rather than a single phenotype.

<figure markdown="span" class="hs-wide">
  ![HemiSpec downstream task workflow overview](../assets/figures/hemispec-study-design.png){ .hs-on-light width="100%" }
  ![HemiSpec downstream task workflow overview](../assets/figures/hemispec-study-design-dark.png){ .hs-on-dark width="100%" loading=lazy }
  <figcaption>High-level HemiSpec workflow from reconstruction-derived hemispheric specificity maps to downstream task analyses. Result-specific figures and tables remain gated until manuscript release.</figcaption>
</figure>

## Downstream question

Can reconstruction-derived hemispheric specificity features capture structure-behavior information beyond conventional gray-matter-volume asymmetry indices or other direct left-right comparison baselines?

## Downstream analysis scope

HemiSpec implements reconstruction, ANS/RNS map and ROI export, hemisphere classification, and TRT validation. Behavioral-phenotype modeling, baseline comparisons, and task-related feature localization require user-supplied analysis code; they are not built-in workflows. The following list describes the broader research scope, not a list of implemented commands.

- Reconstruction plausibility of generated contralateral maps.
- Preservation of individual-specific information.
- Test-retest reliability of ANS/RNS maps.
- Hemisphere identity classification from ROI-level ANS/RNS features.
- Behavioral phenotype tasks, benchmarked against conventional GMV asymmetry-index or other direct left-right comparison baselines.
- Feature localization and overlap between hemisphere-identity and task-related profiles.

## Public result boundary

Until the manuscript or preprint is public, this page frames downstream tasks as methodological test cases. Detailed result comparisons, model-performance claims, exact tables, and manuscript-specific figures must remain outside the public documentation until the related work is publicly available.
