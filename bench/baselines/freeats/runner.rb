# frozen_string_literal: true

# Runs FreeATS's CV parser (https://github.com/freeats/freeats) and prints JSON.
#
#   ruby bench/baselines/freeats/runner.rb a.pdf          # one JSON object
#   ruby bench/baselines/freeats/runner.rb a.pdf b.pdf    # JSONL
#   ruby bench/baselines/freeats/runner.rb --serve        # used by the adapter
#
# Needs the gems installed by setup.sh (vendor/bundle) and the FreeATS sources it fetched
# (vendor/freeats). It runs the app's real flow, Candidates::UpdateFromCV#call, which FreeATS
# runs when a recruiter uploads a CV (Candidates::UploadFile with cv: true):
#
#   CVParser::Parser.parse_pdf(file)                 -> plain text, link-annotation URLs, mailto: emails
#   CVParser::Content.extract_from_text(text, country_code: candidate.location&.country_code)
#   UpdateFromCV#update_contacts                     -> phone/email/link filtering + normalization
#   Candidates::Change(params: {phones:, emails:, links:})   (stubbed: records the params)
#
# Each result is
#   {"status": "success" | "unsupported_file_format" | "parse_failed" | "contacts_not_updated",
#    "contacts": {"phones": [...], "emails": [...], "links": [...]},  # what lands on the profile, in order
#    "parsed":   {"urls": [...], "emails": [...]},                    # CVParser::Parser.parse_pdf (sans text)
#    "content":  {"phones": [...], "emails": [...], "urls": [...]},   # CVParser::Content.extract_from_text
#    "text_chars": <length of the PDF plain text>}
# In --serve mode, one path per stdin line in, one line out: {"ok": true, "result": {...}} or
# {"ok": false, "error": "..."}.

HERE = __dir__
VENDOR = File.join(HERE, "vendor", "freeats")
ENV["BUNDLE_GEMFILE"] = File.join(HERE, "Gemfile")
# setup.sh keeps bundler's local config (path: vendor/bundle) inside the gitignored vendor/.
ENV["BUNDLE_APP_CONFIG"] = File.join(HERE, "vendor", ".bundle")

require "bundler/setup"
require "json"
require "logger"
require "active_support"
require "active_support/all" # a Rails app loads every core extension
require "addressable/uri"
require "public_suffix"
require "phonelib"
require "pdf/reader"
require "hashie"
require "dry/initializer"
require "dry/monads"
require "dry/types"

# Rails' default config.time_zone ("UTC"; FreeATS's config/application.rb leaves it unset).
# update_contacts stamps links with Time.zone.now.
Time.zone_default = Time.find_zone!("UTC")

require_relative "stubs"

# FreeATS's own code, verbatim, in dependency order.
%w[
  app/lib/log.rb
  lib/types.rb
  app/lib/normalizer.rb
  app/models/concerns/email_regexp.rb
  app/lib/account_link.rb
  app/models/candidate_phone.rb
  app/models/candidate_email_address.rb
  app/models/candidate_link.rb
  app/lib/cv_parser/parser.rb
  app/lib/cv_parser/content.rb
  app/operations/application_operation.rb
  app/operations/candidates/update_from_cv.rb
].each { |rel| require File.join(VENDOR, rel) }

# Observation only: record what parse_pdf and extract returned, without changing them.
module FreeATSTrace
  class << self
    attr_accessor :parsed, :content
  end

  def parse_pdf(file)
    super.tap { |result| FreeATSTrace.parsed = result.value! if result.success? }
  end

  def extract(text_to_parse, country_code:)
    super.tap { |data| FreeATSTrace.content = data }
  end
end
Candidates::UpdateFromCV.prepend(FreeATSTrace)

def parse(path)
  FreeATSTrace.parsed = FreeATSTrace.content = nil
  Candidates::Change.last_params = nil
  File.open(path, "rb") do |io|
    cv_file = ActionDispatch::Http::UploadedFile.new(
      { filename: File.basename(path), type: "application/pdf", tempfile: io }
    )
    result = Candidates::UpdateFromCV.new(cv_file:, candidate: Candidate.new).call
    status = result.success? ? "success" : Array(result.failure).first.to_s
    params = (result.success? && Candidates::Change.last_params) || {}
    parsed = FreeATSTrace.parsed || {}
    content = FreeATSTrace.content
    {
      status:,
      contacts: {
        phones: Array(params[:phones]).map { _1[:phone] },
        emails: Array(params[:emails]).map { _1[:address] },
        links: Array(params[:links]).map { _1[:url] }
      },
      parsed: { urls: parsed[:urls] || [], emails: parsed[:emails] || [] },
      content: {
        phones: content&.phones || [],
        emails: (content&.emails || []).map { _1[:address] },
        urls: content&.urls || []
      },
      text_chars: parsed[:plain_text]&.length
    }
  end
end

def error_text(exc)
  "#{exc.class}: #{exc.message}\n#{(exc.backtrace || []).first(8).join("\n")}"
end

def main(argv)
  # stdout carries only JSON; anything a library prints goes to stderr.
  out = $stdout
  out.sync = true
  $stdout = $stderr
  if argv.first == "--serve"
    $stdin.each_line do |line|
      path = line.strip
      next if path.empty?

      reply =
        begin
          { ok: true, result: parse(path) }
        rescue StandardError, ScriptError, SystemStackError => e
          { ok: false, error: error_text(e) }
        end
      out.puts(JSON.generate(reply))
    end
    return 0
  end
  if argv.empty? || %w[-h --help].include?(argv.first)
    warn "usage: runner.rb <file.pdf> [...] | runner.rb --serve"
    return argv.empty? ? 2 : 0
  end
  failed = 0
  argv.each do |path|
    result = parse(path)
    out.puts(argv.size == 1 ? JSON.pretty_generate(result) : JSON.generate(result))
  rescue StandardError, ScriptError, SystemStackError => e
    failed += 1
    out.puts(JSON.generate({ path:, error: error_text(e) }))
  end
  failed.zero? ? 0 : 1
end

exit(main(ARGV)) if $PROGRAM_NAME == __FILE__
