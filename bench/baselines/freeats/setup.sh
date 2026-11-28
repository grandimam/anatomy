#!/usr/bin/env bash
# Builds the FreeATS CV-parser baseline:
#   vendor/freeats/    (gitignored) sparse checkout of freeats/freeats at a pinned commit: only the
#                      files runner.rb loads (CVParser, UpdateFromCV, the helpers they call)
#   vendor/bundle/     (gitignored) gems from Gemfile/Gemfile.lock (FreeATS's lockfile versions)
#   vendor/.bundle/    (gitignored) bundler's local config (path: vendor/bundle)
#
#   bash bench/baselines/freeats/setup.sh
#   ruby bench/baselines/freeats/runner.rb resume.pdf
#
# Requires: git, ruby >= 3.2 with bundler (FreeATS itself pins Ruby 3.3.14; 3.2.2 verified here).
# Idempotent; ends with a smoke test on FreeATS's own test fixture cv_with_links.pdf.
set -euo pipefail

REPO_URL="https://github.com/freeats/freeats.git"
# Pinned: "fix: upgrade Ruby to 3.3.14 for the case conversion and Regexp fixes (#354)",
# 2026-11-20 (HEAD of main as of 2026-11-28).
COMMIT="4b4e696cd00cc05d19d39a0682724e9780c23656"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDOR="$HERE/vendor"
SRC="$VENDOR/freeats"
FILES=(
  app/lib/cv_parser/parser.rb
  app/lib/cv_parser/content.rb
  app/operations/candidates/update_from_cv.rb
  app/operations/application_operation.rb
  app/lib/account_link.rb
  app/lib/normalizer.rb
  app/lib/log.rb
  app/models/concerns/email_regexp.rb
  app/models/candidate_phone.rb
  app/models/candidate_email_address.rb
  app/models/candidate_link.rb
  lib/types.rb
  Gemfile.lock
  LICENSE
  test/fixtures/files/cv_with_links.pdf
)

need() { command -v "$1" >/dev/null 2>&1 || { echo "error: '$1' is required" >&2; exit 1; }; }
need git
need ruby
need bundle
ruby -e 'exit(Gem::Version.new(RUBY_VERSION) >= Gem::Version.new("3.2") ? 0 : 1)' \
  || { echo "error: ruby >= 3.2 required (found $(ruby -v))" >&2; exit 1; }

# 1. Sparse, blob-less checkout of exactly the files we load, at the pinned commit.
mkdir -p "$VENDOR"
if [ ! -d "$SRC/.git" ]; then
  echo "==> cloning $REPO_URL (sparse)"
  git clone --quiet --filter=blob:none --no-checkout "$REPO_URL" "$SRC"
fi
git -C "$SRC" sparse-checkout set --no-cone "${FILES[@]/#//}"
if ! git -C "$SRC" cat-file -e "$COMMIT^{commit}" 2>/dev/null; then
  git -C "$SRC" fetch --quiet origin
fi
git -C "$SRC" -c advice.detachedHead=false checkout --quiet --detach "$COMMIT"
echo "==> FreeATS at $(git -C "$SRC" rev-parse HEAD)"
if ! git -C "$SRC" diff --quiet HEAD -- "${FILES[@]}"; then
  echo "error: $SRC has local modifications; refusing to continue" >&2
  exit 1
fi
for f in "${FILES[@]}"; do
  [ -f "$SRC/$f" ] || { echo "error: $SRC/$f missing after checkout" >&2; exit 1; }
done

# 2. Gems into vendor/bundle. BUNDLE_APP_CONFIG keeps the `--local` config file inside vendor/
#    (gitignored) instead of creating bench/baselines/freeats/.bundle/.
echo "==> installing gems (versions from FreeATS's Gemfile.lock)"
cd "$HERE"
export BUNDLE_GEMFILE="$HERE/Gemfile"
export BUNDLE_APP_CONFIG="$VENDOR/.bundle"
bundle config set --local path vendor/bundle >/dev/null
bundle install --quiet

# 3. Every gem we resolved must be at the exact version FreeATS's lockfile has.
ruby - "$HERE/Gemfile.lock" "$SRC/Gemfile.lock" <<'EOF'
specs = lambda do |path|
  File.read(path)[/^GEM\n.*?\n\n/m].scan(/^    (\S+) \(([^)]+)\)$/).to_h
end
ours, upstream = specs.(ARGV[0]), specs.(ARGV[1])
bad = ours.filter_map do |name, ver|
  if !upstream.key?(name) then "#{name} #{ver} (not in FreeATS's Gemfile.lock)"
  elsif upstream[name] != ver then "#{name} #{ver} (FreeATS has #{upstream[name]})"
  end
end
abort("error: gem versions differ from FreeATS:\n  #{bad.join("\n  ")}") unless bad.empty?
puts "ok: #{ours.size} gems, all at FreeATS's lockfile versions"
EOF

# 4. Smoke test on the PDF fixture FreeATS's own UpdateFromCV tests use.
echo "==> smoke test"
ruby "$HERE/runner.rb" "$SRC/test/fixtures/files/cv_with_links.pdf" 2>/dev/null | ruby -rjson -e '
  r = JSON.parse($stdin.read)
  c = r["contacts"]
  abort("smoke test failed: #{r}") unless r["status"] == "success" && (c["emails"] + c["links"]).any?
  puts "ok: status=#{r["status"]} phones=#{c["phones"]} emails=#{c["emails"]} links=#{c["links"].first(3)}..."'
echo "==> done. Runner: ruby $HERE/runner.rb <file.pdf> [...]"
