# Protocol Deviation Record

This document records any and all deviations from the frozen study protocol after the official freeze tag `protocol-v1.0-main` has been signed.

Every deviation entry must record:
1. **Deviation ID**: Stable numeric identifier (e.g., DEV-001).
2. **Date**: Timestamp when the deviation was agreed.
3. **Phase**: Impacted study phase (e.g., Generation, Evaluation, Analysis).
4. **Context**: Technical scenario or failure prompting the modification.
5. **Mitigation**: Specific adjustments made to scripts, commands, or data processing.
6. **Scientific Impact**: Logical reasoning showing that this change is neutral or why it remains bounded and exploratory.

---

## State at Protocol Freeze
The following deviation has been recorded and approved before the final protocol freeze:

### DEV-001: Omission of Temperature Parameter for Next-Generation Models
- **Status**: SUPERSEDED by ADR 009 (2026-07-23, pre-freeze)
- **Date**: 2026-07-20
- **Phase**: Generation
- **Context**: Next-generation model endpoints (`gpt-5.5`, `claude-sonnet-5`, and `gemini-3.5-flash`) strictly deprecate, restrict, or prohibit customized temperature arguments, raising `400 Bad Request` or `Invalid Request` errors on values like `0.2`.
- **Mitigation**: Updated our `adapters.py` generation wrapper to dynamically omit the `temperature` parameter when dialing these specific endpoints, defaulting to their native configurations instead.
- **Scientific Impact**: Completely neutral, scientifically sound, and in direct compliance with our pre-registered rule in Section 20 of the research plan: *"When a provider does not support the parameter: omit it; do not approximate it..."*. No model has received special tuning or approximation.
- **Supersession note (2026-07-23)**: A review showed the per-endpoint omission list covered all four study models (including `kimi-k3` and `gemini-3.6-flash`, which were not named here), so the `temperature = 0.2` parameter was effectively never sent to any study endpoint. Before the protocol freeze the study lead amended Section 20 of the research plan (ADR 009): no sampling parameters are sent to any provider, the parameter and its conditional omission logic were removed from `adapters.py` entirely, and the effective configuration (`provider-default`) is recorded per run in `outcome.json`.

---

## Post-Freeze Deviations

### DEV-002: Correction of Stale m3 Entry in models.lock.yaml
- **Status**: APPROVED by study lead (2026-07-24)
- **Date**: 2026-07-24
- **Phase**: Documentation / Protocol artifacts
- **Context**: `experiment/config/models.lock.yaml` (frozen 2026-07-20) listed m3 as `gemini-3.5-flash` with SDK `google-generativeai 0.3.0`. All execution evidence shows the main study used `gemini-3.6-flash` through the `google-genai` SDK: `PROVIDER_MAPPING` in `generation/adapters.py` (m3 -> `gemini-3.6-flash`), the B15 changelog entry (the pilot's stale 3.5 mapping was itself a recorded bug), and the `GoogleAdapter` implementation (`from google import genai`). The lock file was stale documentation, not the executed configuration.
- **Mitigation**: Corrected the m3 `model_id` to `gemini-3.6-flash` and the `sdk` field to `google-genai` in `models.lock.yaml`, with an inline comment referencing this deviation. The paper's model disclosure (Study Design) reports `gemini-3.6-flash`.
- **Scientific Impact**: Neutral for the data: no generation or evaluation behavior changes; the correction aligns the protocol record with the configuration that actually produced the frozen raw outputs. The mismatch itself is disclosed here rather than silently rewritten.

### DEV-003: Revised Statistical Analysis Plan and Detector Validation Protocol
- **Status**: APPROVED by study lead (2026-07-24)
- **Date**: 2026-07-24
- **Phase**: Analysis
- **Context**: An internal scientific review (2026-07-24) found the pre-registered analysis insufficient: (1) the RQ2 context effect on functional success was claimed "significant" without any statistical test; (2) the RQ1 "no effect" conclusion accepted the null hypothesis from non-significant tests without equivalence testing, confidence intervals, or effect sizes; (3) the paired Wilcoxon test paired independent repetitions by their arbitrary `(service, repetition)` index, making the inference dependent on repetition labeling; (4) the frozen 12-run audit sample had never been labeled, leaving the custom smell detector unvalidated.
- **Mitigation**: The analysis pipeline (`analysis/stats.py`, `analysis/analyse.py`, `analysis/audit_agreement.py`) now implements: a stratified permutation test (condition labels permuted within service strata, 10,000 permutations, seed 20260724) replacing the paired Wilcoxon; stratified bootstrap 95%/90% CIs for the mean prevalence delta; Cliff's delta effect sizes; a TOST-style equivalence check with margin delta = 0.10 ASP (chosen by the study lead: larger than a single smell flip on typical applicable-smell denominators of 13-15); Holm-Bonferroni correction across the four provider-level tests per research question; Fisher's exact tests, Wilson CIs, and Newcombe risk-difference CIs for functional success; a pooled Cochran-Mantel-Haenszel test stratified by (provider, service); Mann-Whitney U tests with rank-biserial effect sizes for the smell-vs-functional-success relationship; and detector-vs-manual agreement statistics (percent agreement, Cohen's kappa) over the audit sample. Audit labels were produced by an AI assistant from the Dockerfile text and frozen catalog definitions only (without consulting detector verdicts), stored with provenance in `experiment/results/audit/audit-labels.csv`, and require study-lead ratification before submission.
- **Scientific Impact**: No raw data, generations, detector rules, or outcome classifications are altered; the deviation only strengthens the inferential layer over the already-frozen dataset and adds a validation measurement. All revised procedures are deterministic (fixed seeds) and generated tables/macros remain fully traceable to `runs.parquet`. Interpretations in the paper are updated to match the corrected statistics, including weaker per-provider claims where the previous prose overstated significance.

### DEV-004: Backfill of S13-S15 Entries in the Smell Catalog File
- **Status**: PROPOSED - awaiting study-lead approval
- **Date**: 2026-07-24
- **Phase**: Documentation / Protocol artifacts
- **Context**: `experiment/config/smells.yaml` defined only `S01`-`S12`, although the frozen catalog comprises fifteen smells: `S13`-`S15` were implemented in `smells/detectors.py` before the study, recorded in `CHANGELOG.md`, described in the paper (Section 3.4), listed in the canonical `SMELL_IDS` constant, and evaluated in every study run. The catalog file was therefore incomplete documentation of the executed protocol, not the executed protocol itself. Note: `smells.yaml` was never individually checksummed by the freeze tooling (`freeze.py` locks `services.yaml`, `toolchain.lock.json`, manifests, prompts, `deviations.md`, and the `src`/`tests`/`harness` trees); the enforceable freeze of the smell rules is the detector source code, which is unchanged.
- **Mitigation**: Added `S13`, `S14`, and `S15` entries to `smells.yaml` following the existing schema, transcribing the frozen detector semantics verbatim (heavyweight-base name/tag rules, HEALTHCHECK last-wins semantics, non-zero numeric UID with named-user and UID-0 exclusions). An inline comment marks the backfill and references this deviation.
- **Scientific Impact**: Neutral: no detection rule, applicability mask, or data value changes; the catalog file now matches the rules that produced the frozen dataset. The manual audit (DEV-003) labeled S13-S15 against these same definitions.
