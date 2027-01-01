# Portfolio v4 · audit revision 2

The earlier audit remains in [v1](../v1/artifact.json). Its CI input matches commit `3a5cb33`. Commits `f5657f3` and `86d065f` added concurrency and a timeout. Before this revision the live audit passed 82 of 83 checks, with only `portfolio-source-hashes` failing.

Revision 2 preserves all four input checks and adds the new outputs to the integrity tests and Makefile. The audit passed 83 of 83 checks. The non-portfolio outputs, work-package results, scientific boundary and model gate were compared before and after the change. They are unchanged. The model gate stays on HOLD. No experiment or model evaluation was run.

Run `python3 scripts/audit_portfolio.py --check` to verify the current tree and `make verify` to check the recorded outputs. The environment summary intentionally omits machine details.
