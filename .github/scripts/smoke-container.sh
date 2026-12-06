#!/usr/bin/env bash
set -euo pipefail

image=${1:?usage: smoke-container.sh IMAGE}
volume=$(docker volume create)
container=
cleanup() {
  if [[ -n "$container" ]]; then
    docker rm -f "$container" >/dev/null
  fi
  docker volume rm "$volume" >/dev/null
}
trap cleanup EXIT

start() {
  container=$(docker run --detach --read-only --cap-drop ALL \
    --security-opt no-new-privileges --publish 127.0.0.1::8000 \
    --mount "type=volume,source=$volume,target=/data" "$image")
  base="http://$(docker port "$container" 8000/tcp)"
  curl -fsS --retry 15 --retry-all-errors --retry-delay 1 "$base/api/health" |
    python3 -c 'import json,sys; r=json.load(sys.stdin); assert r["mode"] == "container" and r["status"] == "healthy"'
}

start
docker exec "$container" python -c 'import os,shutil; assert os.getuid() == 10001; assert not any(shutil.which(tool) for tool in ("pacman", "yay", "paru", "pkexec"))'
asset=$(curl -fsS "$base/" | python3 -c 'import re,sys; print(re.search(r"src=\"(/assets/[^\"]+\.js)\"", sys.stdin.read())[1])')
curl -fsS "$base$asset" -o /dev/null
for path in packages/widget/install packages/widget/remove updates/apply; do
  test "$(curl -sS -X POST -o /dev/null -w '%{http_code}' "$base/api/$path")" = 403
done
for path in packages/installed updates/check; do
  test "$(curl -sS -o /dev/null -w '%{http_code}' "$base/api/$path")" = 403
done
docker exec "$container" python -c 'import sqlite3,time; db=sqlite3.connect("/data/archstore.db"); db.execute("insert into search_cache values (?,?,?,?)", ("persist", "aur", "[{\"name\":\"persistent-widget\"}]", time.time())); db.commit()'
docker rm -f "$container" >/dev/null
container=
start
curl -fsS "$base/api/packages/search?q=persist&source=aur" |
  python3 -c 'import json,sys; assert json.load(sys.stdin)["results"][0]["name"] == "persistent-widget"'
echo "Container health, frontend assets, host restrictions, and SQLite persistence passed."
