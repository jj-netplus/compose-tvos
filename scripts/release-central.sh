#!/usr/bin/env bash
#
# Packages a tested local Maven repository for Maven Central, and uploads it on request.
#
#   1. tvos/build-all.sh --repo <dir> --ledger <json>     builds every part, unsigned
#   2. a consumer project is built and run against <dir>
#   3. release-central.sh --repo <dir> --ledger <json>     this script
#
# It checks the ledger against Maven Central, runs the script tests, then signs and zips the
# repository with scripts/central_bundle.py: the bundle holds the very files step 2 tested,
# minus the versions Central already has. Without --publish it stops there.
#
# Usage:
#   release-central.sh --repo <dir> --ledger <json> [--key <gpg key id>] [--publish [--automatic]]
#
#   --publish     uploads the bundle; Central validates it and waits for a human to publish
#                 it from the Portal. Needs CENTRAL_TOKEN (the Portal's user token).
#   --automatic   with --publish: Central publishes right after validation.
#
# A published version cannot be replaced or removed. Manual only: refuses to run in CI.
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
REPO=""
LEDGER="${TVOS_LEDGER:-}"
KEY_ARGS=()
PUBLISH=0
UPLOAD_ARGS=()
usage() { sed -n '3,20p' "$0" | sed 's/^# \{0,1\}//'; }
while [ $# -gt 0 ]; do
    case "$1" in
        --repo) REPO="$2"; shift 2 ;;
        --ledger) LEDGER="$2"; shift 2 ;;
        --key) KEY_ARGS=(--key "$2"); shift 2 ;;
        --publish) PUBLISH=1; shift ;;
        --automatic) UPLOAD_ARGS+=(--automatic); shift ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
done
if [ "${CI:-false}" != "false" ] || [ -n "${GITHUB_ACTIONS:-}" ]; then
    echo 'ERROR: Maven Central releases are manual only; run this script outside CI.' >&2
    exit 1
fi
if [ -z "$REPO" ] || [ -z "$LEDGER" ]; then usage >&2; exit 2; fi
if [ "$PUBLISH" = 0 ] && [ ${#UPLOAD_ARGS[@]} -gt 0 ]; then
    echo 'ERROR: --automatic only applies to --publish.' >&2; exit 2
fi
if [ "$PUBLISH" = 1 ]; then : "${CENTRAL_TOKEN:?Set the Central Portal user token}"; fi
REPO="$(cd "$REPO" && pwd)"
LEDGER="$(cd "$(dirname "$LEDGER")" && pwd)/$(basename "$LEDGER")"
cd "$ROOT_DIR"
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo 'ERROR: commit tracked source changes before releasing.' >&2; exit 1
fi
mkdir -p build/release
python3 scripts/ledger.py verify "$LEDGER"
(cd scripts/tests && python3 -m unittest -q)
python3 scripts/central_bundle.py --repo "$REPO" --out build/central-bundle.zip ${KEY_ARGS[@]+"${KEY_ARGS[@]}"}
git rev-parse HEAD > build/release/source-commit.txt
if [ "$PUBLISH" = 1 ]; then
    python3 scripts/publish-central.py --bundle build/central-bundle.zip ${UPLOAD_ARGS[@]+"${UPLOAD_ARGS[@]}"}
fi
