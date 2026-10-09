Continue the TwentyOne bring-up.
1. Read CLAUDE.md and docs/agent/STATE.md only. Do not re-audit.
2. Open docs/agent/PLAN.md at the current phase and do the next [ ] or [c] tasks IN ORDER, checkpointing STATE.md
   before risky steps. Stay inside the current phase. For [c] tasks the code exists: run its check, fix only real failures.
3. After each task run its check, tick it [x] in PLAN.md, commit `T<phase>.<n>: ...`.
4. At phase end run `scripts/verify.sh <phase>`, update STATE.md (set next phase to "waiting for user review"),
   STOP, and report in <= 10 lines. Say "Safe to /clear".
If STATE.md says "waiting for user review", ask whether to proceed instead of starting the next phase.
