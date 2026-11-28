# frozen_string_literal: true

# Stand-ins for the Rails / FreeATS application objects that the vendored FreeATS code
# references but that cannot be loaded outside a Rails app with a database. Each one is
# either inert (logging, ActiveRecord class macros) or a plain data holder. None of them
# makes a parsing decision. Every class and method that decides what is extracted is
# FreeATS's own code, loaded verbatim from vendor/freeats by runner.rb. README.md lists
# these stubs with the reason for each.

# --- 1. ATS::Logger -----------------------------------------------------------------------
# The real one (app/lib/ats/logger.rb) wraps dry-logger and Sentry and needs Rails.env and
# Rails.root. The vendored code only logs: Log.tagged(...) { |log| log.warn(...) } for an
# unusual link annotation or a malformed PDF. Messages go to stderr when FREEATS_DEBUG is
# set, and are dropped otherwise. app/lib/log.rb (`Log = ATS::Logger.new(level: ...)`) is
# loaded verbatim on top of this stub.
module ATS
  class Logger
    attr_reader :where

    def initialize(level: nil, where: nil, template: nil, stream: nil) # rubocop:disable Lint/UnusedMethodArgument
      @where = where
    end

    def tagged(new_where)
      old_where = @where
      @where = new_where
      yield self
    ensure
      @where = old_where
    end

    %i[debug info warn error fatal unknown].each do |level|
      define_method(level) do |message = nil, **payload|
        $stderr.puts("[#{level}] [#{@where}] #{message.inspect} #{payload.inspect}") if ENV["FREEATS_DEBUG"]
      end
    end

    def external_log(message = nil, **payload)
      warn(message, **payload)
    end
  end
end

# --- 2. ApplicationRecord -----------------------------------------------------------------
# candidate_phone.rb, candidate_email_address.rb and candidate_link.rb are loaded verbatim,
# so CandidatePhone.valid_phone?/.normalize, CandidateEmailAddress.valid_email? and
# CandidateLink.valid_link? are FreeATS's own code. Their class bodies also declare
# multi-tenancy, associations, enums, validations and callbacks, which only matter for
# database records. Those macros are no-ops here.
class ApplicationRecord
  class << self
    attr_accessor :inheritance_column

    %i[acts_as_tenant belongs_to has_many has_one enum validates validate
       before_validation before_save after_save].each do |macro|
      define_method(macro) { |*_args, **_kwargs, &_block| nil }
    end
  end
end

# --- 3. ActionDispatch::Http::UploadedFile ----------------------------------------------
# The Rails upload object. Candidates::UpdateFromCV declares
# `option :cv_file, Types::Instance(ActionDispatch::Http::UploadedFile)` and reads
# #original_filename (the ".pdf" check) and #tempfile (handed to PDF::Reader). Same
# constructor hash as Rails (the FreeATS tests build it the same way).
module ActionDispatch
  module Http
    class UploadedFile
      attr_reader :tempfile, :original_filename, :content_type

      def initialize(hash)
        @tempfile = hash[:tempfile]
        @original_filename = hash[:filename]
        @content_type = hash[:type]
      end
    end
  end
end

# --- 4. Candidate / Account ------------------------------------------------------------------
# A candidate with no location and no contacts yet, which is what UpdateFromCV sees when a
# recruiter uploads a CV to a new profile. So `candidate.location&.country_code` is nil
# (no default region for phones), and there are no existing phones, emails or links to
# merge with. Account is only the type of the optional actor_account (we pass nil).
class Account
  def member = nil
end

class Candidate
  Errors = Struct.new(:full_messages)

  attr_reader :id, :location, :candidate_phones, :candidate_email_addresses, :candidate_links, :errors

  def initialize
    @id = nil
    @location = nil
    @candidate_phones = []
    @candidate_email_addresses = []
    @candidate_links = []
    @errors = Errors.new([])
  end
end

# --- 5. Candidates::Change ----------------------------------------------------------------
# The real operation (app/operations/candidates/change.rb) writes the contacts to the
# database. This stub records the params UpdateFromCV hands it, which is the list of phones,
# emails and links that end up on the candidate's profile. It first applies the same
# de-duplication as Change#prepare_params (change.rb lines 119-142). For a new candidate
# that is a no-op, because UpdateFromCV has already normalized and de-duplicated
# everything. It returns Success(candidate), as Change#call does when the records save.
module Candidates
  class Change
    include Dry::Monads[:result]

    class << self
      attr_accessor :last_params
    end

    def initialize(candidate:, params:, actor_account: nil, namespace: nil) # rubocop:disable Lint/UnusedMethodArgument
      @candidate = candidate
      @params = params
    end

    def call
      if @params[:emails].present?
        @params[:emails].uniq! { _1[:address].downcase }
      end
      if @params[:phones].present?
        @params[:phones].uniq! do |phone_record|
          CandidatePhone.normalize(phone_record[:phone], @candidate.location&.country_code || "RU")
        end
      end
      if @params[:links].present?
        @params[:links].uniq! { AccountLink.new(_1[:url]).normalize }
      end
      self.class.last_params = @params
      Success(@candidate)
    end
  end
end
