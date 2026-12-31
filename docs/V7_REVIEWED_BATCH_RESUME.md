# Reviewed GD17–GD47 resume

`tools/run_v7_reviewed_batch_resume.py` is a read-only planner with a disposable one-stage guest entry. Physical batch mode is disabled. It does not open COM4.

The planner scans stage-specific one-use output and lock paths in order. A missing or partial output is never treated as a fresh stage. For a completed stage, it requires an independently pinned certificate SHA-256 and the full predecessor evidence-chain check before it considers the next stage. A fresh stage also needs a reviewed wrapper, source pins, parent certificate, packaged 256-byte data writer, and empty one-use paths.

The frozen `run_v7_data_stage_entry_core.py` performs the per-stage checks: exact device identity, empty Python RAM, 13 Archive exports, fresh `GDNEXT` and `GDBKnn` screenshots, source-derived writer, one-use claim and marker, `NATIVE 42`, and next `GDNEXT` postflight. `resume_one_guest` invokes that core once and returns `AWAIT_REVIEW`; it never starts the next stage.

Physical certificate hashes include screenshots and times, so the next hash cannot be reviewed and pinned before the current stage runs. An unattended multi-stage writer would have to accept a newly created certificate as its own review. This controller therefore stops after every new completed stage, and any ambiguous writer leaves its one-use evidence for separate read-only reconciliation. GD43–GD47 currently have no packaged 256-byte data writers and yield `UNPACKAGED`.

`python tools/validate_v7_reviewed_batch_resume_fake.py` checks missing wrapper, unreviewed parent, unsupported stage, partial output, absent review pin, bad hash, bad chain, removed claim, removed lock, one-stage guest stop, replay refusal, and disabled physical mode. These are model controls; they do not establish physical USB behavior.

The GD17 entry guest validator also runs one concrete stage through this planner against a disposable flash copy, then stops at `AWAIT_REVIEW`. Its negative controls include a damaged GD17 target block. The physical batch path remains disabled.
