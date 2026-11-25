# Data notes

What we know about the Open Targets files, and how we know it. Nothing here
has been checked against a real download yet. Update this file during M1.

## Confirmed from Open Targets documentation (2026-11-16)

- Download root: `https://ftp.ebi.ac.uk/pub/databases/opentargets/platform/`
  and `rsync.ebi.ac.uk::pub/databases/opentargets/platform/`.
- Release 25.03 onward: `<release>/output/<dataset>`, snake_case names,
  parquet only.
- Up to 24.09: `<release>/output/etl/parquet/<camelCaseDataset>`, for example
  `24.09/output/etl/parquet/associationByOverallDirect`. A community post
  shows the same pattern for `23.12/.../associationByDatatypeDirect`.
- Each dataset is a folder of part files.
- From 26.03 the association datasets carry an embedded `timeseries` field
  with yearly scores, evidence counts and novelty.
- The yearly values are computed from accumulated dated evidence (Zenodo
  record 14514499 and the Nature Communications paper).

Source: https://platform-docs.opentargets.org/data-access/datasets and
https://platform-docs.opentargets.org/release-notes

## Clinical reports (trials), from the Open Targets docs and API schema

- `clinical_report` exists from 26.03. For ClinicalTrials.gov (via AACT) one
  report is one trial, identified by one NCT id. Drugs and diseases are
  extracted by an LLM from the trial record and mapped to ChEMBL and EFO ids.
- Reports also come from drug labels, regulators and curated databases. Those
  have no NCT id and are skipped here.
- API fields include: `id`, `source`, `origin`, `type` (INDICATION or SAFETY),
  `url`, `trialStartDate`, `clinicalStage`, `trialPhase`, `trialOverallStatus`,
  `trialWhyStopped`, `trialStopReasonCategories`, `trialPrimaryPurpose`,
  `qualityControls`, `drugs` (items with `drugFromSource` and a drug),
  `diseases` (items with `diseaseFromSource` and a disease).
- Harmonised stages: Preclinical, IND, Early Phase I, Phase I, Phase I/II,
  Phase II, Phase II/III, Phase III, Preapproval, Phase IV, Approval,
  Withdrawal, Unknown.
- Reports that fail quality checks stay in the dataset with a flag in
  `qualityControls`. We do not filter on it yet.

Sources: https://platform-docs.opentargets.org/drug/clinical-report and the
GraphQL schema at https://api.platform.opentargets.org/api/v4/graphql/schema

## From a third-party mirror, not yet checked first-hand

Columns of `association_by_datatype_direct` in release 26.06
(https://bedrock.bio/datasets/open_targets/tables/association_by_datatype_direct/):

| Column | Type |
|---|---|
| diseaseId | text |
| targetId | text |
| aggregationType | text, here `datatypeId` |
| aggregationValue | text, the datatype |
| associationScore | double |
| evidenceCount | bigint |
| timeseries | list of {year, associationScore, novelty, yearlyEvidenceCount} |
| currentNovelty | double |

## By data source and disease ontology, confirmed on the 26.09 files (2026-11-24)

From the printout of `scripts/ingest_extras.py --release 26.09`:

- `association_by_datasource_direct` (14 files) has columns `diseaseId`,
  `targetId`, `aggregationType`, `aggregationValue`, `associationScore`,
  `evidenceCount`, `timeseries`, `currentNovelty`. The data source name is
  in `aggregationValue`, and the yearly `timeseries` is present.
- Genetic data sources found: `gwas_credible_sets`, `gene_burden`, `eva`,
  `genomics_england`, `gene2phenotype`, `uniprot_literature`,
  `uniprot_variants`, `orphanet`, `clingen`. `ot_genetics_portal` (the
  older name for GWAS evidence) does not occur in 26.09.
- Other sources in the table, not loaded: `impc`, `europepmc`,
  `expression_atlas`, `clinical_precedence`, `cancer_gene_census`,
  `crispr_screen`, `reactome`, `intogen`, `eva_somatic`, `crispr`,
  `cancer_biomarkers`.
- `disease` (1 file, 45,896 rows) has `id`, `code`, `name`, `description`,
  `dbXRefs`, `parents`, `children`, `ancestors`, `descendants`,
  `therapeuticAreas`, `ontology`, synonym and obsolete-term columns. 64,021
  (disease, direct parent) pairs.

## Assumed, to verify in M1 and M2

| Assumption | Where it matters | How to check |
|---|---|---|
| Older by-datatype tables have `targetId, diseaseId, datatypeId, score, evidenceCount` | `schema.py` | Print `df.columns` for one 23.12 part file. An unknown schema fails loudly. |
| The etl layout holds from 21.02 through 23.09 | `releases.py` | Browse two of those releases |
| Releases before 21.02 are JSON dumps with another layout | `releases.py` refuses them | Browse 20.x and 19.x |
| A timeseries entry holds the cumulative score for that year | `store.py` as-of queries | Inspect one well-known pair |
| Whether years without change are listed or skipped | None: the query takes the latest entry at or before the year | Inspect |
| Datatype names (`genetic_association`, `literature`, `known_drug`, `somatic_mutation`, `affected_pathway`, `rna_expression`, `animal_model`) are stable across releases | `--datatype` filter, audit grouping | `SELECT DISTINCT datatype` per release |
| A release named YY.MM was public by the end of that month | `releases.available_date` | Compare with release announcement dates |
| Disease ids are stable across releases | Audit joins | Count ids in an old release missing from the newest |
| The `clinical_report` parquet uses the API's field names, with drug and disease ids as `drugId` / `diseaseId` inside the list items (a nested `{drug: {id}}` is also accepted) | `trials.normalize_reports` | Print one row of a part file |
| The NCT id can be read from `id` or `url` | `trials.normalize_reports` | Same |
| `drug_mechanism_of_action` has list columns `chemblIds` and `targets` | `trials.normalize_moa` | Print `df.columns` |
| `trialStartDate` is an ISO date string | `trials.features` | Same |

## Conventions chosen here

- **Safe year.** For an as-of date, reconstructed entries are used only up to
  the previous calendar year (the same year only on 31 December). An entry for
  year Y may contain evidence from late in Y.
- **Availability date.** Last day of the release's month. Late on purpose.
- **Present means score above zero.** Used by the audit.
- **Direct associations only** for now. Indirect ones propagate evidence
  through the disease ontology, which itself changes between releases.

## Known hazards

- Ontology drift: a disease id can be split, merged or retired. Some
  "only archived" pairs in the audit will be re-mapped ids, not lost evidence.
- Target id changes between Ensembl versions.
- Score formulas changed over the years. Never compare raw scores across
  releases.
