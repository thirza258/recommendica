# ADR 0002 — Evidence-first, deterministic research agents

**Status:** Accepted

## Context

The platform must produce useful research synthesis without fabricating scientific claims. An
LLM-only pipeline cannot guarantee that every statement has a source, and provider keys may be
absent.

## Decision

Research agents are deterministic extractors over stored project passages. Every finding,
limitation and gap carries a document/page/excerpt reference and character offsets. Claims are
matched to passages lexically and labelled supported/partial/unsupported. Optional LLM polish is
disabled by default; when enabled, its sentences are re-checked against passages and unsupported
sentences are stored as unsupported.

## Consequences

- Results are reproducible, auditable and work without an LLM key.
- Extraction is less fluent than a generative answer; the UI presents structured evidence rather
  than pretending to be a chat oracle.
- The optional LLM path must not bypass claim checking.
- A future semantic/LLM synthesis layer can improve fluency while keeping the same evidence model.