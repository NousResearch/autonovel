# Diagnostic operation receipts

Every registered diagnostic should have:

- a unique operation ID;
- lane and purpose;
- target path and target SHA-256;
- context-manifest path and SHA-256;
- provider and model identifiers;
- parameters recorded without secrets;
- explicit completion evidence: verifier, non-empty checks, and observed results;
- output report path and SHA-256;
- approval reference, usually null until the author decides;
- status such as `completed` and diagnostic status such as `proposed`.

Use:

```text
python author_os.py run-diagnostic PROJECT \
  --id diag-001 \
  --lane editorial \
  --target chapters/ch01/scene-01.md \
  --report diagnostics/diag-001.md \
  --provider provider-name \
  --model model-name \
  --parameters-json '{}'
```

The command registers an externally-produced report. It does not apply a revision, promote canon, or overwrite an existing report. Validation must pass before the operation is considered usable.
