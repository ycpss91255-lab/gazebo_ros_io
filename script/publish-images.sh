#!/usr/bin/env bash
set -euo pipefail

tag=${1:-}
[[ -z $tag || $tag =~ ^v[A-Za-z0-9_.-]{0,127}$ ]]
[[ $GZ_IMAGE =~ :[^:@/]+@sha256:[0-9a-f]{64}$ ]]
repository=ycpss91255-lab/gazebo_ros_io
image=ghcr.io/$repository
version=${tag:-test}
layer=$image:$version
sidecar=$image-sidecar:$version
labels=(
    "org.opencontainers.image.source=https://github.com/$repository"
    "org.opencontainers.image.revision=${GITHUB_SHA:?}"
    "org.opencontainers.image.version=$version"
)
SIM_IMAGE=$GZ_IMAGE bash layer/build.sh "$layer" "${labels[@]}" \
    "org.opencontainers.image.base.name=$GZ_IMAGE" \
    "org.opencontainers.image.base.digest=${GZ_IMAGE##*@}"
args=()
for label in "${labels[@]}"; do
    args+=(--label "$label")
done
docker build --load -t "$sidecar" "${args[@]}" sidecar
[[ -n $tag ]] || exit 0

push_image() {
    local digest
    digest=$(docker push "$1" | tee /dev/stderr | sed -nE 's/^[^ ]+: digest: ([^ ]+) size: [0-9]+$/\1/p') || return 1
    if [[ ! $digest =~ ^sha256:[0-9a-f]{64}$ ]]; then
        echo "Missing or invalid push digest for $1" >&2
        return 1
    fi
    printf '%s@%s' "$1" "$digest"
}

runtime_ref=$(push_image "$layer")
sidecar_ref=$(push_image "$sidecar")
notes=$(mktemp)
trap 'rm -f "$notes"' EXIT
gh release view "$tag" --json body --jq .body > "$notes"
sed -i '/^## Gazebo images (linux\/amd64)$/,/^Gazebo base /d' "$notes"
{
    printf '\n## Gazebo images (linux/amd64)\n\n'
    printf 'Simulator with GZ_IO plugin `%s`\n\n' "$runtime_ref"
    printf 'Jazzy sidecar `%s`\n\n' "$sidecar_ref"
    printf 'Gazebo base `%s`\n' "$GZ_IMAGE"
} >> "$notes"
gh release edit "$tag" --notes-file "$notes"
