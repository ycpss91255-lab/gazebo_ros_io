#!/usr/bin/env bash
IT_RENDERER=${IT_RENDERER-software}
case "$IT_RENDERER" in
    software) renderer_prefix='llvmpipe (' ;;
    d3d12) renderer_prefix='D3D12 (' ;;
    *) echo "IT_RENDERER must be software or d3d12" >&2; exit 1 ;;
esac

check_renderer() {
    awk -v prefix="$renderer_prefix" '
        /(^|[[:space:]])GL_RENDERER[[:space:]]*=/ {
            sub(/^.*GL_RENDERER[[:space:]]*=[[:space:]]*/, "")
            print "Gazebo GL_RENDERER = " $0
            found = 1
            if (index($0, prefix) != 1 || tolower($0) ~ /microsoft basic render driver/) mismatch = 1
        }
        END {
            if (!found || mismatch) {
                print "WARP excluded. Expected Ogre2 GL_RENDERER starting with " prefix > "/dev/stderr"
                exit 1
            }
        }
    '
}

check_sim_renderer() {
    local sim=$1 sim_home
    sim_home=$(docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$sim" | sed -n 's/^HOME=//p')
    docker cp "$sim:${sim_home:?Missing simulator HOME}/.gz/rendering/ogre2.log" - | tar -xO | check_renderer
}
