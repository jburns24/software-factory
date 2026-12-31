# Prepare a Claude cloud session for the harness: source tests/harness/machine/cloud-session.sh
# It starts Docker, and gives the cluster's nodes the session's outbound proxy to pull images through.
# The session's environment must allow quay.io and pkg-containers.githubusercontent.com.
if ! docker info >/dev/null 2>&1; then
  sudo -E nohup dockerd >/tmp/dockerd.log 2>&1 &
  timeout 30 sh -c 'until docker info >/dev/null 2>&1; do sleep 1; done'
fi
bridge=$(docker network inspect bridge --format '{{ (index .IPAM.Config 0).Gateway }}')
export HARNESS_NODE_PROXY="http://$bridge:3129"
if ! (exec 3<>"/dev/tcp/$bridge/3129") 2>/dev/null; then
  nohup python3 "$(dirname "${BASH_SOURCE[0]}")/proxy_forward.py" "$bridge" 3129 >/tmp/proxy_forward.log 2>&1 &
fi
