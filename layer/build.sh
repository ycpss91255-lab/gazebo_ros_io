#!/usr/bin/env bash
set -euo pipefail
if [[ ! ${SIM_IMAGE:-} =~ ^[a-z0-9][a-z0-9._:/-]*@sha256:[a-f0-9]{64}$ ]]; then
    echo "Set SIM_IMAGE to a full name@sha256:<64 hex digits> reference" >&2
    exit 1
fi
if ! id=$(docker image inspect --format '{{.Id}}' "$SIM_IMAGE"); then
    echo "SIM_IMAGE is not available locally: $SIM_IMAGE" >&2
    exit 1
fi
[[ $id =~ ^sha256:[a-f0-9]{64}$ ]]
if ! docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$SIM_IMAGE" |
    grep -F -e "@${SIM_IMAGE##*@}" >/dev/null; then
    echo "SIM_IMAGE digest mismatch: $SIM_IMAGE" >&2
    exit 1
fi
output=${1:-localhost/gazebo-ros-io:layer}
context=$(dirname "$0")
build=(docker build --pull=false -t "$output")
if (( $# < 2 )); then
    build+=(--label owner=gazebo_ros_io-4)
fi
for label in "${@:2}"; do
    build+=(--label "$label")
done
if [[ -n ${BUILDX_BUILDER:-} && $BUILDX_BUILDER != default ]]; then
    layout=$(mktemp -d)
    trap 'rm -rf "$layout"' EXIT
    docker save "$SIM_IMAGE" | tar -xC "$layout"
    sed 's/^FROM .*/FROM sim/' "$context/Dockerfile" |
        "${build[@]}" --load --build-context "sim=oci-layout://$layout" -f - "$context"
else
    tag="${id#sha256:}-$(cat /proc/sys/kernel/random/uuid)"
    base="localhost/gazebo-ros-io:$tag"
    docker tag "$id" "$base"
    trap 'docker image rm "$base" >/dev/null' EXIT
    "${build[@]}" --build-arg SIM_IMAGE="$tag" "$context"
    [[ $(docker image inspect --format '{{.Id}}' "$base") == "$id" ]]
fi
layers=$(docker image inspect --format '{{json .RootFS.Layers}}' "$id")
actual=$(docker image inspect --format '{{json .RootFS.Layers}}' "$output" | jq -ce '.[:-1]')
if [[ $actual != "$layers" ]]; then
    echo "Layer image does not match SIM_IMAGE base layers" >&2
    exit 1
fi
