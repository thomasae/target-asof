# Prior art

Searched on 2026-11-16. Summaries are from abstracts, search results and
partial page reads, not full-text review. Read the originals before citing.

## Trial and target success prediction

| Work | What it does | Link |
|---|---|---|
| Human genetic evidence is associated with drug approval (2026) | 26,278 target-disease pairs from ChEMBL and Open Targets, gradient-boosted trees, a 2015 temporal split. Used a 24.03-era release and says time-stamped snapshots were not available to it. Code public. | https://arxiv.org/pdf/2606.14823 |
| Retrospective evaluation with Mendelian randomization and ML (2026) | MR-derived features plus ML to prioritise target-indication pairs. | https://www.medrxiv.org/content/10.64898/2026.02.19.26346536v2.full |
| Clinical Advancement Forecasting, Czech et al. (2024) | Forecasts clinical advancement from Open Targets features temporalised by publication year. Names archived snapshots back to 2016 as a possible extension. | https://www.medrxiv.org/content/10.1101/2024.08.02.24311422v4.full.pdf |
| THBKG (2026) | Temporal biomedical knowledge graph from Open Targets 26.03. Evidence without a dated reference is left out. | https://arxiv.org/pdf/2608.05982 |
| Biological rationales from language models (2026) | LLM-written rationales for target-indication forecasts, with a post-cutoff out-of-time test set. Full text not read (page blocked). | https://pmc.ncbi.nlm.nih.gov/articles/PMC13648418 |
| inClinico Agent and ClinBench (2026) | Commercial system and a prospective benchmark of ongoing trials. | https://www.medrxiv.org/content/10.64898/2026.10.13.26365373v1 |
| AutoCT (2025) | LLM agents build features for trial prediction, with a publication-date filter on retrieval. | https://arxiv.org/pdf/2506.04293 |
| CTO benchmark (2024) | Large set of automatically labelled trial outcomes. | https://arxiv.org/abs/2406.10292 |

## Live benchmark we plan to enter

**CT Open** (2026). Quarterly, time-stamped trial-outcome questions with a
decontamination pipeline. Anyone can submit, with any method. Training set of
7,292 trials. Its baselines do not use genetics or Open Targets. Agentic search
gave mixed results and was expensive. https://arxiv.org/html/2604.16742

Code: https://github.com/ClinicalTrial-OpenChallenge/CT_Open. Deadlines and
question types are summarised in `PLAN.md`. The submission format and the
website address still need to be read from the repository.

## Open Targets' own time-stamping

- Zenodo dataset (2024): first release of dated evidence (from 23.06) with
  yearly scores and a novelty score. https://zenodo.org/records/14514499
- Nature Communications paper: timestamps roughly 28 million pieces of
  evidence and analyses trends. https://www.nature.com/articles/s41467-025-67180-y
- Release notes: 25.09 reports 99% of evidence dated; 26.03 embeds a yearly
  timeseries in the association datasets.
  https://platform-docs.opentargets.org/release-notes

This is the "reconstructed" history in this project. It is built from current
evidence and current methods. Whether it matches what past releases showed is
the question the audit answers. We found no published comparison.

## Open Targets' trial data

Open Targets Mira (2026) is their pipeline for clinical trial evidence. It
produces `clinical_report`, with roughly 290,000 reports by release 26.09, and
maps each trial's drugs and diseases to standard ids. This project uses it for
trial linking instead of parsing ClinicalTrials.gov itself.
https://blog.opentargets.org/introducing-open-targets-mira/

An older Open Targets study (Nature Genetics 2024) found that trials with
genetic support were less likely to stop early. Its dataset is on Hugging Face
as `opentargets/clinical_evidence`.

## Agent tooling

- Open Targets MCP server (community, `opentargets-mcp` on PyPI): 60+ tools
  over the current GraphQL API, including name-to-id search. Use it for
  lookups instead of rebuilding them. https://pypi.org/project/opentargets-mcp/

## Ideas checked and set aside

| Idea | Why set aside |
|---|---|
| PR explainer skill | Published versions from Mastra, Warp and Cursor |
| Agent over pathogen surveillance data (LAPIS) | K-Dense scientific skills include one |
| Nextflow database integration | `nf-sqldb` and `nf-trino` plugins |
| General bioinformatics agent benchmark | BixBench, BioAgent Bench |
