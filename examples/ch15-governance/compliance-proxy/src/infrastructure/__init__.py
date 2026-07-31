"""Infrastructure layer — concrete implementations of the domain ports.

The regex engine, the YAML file, the JSONL file and the clock live here. Each
class depends on `domain` (inwards) and on nothing in `adapters` or
`application` (outwards). Every effect it performs — reading the policy file,
appending to the audit log, asking the time — is passed in by the caller, so
the same objects run unchanged under a test with a fake clock and a `tmp_path`.
"""
