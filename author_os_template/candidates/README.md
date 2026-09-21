# Candidates

Candidates are immutable outputs of a bounded operation. They are never authoritative merely because generation succeeded or a score improved.

Each candidate records:
- source revision and input hashes
- approved task/scope
- model/provider/configuration
- changed passages and protected spans
- diagnostics addressed and deliberately not addressed
- verification results
- author disposition

Promotion requires explicit author approval and creates a new revision. Rejected candidates remain available for audit unless the author explicitly archives them.

For AI-written or AI-rewritten prose, register an `ai_writing_request` first. It must be author-authorized, hash-bound to its target and selected context, and declare its allowed and protected changes. Use `register-ai-candidate` to bind the candidate to that request. Even an `accepted` candidate is not automatically copied into a chapter.
