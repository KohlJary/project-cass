# Trial: chat-on-loop comparison criteria (pre-run attack)
Source: scratchpad/chat_compare_criteria.md. Verdict on the criteria as written: untested; several gates unmeasurable.
Findings (cited in the report returned to caller):
1. Gate 3 / "25k budget": fit_to_budget and token_budget=25000 are session-prompt only (agent_loop/assemble.py:196, spec.py:267). conversation.py never calls them. Chat prompt is system_prompt from chat_turn, same in both arms. Gate is unmeasurable for chat; never_cut sections cannot be cut by construction (assemble.py:56).
2. Gate 7: loop files per model call, old path files per turn (conversation.py comment); "totals match the tap" differs by design.
3. Gate 9: HA cap 2 (config.py:102); loop steps = cap+1 (conversation.py steps), tool_iterations = model_calls-1, so comparable, but cap hit -> HA_TOOL_CAP_REPLY (main_sdk.py:955), which is a non-empty reply passing gate 1.
4. AppDriver makes users "Robin"/"Benchmark Admin" (drivers.py:223-240), websocket only; no Babelr/relay/HA/Discord driver; "Kohl's record in the copy" is not what it does.
5. Folding is gated on DESK.is_open and FOLD_CHANNELS (fold.py:182); with no session open in the harness, the loop's fold branch (chat_turn.py ~255) never runs in paired arms.
6. The TestClient boots the full app with scheduler (drivers.py:196-201): autonomous sessions/dreams on the copy can fire mid-run in either arm.
Open falsifiers: see report.
