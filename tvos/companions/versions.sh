# Upstream releases the companion patches apply to. Sourced by tvos/build-all.sh.
# A bump is a new tag here plus a regenerated <name>.patch: see tvos/README.md.

COMPOSE_MULTIPLATFORM_URL="https://github.com/JetBrains/compose-multiplatform.git"
COMPOSE_MULTIPLATFORM_TAG="v1.13.0"

COIL_URL="https://github.com/coil-kt/coil.git"
COIL_TAG="3.6.3"
COIL_MODULES=":coil :coil-core :coil-compose :coil-compose-core :coil-network-core :coil-network-ktor3 :coil-network-cache-control"

KOIN_URL="https://github.com/InsertKoinIO/koin.git"
KOIN_TAG="4.2.2"
KOIN_MODULES=":compose:koin-compose :compose:koin-compose-viewmodel"
