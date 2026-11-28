#!/usr/bin/env bash
# Launcher for the gogsbread/ResumeParser baseline (built by setup.sh).
#
#   bash bench/baselines/gate_resumeparser/run.sh resume.pdf [more.docx ...]   # JSONL, one line per file
#   bash bench/baselines/gate_resumeparser/run.sh --serve                      # persistent worker (adapter)
#   bash bench/baselines/gate_resumeparser/run.sh --cli in.pdf out.json        # upstream main(), untouched
#
# Everything runs from vendor/ResumeParser/ResumeTransducer on the upstream's documented
# classpath ('bin/*:../GATEFiles/lib/*:../GATEFiles/bin/gate.jar:lib/*', same order).
# The --add-opens flags are the only thing needed to run this 2015 GATE 8.0 build on
# Java 9+: GATE loads its .gapp with XStream 1.4.7, which reflects into java.base.
# --cli writes "<in minus extension>.html|.txt" beside its input (for .txt it overwrites
# the input), so only pass it a scratch copy.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$HERE/vendor/ResumeParser/ResumeTransducer"
BUILD="$HERE/vendor/build"
JAVA="${GATE_RESUMEPARSER_JAVA:-${JAVA_HOME:+$JAVA_HOME/bin/java}}"
JAVA="${JAVA:-java}"

JVM_FLAGS=(
  --add-opens=java.base/java.lang=ALL-UNNAMED
  --add-opens=java.base/java.lang.reflect=ALL-UNNAMED
  --add-opens=java.base/java.util=ALL-UNNAMED
  --add-opens=java.base/java.util.concurrent=ALL-UNNAMED
  --add-opens=java.base/java.util.regex=ALL-UNNAMED
  --add-opens=java.base/java.text=ALL-UNNAMED
  --add-opens=java.base/java.io=ALL-UNNAMED
  --add-opens=java.base/java.net=ALL-UNNAMED
  --add-opens=java.desktop/java.awt.font=ALL-UNNAMED
  -Djava.awt.headless=true
  -Dfile.encoding=UTF-8
)
UPSTREAM_CP='bin/*:../GATEFiles/lib/*:../GATEFiles/bin/gate.jar:lib/*'

cd "$APP"
if [ "${1:-}" = "--cli" ]; then
  shift
  exec "$JAVA" "${JVM_FLAGS[@]}" -cp "$UPSTREAM_CP" code4goal.antony.resumeparser.ResumeParserProgram "$@"
fi
exec "$JAVA" "${JVM_FLAGS[@]}" -cp "$BUILD:$UPSTREAM_CP" GateResumeParserWorker "$@"
