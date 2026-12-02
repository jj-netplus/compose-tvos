#!/usr/bin/env bash
#
# Builds every part of the tvOS fork into one local Maven repository, unsigned:
#
#   core             this repository, the modules scripts/publish_set.py derives from the ledger
#   plugin           tvos/gradle-plugin, the ch.netplus.tv.compose-tvos settings plugin
#   compose-plugin   JetBrains/compose-multiplatform: the Compose Gradle plugin
#   resources        JetBrains/compose-multiplatform: components-resources for tvOS
#   coil             coil-kt/coil with tvOS targets
#   koin             InsertKoinIO/koin: koin-compose and koin-compose-viewmodel with tvOS targets
#
# The last four are upstream tags (tvos/companions/versions.sh) plus one patch each
# (tvos/companions/<name>.patch), cloned into --work.
#
# Usage:
#   tvos/build-all.sh --repo <dir> --ledger <json> [--only <part>[,<part>...]]
#                     [--work <dir>] [-- <Gradle arguments for the core build>]
#
# The repository this fills is the one a consumer project is tested against, and the one
# scripts/central_bundle.py signs and packages. Nothing here signs or uploads.
# Requires JAVA_HOME to point at a JDK 21. The parts run one after the other: the core
# build alone needs most of a 16 GB machine.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
TVOS_DIR="$ROOT_DIR/tvos"
ALL_PARTS=(core plugin compose-plugin resources coil koin)

REPO=""
LEDGER="${TVOS_LEDGER:-}"
WORK="$ROOT_DIR/build/tvos-companions"
ONLY=""
CORE_ARGS=()
while [ $# -gt 0 ]; do
    case "$1" in
        --repo) REPO="$2"; shift 2 ;;
        --ledger) LEDGER="$2"; shift 2 ;;
        --work) WORK="$2"; shift 2 ;;
        --only) ONLY="$2"; shift 2 ;;
        --) shift; CORE_ARGS=("$@"); break ;;
        -h|--help) sed -n '3,23p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "build-all.sh: unknown argument: $1" >&2; exit 2 ;;
    esac
done
[ -n "$REPO" ] || { echo "build-all.sh: --repo is required" >&2; exit 2; }
mkdir -p "$REPO" "$WORK"
REPO="$(cd "$REPO" && pwd)"
WORK="$(cd "$WORK" && pwd)"

if [ -z "${JAVA_HOME:-}" ] || ! "$JAVA_HOME/bin/java" -version 2>&1 | grep -q 'version "21'; then
    echo "build-all.sh: JAVA_HOME must point at a JDK 21" >&2; exit 1
fi
export ANDROIDX_JDK21="$JAVA_HOME"
# An AGP pin exported by another checkout's environment would be read by the core build.
unset EXPECTED_AGP_VERSION

# shellcheck source=companions/versions.sh
. "$TVOS_DIR/companions/versions.sh"

PARTS=("${ALL_PARTS[@]}")
if [ -n "$ONLY" ]; then
    IFS=',' read -r -a PARTS <<< "$ONLY"
    for part in "${PARTS[@]}"; do
        case " ${ALL_PARTS[*]} " in
            *" $part "*) ;;
            *) echo "build-all.sh: unknown part: $part (${ALL_PARTS[*]})" >&2; exit 2 ;;
        esac
    done
fi
wants() { case " ${PARTS[*]} " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }

GRADLE=(--no-daemon --no-configuration-cache --console=plain
        --init-script "$TVOS_DIR/no-sign.gradle" "-Dmaven.repo.local=$REPO")

# Prints the three publish tasks (umbrella and both tvOS targets) of each given project.
tvos_publications() {
    local project publication
    for project in "$@"; do
        for publication in KotlinMultiplatform TvosArm64 TvosSimulatorArm64; do
            echo "$project:publish${publication}PublicationToMavenLocal"
        done
    done
}

# Leaves <work>/<name> as the upstream tag with the fork's patch applied.
checkout_companion() {
    local name="$1" url="$2" tag="$3" dir="$WORK/$1"
    if [ ! -d "$dir/.git" ]; then
        git clone --quiet --depth 1 --branch "$tag" "$url" "$dir"
    fi
    git -C "$dir" fetch --quiet --depth 1 origin "refs/tags/$tag:refs/tags/$tag"
    git -C "$dir" checkout --quiet --force "$tag"
    git -C "$dir" clean --quiet -fd
    git -C "$dir" apply --whitespace=nowarn "$TVOS_DIR/companions/$name.patch"
}

step() { echo; echo "=== $1 ==="; }

if wants core; then
    step "core"
    [ -n "$LEDGER" ] || { echo "build-all.sh: --ledger is required for the core" >&2; exit 2; }
    bash "$ROOT_DIR/scripts/publish-tvos-fork.sh" --ledger "$LEDGER" --repo "$REPO" \
        -- --console=plain --no-daemon ${CORE_ARGS[@]+"${CORE_ARGS[@]}"}
fi

if wants plugin; then
    step "settings plugin"
    (cd "$TVOS_DIR/gradle-plugin" && ./gradlew -q publishToMavenLocal "${GRADLE[@]}")
fi

if wants compose-plugin || wants resources; then
    checkout_companion compose-multiplatform "$COMPOSE_MULTIPLATFORM_URL" "$COMPOSE_MULTIPLATFORM_TAG"
fi

if wants compose-plugin; then
    step "Compose Gradle plugin"
    (cd "$WORK/compose-multiplatform/gradle-plugins" && ./gradlew -q :compose:publishToMavenLocal \
        "${GRADLE[@]}" -Ppublication.groupId=ch.netplus.tv.compose \
        "-Dorg.gradle.jvmargs=-Xmx2g -XX:MaxMetaspaceSize=1g")
fi

if wants resources; then
    step "Compose Resources"
    # shellcheck disable=SC2046
    (cd "$WORK/compose-multiplatform/components" && ./gradlew $(tvos_publications :resources:library) \
        "${GRADLE[@]}" --max-workers=4 -Ppublication.groupId=ch.netplus.tv.compose.components \
        "-Dorg.gradle.jvmargs=-Xmx4g -Dfile.encoding=UTF-8 -Dkotlin.daemon.jvm.options=-Xmx3g")
fi

if wants coil; then
    step "Coil"
    checkout_companion coil "$COIL_URL" "$COIL_TAG"
    # shellcheck disable=SC2046
    (cd "$WORK/coil" && ./gradlew $(tvos_publications $COIL_MODULES) \
        "${GRADLE[@]}" --max-workers=4 -PRELEASE_SIGNING_ENABLED=false \
        "-Dorg.gradle.jvmargs=-Xmx5g -XX:MaxMetaspaceSize=1g -Dfile.encoding=UTF-8" \
        -Pkotlin.daemon.jvmargs=-Xmx3g)
fi

if wants koin; then
    step "Koin"
    checkout_companion koin "$KOIN_URL" "$KOIN_TAG"
    # shellcheck disable=SC2046
    (cd "$WORK/koin/projects" && ./gradlew $(tvos_publications $KOIN_MODULES) \
        "${GRADLE[@]}" --max-workers=3 \
        "-Dorg.gradle.jvmargs=-Xmx4g -Dfile.encoding=UTF-8 -Dkotlin.daemon.jvm.options=-Xmx2g")
fi

echo
echo "Built into $REPO: ${PARTS[*]}"
echo "Check what a release would upload: python3 scripts/central_bundle.py --repo $REPO --check-only"
