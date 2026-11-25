#!/bin/sh
# Downloads for the next steps. Run from the project root in a normal terminal:
#
#     sh scripts/download_extras.sh features    # for scripts/ingest_extras.py (sections 5c, 5d)
#     sh scripts/download_extras.sh audit       # three archived releases for the audit (M2, M3)
#
# Sizes have not been checked. Look at the folder in a browser first; the
# address is printed by: .venv/bin/target-asof urls <release> --dataset <dataset>
set -eu
BASE=rsync.ebi.ac.uk::pub/databases/opentargets/platform
get() {  # get <remote path below the platform root> <local folder>
    mkdir -p "$2"
    rsync -rpltvz --delete "$BASE/$1/" "$2/"
}
case "${1:-}" in
features)
    get 26.09/output/disease data/26.09/disease
    get 26.09/output/association_by_datasource_direct data/26.09/association_by_datasource_direct
    ;;
audit)
    for release in 21.11 23.12 24.09; do
        get "$release/output/etl/parquet/associationByDatatypeDirect" "data/$release/association_by_datatype_direct"
    done
    ;;
*)
    echo "usage: sh scripts/download_extras.sh features|audit" >&2
    exit 2
    ;;
esac
