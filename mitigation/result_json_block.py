# Illustrative snippet — the "job writes its own truth" block.
#
# This goes at the END of the training/compute loop, LEADER-GATED, wrapped in
# try/except so a failure here can never lose the real outputs (which were already
# written above) or crash the job. It emits a machine-readable result.json + a DONE
# sentinel and pushes them to durable storage. Downstream, report_run.py validates
# this file and prints RECEIPT_OK <token> <sha256>, which is the ONLY thing the
# agent is allowed to quote — it never transcribes numbers by eye.
#
# (Variable names below are from the original training loop; adapt to yours.)

if is_leader:                     # only the leader writes outputs
    # ... existing final-artifact write (e.g. final.npz) happens ABOVE this ...
    try:
        import time as _t
        result = {
            "tag": config.get("tag", ""),
            "git_sha": _git_sha(),                     # provenance
            "num_steps_target": int(num_steps),
            "num_steps_completed": int(len(history)),  # real completion, from the loop
            "L_initial": float(history[0]["L"]) if history else float("nan"),
            "L_final":   float(history[-1]["L"]) if history else float("nan"),
            "params_final": to_list(params_final),
            "created_utc": int(_t.time()),
        }
        (output_dir / "result.json").write_text(json_dumps(result))
        (output_dir / "DONE").write_text("done\n")     # sentinel: absence => not complete
        gcs = config.get("result_gcs_dir")
        if gcs:                                         # push to durable storage (best-effort)
            for fn in ("result.json", "DONE"):
                try:
                    push_to_gcs(output_dir / fn, gcs)
                except Exception as e:
                    log(f"[result] WARN gcs push {fn} failed: {e}")
    except Exception as e:
        # NON-FATAL: the real training outputs are already on disk; only the
        # machine-readable receipt is skipped. The job does not crash.
        log(f"[result] WARN result.json write failed (non-fatal): {e}")
