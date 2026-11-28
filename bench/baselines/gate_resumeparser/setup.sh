#!/usr/bin/env bash
# Sets up the gogsbread/ResumeParser baseline (GATE 8.0 / ANNIE + Apache Tika, Java):
#   bench/baselines/gate_resumeparser/vendor/ResumeParser   (gitignored) upstream at the pinned commit
#   bench/baselines/gate_resumeparser/vendor/build          (gitignored) our compiled worker class
#
#   bash bench/baselines/gate_resumeparser/setup.sh
#   bash bench/baselines/gate_resumeparser/run.sh resume.pdf          # JSONL, see run.sh
#
# Requires: git, a JDK 9+ (java + javac; verified with OpenJDK 21). No Maven/Ant/Gradle:
# upstream commits its prebuilt jar (ResumeTransducer/bin/ResumeTransducer.jar) and every
# dependency jar (GATE 8.0 build 4825, Tika 1.5/1.7, json-simple), and its README runs
# those directly. Override the JVM with GATE_RESUMEPARSER_JAVA=/path/to/java.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDOR="$HERE/vendor"
REPO="$VENDOR/ResumeParser"
BUILD="$VENDOR/build"
URL="https://github.com/gogsbread/ResumeParser.git"
COMMIT="3f225133c2c658a988fbecbd03f8e779cae2843c"   # 2022-05-25, HEAD of master

JAVA="${GATE_RESUMEPARSER_JAVA:-${JAVA_HOME:+$JAVA_HOME/bin/java}}"
JAVA="${JAVA:-java}"
JAVAC="$(dirname "$(command -v "$JAVA")")/javac"
[ -x "$JAVAC" ] || JAVAC="javac"

command -v git >/dev/null 2>&1 || { echo "error: git is required" >&2; exit 1; }
command -v "$JAVA" >/dev/null 2>&1 || { echo "error: java (9+) is required" >&2; exit 1; }
command -v "$JAVAC" >/dev/null 2>&1 || { echo "error: javac (JDK 9+) is required" >&2; exit 1; }
JV="$("$JAVA" -version 2>&1 | sed -nE 's/.*version "([0-9]+).*/\1/p' | head -1)"
if [ -z "$JV" ] || [ "$JV" -lt 9 ]; then
  echo "error: need Java 9+ (run.sh passes --add-opens); found: $("$JAVA" -version 2>&1 | head -1)" >&2
  exit 1
fi
echo "==> java: $("$JAVA" -version 2>&1 | head -1)"

mkdir -p "$VENDOR"
if [ ! -d "$REPO/.git" ]; then
  echo "==> cloning $URL (about 140 MB: GATE, Tika and gazetteers are committed)"
  git clone --quiet "$URL" "$REPO"
fi
if [ "$(git -C "$REPO" rev-parse HEAD)" != "$COMMIT" ]; then
  git -C "$REPO" cat-file -e "$COMMIT^{commit}" 2>/dev/null || git -C "$REPO" fetch --quiet origin
  git -C "$REPO" -c advice.detachedHead=false checkout --quiet "$COMMIT"
fi
if [ -n "$(git -C "$REPO" status --porcelain --untracked-files=no)" ]; then
  echo "error: $REPO has local modifications; the baseline must run upstream unmodified:" >&2
  git -C "$REPO" status --short --untracked-files=no >&2
  exit 1
fi
echo "==> upstream at $(git -C "$REPO" rev-parse --short HEAD) (clean)"

echo "==> compiling the persistent worker against the upstream jars"
mkdir -p "$BUILD"
(cd "$REPO/ResumeTransducer" && "$JAVAC" -nowarn -encoding UTF-8 -d "$BUILD" \
  -cp 'bin/*:../GATEFiles/lib/*:../GATEFiles/bin/gate.jar:lib/*' \
  "$HERE/GateResumeParserWorker.java") 2>&1 | grep -v -E '^Note: ' || true
[ -f "$BUILD/GateResumeParserWorker.class" ] || { echo "error: worker did not compile" >&2; exit 1; }

echo "==> smoke test: upstream's own sample (ResumeTransducer/UnitTests/AntonyDeepakThomas.pdf)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/cli" "$TMP/worker"
cp "$REPO/ResumeTransducer/UnitTests/AntonyDeepakThomas.pdf" "$TMP/cli/"
cp "$REPO/ResumeTransducer/UnitTests/AntonyDeepakThomas.pdf" "$TMP/worker/"
GATE_RESUMEPARSER_JAVA="$JAVA" bash "$HERE/run.sh" --cli "$TMP/cli/AntonyDeepakThomas.pdf" "$TMP/cli.json" >/dev/null 2>&1 || true
GATE_RESUMEPARSER_JAVA="$JAVA" bash "$HERE/run.sh" "$TMP/worker/AntonyDeepakThomas.pdf" >"$TMP/worker.jsonl" 2>/dev/null
"$(command -v python3 || echo python)" -I - "$TMP/cli.json" "$TMP/worker.jsonl" <<'EOF'
import json, sys
cli = json.load(open(sys.argv[1]))
reply = json.loads(open(sys.argv[2]).readline())
assert reply.get("ok"), reply.get("error")
data = reply["result"]["data"]
b = data["basics"]
name = " ".join(b["name"].get(k, "") for k in ("firstName", "middleName", "surname"))
orgs = sorted(w["organization"] for w in data.get("work_experience", []) if "organization" in w)
assert name == "Antony Deepak Thomas", name
assert b["email"] == ["antonydeepak@gmail.com"], b["email"]
assert "JPMorgan Chase" in orgs and "Toyota Motor" in orgs, orgs
# Byte-identical on the verified JDK (OpenJDK 21). Another JVM may break upstream's
# identity-hash-dependent ties differently (README, "Persistent worker"), so only report it.
same = "identical to" if data == cli else "NOTE: tie-broken fields differ from"
print(f"ok: {name} | {b['email'][0]} | {len(data['work_experience'])} work_experience items | "
      f"orgs {orgs} | {same} upstream CLI output")
EOF
echo "==> done. Runner: bash $HERE/run.sh <file.pdf|file.docx|file.txt> [...]"
