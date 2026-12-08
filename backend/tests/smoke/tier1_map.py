"""
Tier 1 map: which smoke tests cover which lever (benchmark epic #65).

`scripts/tier1_status.py` reads this to build docs/tier1-status.md, and
`tests/test_tier1_map.py` (fast suite) fails when the map falls out of step:

- every lever in features.LEVERS must have an entry here, even if it has no
  smoke test yet (then `tests` is empty and the page flags it UNCOVERED);
- no entry may name a lever that doesn't exist;
- every test path here must exist;
- every smoke test (each top-level `test_*` function or `Test*` class in
  tests/smoke/test_*.py) must be listed under a lever or under SPINE.

So a new lever, or a new smoke test, fails CI until it is classified here.

Entries are pytest node-id prefixes relative to backend/. Lever entries must
name single tests ("tests/smoke/test_x.py::test_y" or
"tests/smoke/test_x.py::TestClass::test_y"), so a test added to a file a lever
uses is unclassified until someone lists it. SPINE entries may name a whole
file ("tests/smoke/test_x.py"): a test added to such a file is counted as
spine automatically, which is the one place the guard is loose.
Parametrized cases match their base name.

`depth` says how much of the subsystem the listed tests exercise:

- "runs":    the subsystem's own work runs against the fake LLM (with the lever
             on, or invoked by hand the way its trigger would) and the test
             checks the result.
- "partial": some of the subsystem runs, but the part the lever starts (a loop,
             a connection, a boot path) does not. The note says which.
- "gate":    the tests reach the subsystem's entry point (or only check the
             lever gates it), but its work doesn't run: it is faked, or it
             returns early on the test setup. The note says which.
- "none":    no smoke test. `tests` must be empty.

Tests that only assert a subsystem stays OFF under CASS_PROFILE=test don't
count as coverage. Fast-suite unit tests don't either (Tier 1 is the smoke
batteries); notes mention them where they exist.
"""

CYCLES = "tests/smoke/test_autonomous_cycles.py"
HEARTBEAT_BOOT = "tests/smoke/test_heartbeat_boot.py"
LEVER_WIRING = "tests/smoke/test_lever_wiring.py::TestLeverWiring"
FALLBACK = "tests/smoke/test_heartbeat_fallback.py"
CUTOVER_BOOT = "tests/smoke/test_heartbeat_cutover_boot.py"
JOURNAL = "tests/smoke/test_journal_pipeline.py"
AGENT_LOOP = "tests/smoke/test_agent_loop_session.py"
CHAT_ENTRY = "tests/smoke/test_chat_entry_points.py"

LEVER_COVERAGE = {
    # --- Synkratos scheduler and its system jobs ---
    "scheduler": {
        "depth": "partial",
        "tests": [f"{HEARTBEAT_BOOT}::test_migrated_jobs_run_on_heartbeat_not_synkratos"],
        "note": "Checks which jobs register on Synkratos at boot; the scheduler loop itself is never started (the jobs are run by hand, listed under their own levers).",
    },
    "job_github_metrics": {
        "depth": "runs",
        "tests": [f"{CYCLES}::test_job_github_metrics"],
        "note": "GitHub API is faked.",
    },
    "job_idle_summarization": {
        "depth": "runs",
        "tests": [f"{CYCLES}::test_job_idle_summarization"],
        "note": "",
    },
    "job_place_days": {
        "depth": "runs",
        "tests": ["tests/smoke/test_place_days_job.py::test_place_days_job_runs_one_cycle"],
        "note": "one cycle: a house channel's day becomes her line, read by her lately block",
    },
    "job_daily_journal": {
        "depth": "runs",
        "tests": [f"{CYCLES}::test_job_daily_journal_writes_dream",
                  f"{CYCLES}::test_job_daily_journal_writes_journal",
                  f"{JOURNAL}::test_nightly_journal_reaches_admin_page_and_search",
                  f"{JOURNAL}::test_generate_route_uses_the_same_generator"],
        "note": "",
    },
    "job_goal_refinement": {
        "depth": "partial",
        "tests": [f"{CYCLES}::test_job_goal_refinement",
                  f"{HEARTBEAT_BOOT}::test_a_heartbeat_run_is_logged"],
        "note": "Runs on empty input: no goals need refinement, so the job completes without refining anything.",
    },
    "job_autonomous_research": {
        "depth": "gate",
        "tests": [f"{CYCLES}::test_job_autonomous_research"],
        "note": "The handler returns at the supervised-mode check (scheduler/handlers.py autonomous_research_handler); no research runs.",
    },
    "research_session_requests": {
        "depth": "none",
        "tests": [],
        "note": "The autonomous_research job runs in smoke with this lever off; the request queue path is not run.",
    },

    # --- Thymos / Grimoire / goals ---
    "thymos": {
        "depth": "partial",
        "tests": [f"{CUTOVER_BOOT}::test_thymos_tick_and_day_phase_check_run_on_heartbeat"],
        "note": "One tick runs, driven by Heartbeat (heartbeat lever on), and moves the needs; Thymos's own tick loop (lever off) never runs in smoke.",
    },
    "grimoire_timer_spells": {
        "depth": "runs",
        "tests": [f"{CYCLES}::test_timer_spells_loaded",
                  f"{CYCLES}::test_timer_spell_rss_monitor",
                  f"{CYCLES}::test_research_synthesis_still_runs_by_hand",
                  f"{CYCLES}::test_timer_spell_art_study",
                  f"{CYCLES}::test_timer_spell_goal_executor"],
        "note": "Each spell is cast once by hand (what its timer would do); the on_tick trigger is not run. The spells run, but most of the actions they call run on empty input (see rss, research, art_study).",
    },
    "grimoire_need_spells": {
        "depth": "partial",
        "tests": [f"{CYCLES}::test_need_spell_social_care_outreach",
                  f"{CYCLES}::test_need_spell_social_care_reaches_out",
                  f"{CYCLES}::test_need_spell_novelty_care_wonderland"],
        "note": "Two of the need spells (social_care, novelty_care) are cast by hand; the threshold trigger and the other need spells are not run.",
    },
    "goal_orchestrator": {
        "depth": "none",
        "tests": [],
        "note": "Only the lever-off path is exercised: the goal_executor spell test sets up a bare orchestrator by hand; needs-to-goals and LLM goal planning never run. Fast-suite: tests/test_goal_orchestrator.py.",
    },

    # --- Day phases / autonomous scheduling ---
    "autonomous_scheduling": {
        "depth": "partial",
        "tests": [f"{CYCLES}::test_timer_spell_rss_monitor",
                  f"{CYCLES}::test_research_synthesis_still_runs_by_hand",
                  f"{CYCLES}::test_timer_spell_art_study",
                  f"{CYCLES}::test_timer_spell_goal_executor",
                  f"{CYCLES}::test_need_spell_social_care_outreach",
                  f"{CYCLES}::test_need_spell_novelty_care_wonderland",
                  f"{AGENT_LOOP}::test_reflection_session_runs_through_the_turn"],
        "note": "Booted on as plumbing: the action registry is built and these tests dispatch through it; day-phase/phase-queue wiring is not run.",
    },
    "day_phases": {
        "depth": "partial",
        "tests": [f"{CUTOVER_BOOT}::test_thymos_tick_and_day_phase_check_run_on_heartbeat"],
        "note": "With heartbeat on, the tracker starts and one phase check runs through Heartbeat; no phase changes, so the phase queue is not dispatched. The tracker's own loop (heartbeat off) never runs in smoke.",
    },
    "phase_email": {
        "depth": "gate",
        "tests": [f"{LEVER_WIRING}::test_phase_change_email_check_respects_lever"],
        "note": "Checks a phase change calls the email check only with the lever on; the email check is faked.",
    },

    # --- Other background loops ---
    "conversation_observation": {"depth": "none", "tests": [], "note": ""},
    "legacy_background_loops": {
        "depth": "partial",
        "tests": [f"{FALLBACK}::test_fallback_skips_the_job_heartbeat_owns"],
        "note": "Checks the fallback starts the legacy loops (their coroutines are replaced by recorders); the loops' work is not run.",
    },
    "identity_bootstrap": {"depth": "none", "tests": [], "note": "Fast-suite: tests/test_identity_snippet_refresh.py."},
    "coherence_monitor": {"depth": "none", "tests": [], "note": ""},
    "source_refresh": {"depth": "none", "tests": [], "note": "Talks to outside services (weather/geo/GitHub); smoke blocks the network."},
    "capability_indexing": {
        "depth": "gate",
        "tests": [f"{LEVER_WIRING}::test_late_source_registration_respects_capability_indexing"],
        "note": "Checks late source registration starts indexing only with the lever on; indexing (Ollama) is faked.",
    },

    # --- Autonomous action domains ---
    "rss": {
        "depth": "partial",
        "tests": [f"{CYCLES}::test_timer_spell_rss_monitor"],
        "note": "The rss.* actions run, but there are 0 active feeds: nothing is fetched or processed.",
    },
    "research": {
        "depth": "partial",
        "tests": [f"{CYCLES}::test_research_synthesis_still_runs_by_hand",
                  f"{CYCLES}::test_timer_spell_goal_executor"],
        "note": "research.run_batch completes 0 tasks and research.run_single finds the queue empty; only the RATE / set_research_focus branch does work.",
    },
    "art_study": {
        "depth": "partial",
        "tests": [f"{CYCLES}::test_timer_spell_art_study"],
        "note": "artstudy.batch_study studies 0 artworks; the Met Museum and Wikipedia fetches are stubbed.",
    },
    "outreach": {
        "depth": "runs",
        "tests": [f"{CYCLES}::test_need_spell_social_care_outreach"],
        "note": "Reaches outreach.draft; nothing is sent.",
    },
    "wonderland_actions": {
        "depth": "runs",
        "tests": [f"{CYCLES}::test_need_spell_novelty_care_wonderland"],
        "note": "",
    },

    # --- Integrations ---
    "discord": {
        "depth": "partial",
        "tests": ["tests/smoke/test_discord_wake_tools.py::test_tool_use_then_text_posts_the_final_text",
                  "tests/smoke/test_discord_wake_tools.py::test_plain_reply_posts_once"],
        "note": "The wake callback runs against a fake bot; the Discord connection is not started.",
    },
    "babelr": {
        "depth": "partial",
        "tests": ["tests/smoke/test_babelr_wake.py::test_dm_wakes_her_and_her_reply_is_posted",
                  "tests/smoke/test_babelr_wake.py::test_tool_use_then_text",
                  "tests/smoke/test_babelr_wake.py::test_a_linked_dm_is_their_chat_with_her",
                  "tests/smoke/test_babelr_wake.py::test_a_channel_mention_runs_in_the_channels_conversation",
                  "tests/smoke/test_babelr_wake.py::test_her_thinking_never_reaches_babelr_and_a_thinking_only_reply_is_retried",
                  "tests/smoke/test_babelr_wake.py::test_an_empty_dm_reply_is_retried_without_offering_pass",
                  "tests/smoke/test_babelr_wake.py::test_babelr_final",
                  "tests/smoke/test_babelr_wake.py::test_a_guest_she_knows_is_in_front_of_her_and_not_stored_as_their_words",
                  "tests/smoke/test_babelr_wake.py::test_what_she_settled_elsewhere_reaches_a_linked_dm"],
        "note": "One poll cycle and the wake callback run against a fake Babelr server; the poll loop and the real babelr-agent client are not started. Fast-suite: tests/test_babelr_organ.py.",
    },
    "home_assistant": {
        "depth": "none",
        "tests": [],
        "note": "Smoke routes and executes the HA chat tools with availability patched, but the lever's refresh loop and subscription are not run.",
    },
    "relay": {
        "depth": "partial",
        "tests": ["tests/smoke/test_chat_turn_hazards.py::test_relay_turn_persists_same_artifacts_as_websocket",
                  "tests/smoke/test_chat_turn_hazards.py::test_overlapping_turns_do_not_cross_users",
                  "tests/smoke/test_chat_event_loop.py::test_slow_retrieval_in_relay_chat_does_not_block_other_requests"],
        "note": "The relay chat handler runs; the relay client connection is not started.",
    },
    "bluesky": {
        "depth": "none",
        "tests": [],
        "note": "Nothing starts on its own; her tools call it. Fast-suite: tests/test_social.py (fake transport).",
    },
    "social_watch": {
        "depth": "partial",
        "tests": ["tests/smoke/test_social_watch.py::test_one_watch_cycle_queues_and_posts_nothing",
                  "tests/smoke/test_social_watch.py::test_nothing_is_watched_while_bluesky_is_off",
                  "tests/smoke/test_social_watch.py::test_watcher_starts_only_with_its_levers"],
        "note": "One watch pass runs against a fake Bluesky client and queues into her inbox; the five-minute loop and the real client are not started. No LLM: the watcher only queues. Fast-suite: tests/test_social.py.",
    },
    "social_triage": {
        "depth": "partial",
        "tests": ["tests/smoke/test_social_triage.py::test_one_watch_pass_labels_what_came_in"],
        "note": "One watch pass against a fake Bluesky and the fake LLM: each mention/reply is labeled and logged without its text. The real model isn't called. Fast-suite: tests/test_social_triage.py.",
    },
    "bluesky_dms": {
        "depth": "none",
        "tests": [],
        "note": "Nothing starts on its own; her tools call it. Fast-suite: tests/test_social.py (fake transport).",
    },
    "tumblr": {
        "depth": "none",
        "tests": [],
        "note": "Nothing starts on its own; her tools call it. Fast-suite: tests/test_social.py (fake transport).",
    },
    "geocass": {"depth": "none", "tests": [], "note": ""},
    "push": {
        "depth": "none",
        "tests": [],
        "note": "Smoke covers the /push/register endpoint, but send_push (what the lever gates) is not called.",
    },

    # --- Local media ---
    "tts": {"depth": "none", "tests": [], "note": "Fast-suite (marked `tts`): tests/test_tts.py, tests/test_tts_optional.py."},
    "face_id": {"depth": "none", "tests": [], "note": "CI's full job doesn't install face recognition."},
    "voice_id": {"depth": "none", "tests": [], "note": ""},

    # --- What reaches her prompt ---
    "self_context": {
        "depth": "none",
        "tests": [],
        "note": "Chat turns in smoke build the prompt with this lever off. Fast-suite: tests/test_self_context.py.",
    },
    "prompt_thymos": {
        "depth": "none",
        "tests": [],
        "note": "Prompt switch (on by default, profiles leave it alone); smoke chat turns run with it on. Fast-suite: tests/test_prompt_levers.py.",
    },
    "prompt_global_state": {
        "depth": "runs",
        "tests": ["tests/smoke/test_benchmark_harness.py::test_gwt_scenario_the_workspace_reaches_the_prompt_only_when_on"],
        "note": "Prompt switch (on by default, profiles leave it alone): the state bus snapshot in her prompt. The smoke test runs a chat turn on the fake LLM with it on and off. Fast-suite: tests/test_gwt_indicators.py.",
    },
    "reply_gremlin": {
        "depth": "none",
        "tests": [],
        "note": "Off by default; per member (Eris). A chat-turn post-pass with no loop of its own. Fast-suite: tests/test_reply_gremlin.py.",
    },
    "gremlin_review": {
        "depth": "gate",
        "tests": [f"{AGENT_LOOP}::test_gremlin_notes_hold_a_draft_once_then_it_goes"],
        "note": "One session through the registry with the fake LLM: a Chapter House post is held for the gremlin's notes, and the revised post goes on the next call. Fast-suite: tests/test_gremlin_review.py.",
    },
    "gremlin_quiet_end": {
        "depth": "gate",
        "tests": [f"{AGENT_LOOP}::test_gremlin_looks_once_at_a_quiet_social_end"],
        "note": "One social session through the registry with the fake LLM: ending with nothing out gets the gremlin's notes once, and the second session_complete ends it. Fast-suite: tests/test_gremlin.py.",
    },
    "prompt_gremlin": {
        "depth": "none",
        "tests": [],
        "note": "Prompt switch (on by default; adds nothing until her GREMLIN.md exists). Fast-suite: tests/test_gremlin.py.",
    },
    "prompt_relational": {
        "depth": "none",
        "tests": [],
        "note": "Prompt switch (on by default, profiles leave it alone); smoke chat turns run with it on. Fast-suite: tests/test_prompt_levers.py.",
    },
    "prompt_threads": {
        "depth": "none",
        "tests": [],
        "note": "Prompt switch (on by default, profiles leave it alone); smoke chat turns run with it on. Fast-suite: tests/test_prompt_levers.py.",
    },
    "prompt_questions": {
        "depth": "none",
        "tests": [],
        "note": "Prompt switch (on by default, profiles leave it alone); smoke chat turns run with it on. Fast-suite: tests/test_prompt_levers.py.",
    },
    "prompt_working_summary": {
        "depth": "none",
        "tests": [],
        "note": "Prompt switch (on by default, profiles leave it alone); smoke chat turns run with it on. Fast-suite: tests/test_prompt_levers.py.",
    },
    "prompt_semantic_memories": {
        "depth": "none",
        "tests": [],
        "note": "Prompt switch (on by default, profiles leave it alone); smoke chat turns run with it on. Fast-suite: tests/test_prompt_levers.py.",
    },
    "prompt_identity_snippet": {
        "depth": "none",
        "tests": [],
        "note": "Prompt switch (on by default, profiles leave it alone); smoke chat turns run with it on. Fast-suite: tests/test_prompt_levers.py.",
    },
    "prompt_self_model": {
        "depth": "none",
        "tests": [],
        "note": "Prompt switch (on by default, profiles leave it alone); smoke chat turns run with it on. Fast-suite: tests/test_prompt_levers.py.",
    },
    "prompt_self_model_chat": {
        "depth": "none",
        "tests": [],
        "note": "Off by default (epic #63); smoke chat turns run without it. Fast-suite: tests/test_prompt_levers.py.",
    },
    "unbidden_memory": {
        "depth": "none",
        "tests": [],
        "note": "Off by default; nothing starts (a prompt section). Fast-suite: tests/test_entropy.py.",
    },
    "dream_day_residue": {
        "depth": "none",
        "tests": [],
        "note": "Off by default; dream seeds only. Fast-suite: tests/test_entropy.py.",
    },
    "happenings": {
        "depth": "gate",
        "tests": [f"{AGENT_LOOP}::test_a_happening_wakes_her_into_a_respond_session"],
        "note": "One respond session through the registry with the fake LLM, its focus the happening. The 10-minute Heartbeat job and the real social inbox aren't run. Fast-suite: tests/test_happenings.py.",
    },
    "world_events": {
        "depth": "none",
        "tests": [],
        "note": "No smoke test yet. Fast-suite: tests/test_world_events.py (ledger, never-invented rule, noticing, clock, focus flag).",
    },
    "reactive_sessions": {
        "depth": "none",
        "tests": [],
        "note": "No smoke test yet. Fast-suite: tests/test_world_events.py (every guard, the job submitting through the budget gate only, a session recording event:<source>:<id>).",
    },
    "workshop": {
        "depth": "gate",
        "tests": [f"{AGENT_LOOP}::test_workshop_session_opens_her_project_and_commits"],
        "note": "One Workshop session through the registry with the fake LLM: the project in her focus opens with its PROJECT.md, she writes and commits. Fast-suite: tests/test_workshop.py.",
    },
    "github_publish": {
        "depth": "none",
        "tests": [],
        "note": "Nothing starts on its own; her project tool's publish calls it. Fast-suite: tests/test_workshop.py (GitHub and git push faked).",
    },
    "house_wiki": {
        "depth": "none",
        "tests": [],
        "note": "Nothing starts on its own; a read-only tool over house-presence's mirror of Chapter House's wiki, offered in chat and sessions. Fast-suite: tests/test_house_wiki.py.",
    },
    "workshop_kohl": {
        "depth": "none",
        "tests": [],
        "note": "Nothing starts on its own; her project tool finds and links Kohl's repos when she lists projects (daily). Fast-suite: tests/test_workshop.py (real git repos: commit takes only her files, secrets and her live data stay closed).",
    },
    "workshop_run": {
        "depth": "none",
        "tests": [],
        "note": "Nothing starts on its own; her project tool's run calls it. Fast-suite: tests/test_workshop.py runs the real bubblewrap sandbox (no network, only the project).",
    },
    "kohl_blog": {
        "depth": "gate",
        "tests": [f"{AGENT_LOOP}::test_kohl_blog_session_reads_and_keeps"],
        "note": "One Kohl's-blog session through the registry with the fake LLM: she reads a post and keeps "
                "an opinion, which reaches the self-model marked kohl_influenced. The feed fetch is faked. "
                "Fast-suite: tests/test_kohl_blog.py.",
    },
    "listening_session": {
        "depth": "gate",
        "tests": ["tests/smoke/test_listening.py::test_listening_session_runs_with_her_ears"],
        "note": "One listening session through the registry with the fake LLM: her ears offered, the framing in "
                "the prompt. On her menu only with listening and listening_session on.",
    },
    "start_sessions": {
        "depth": "none",
        "tests": [],
        "note": "Nothing starts on its own; her start_session call in a chat turn adds a wake due now, run by "
                "the agent_loop_wakes job like any wake. Fast-suite: tests/test_start_session.py.",
    },
    "studio": {
        "depth": "gate",
        "tests": ["tests/smoke/test_studio.py::test_workshop_session_renders_a_draft"],
        "note": "A workshop session with the lever on: studio help, then a render (Orphic faked) committed as a "
                "draft with her message. Nothing starts on its own. Fast-suite: tests/test_studio.py.",
    },
    "gmail": {
        "depth": "none",
        "tests": [],
        "note": "Off by default; needs an app password Kohl places in DATA_DIR/gmail/credentials.json. Nothing "
                "starts on its own: new mail is pulled only inside the phase-change inbox check, and sends happen "
                "only through send_email. Unit tests (test_gmail.py) cover IMAP/SMTP with fakes and the organ path; "
                "a real cycle needs Google.",
    },
    "gpu_broker": {
        "depth": "none",
        "tests": [],
        "note": "Off by default; needs the gpu-broker service and GPU_BROKER_TOKEN. Nothing starts on its own: it "
                "only changes how music and image generation get the card. Unit tests (test_gpu_broker_client.py) "
                "cover the session wait, failure and give-back with a fake broker; a real cycle was run on the "
                "house card (KohlJary/gpu-broker, feat/generic-sessions).",
    },
    "news": {
        "depth": "gate",
        "tests": ["tests/smoke/test_agent_loop_session.py::test_news_opens_her_social_session_and_answers_by_topic"],
        "note": "One social session through the registry with the fake LLM: it opens with what's new in her topics and she reads it through use_tool. Fast-suite: tests/test_news.py.",
    },
    "talk": {
        "depth": "gate",
        "tests": ["tests/smoke/test_listening.py::test_podcast_ears_follow_a_show_in_a_session"],
        "note": "One session through the registry with the fake LLM: she follows a show and lists its episodes through use_tool; feed and directory faked. Fast-suite: tests/test_talk.py.",
    },
    "listen_along": {
        "depth": "none",
        "tests": [],
        "note": "Off by default (it hears Kohl's system audio); listen along starts acousmatic live --follow-player "
                "in the background only when she asks and the lever is on. Unit test (test_listening.py) checks "
                "the switch and the light records; the capture itself needs a desktop with audio playing.",
    },
    "listening": {
        "depth": "gate",
        "tests": ["tests/smoke/test_listening.py::test_listen_reads_a_record_and_shows_a_picture"],
        "note": "A session reaches listen through find_tools/use_tool, reads a record and gets a picture as an "
                "image block (Acousmatic itself faked). Listens run in the background only when she asks. "
                "Fast-suite: tests/test_listening.py.",
    },
    "ask_daedalus": {
        "depth": "gate",
        "tests": [f"{AGENT_LOOP}::test_change_proposals_session_asks_daedalus",
                  f"{AGENT_LOOP}::test_new_capabilities_session_carries_her_focus",
                  "tests/smoke/test_studio.py::test_workshop_session_offers_daedalus_in_the_project"],
        "note": "A change-proposals session through the registry with the lever on; Claude Code "
                "itself is faked. Fast-suite: tests/test_daedalus_bridge.py (fence, snapshot, cap).",
    },
    "person_lookup": {
        "depth": "none",
        "tests": [],
        "note": "Kill switch for a tool she calls (public_lookup_person); nothing starts on its own. "
                "Fast-suite: tests/test_person_lookup.py (web mocked; lever on and off).",
    },
    "letters_to_future_me": {
        "depth": "none",
        "tests": [],
        "note": "Off by default; tools and a prompt section. Fast-suite: tests/test_entropy.py.",
    },
    "llm_recording": {
        "depth": "none",
        "tests": [],
        "note": "Off by default; nothing starts. Fast-suite: tests/test_llm_routing.py (recording tests).",
    },
    "metacog_tags": {
        "depth": "none",
        "tests": [],
        "note": "Prompt switch (on by default, profiles leave it alone); smoke chat turns run with it on. Fast-suite: tests/test_prompt_levers.py.",
    },

    # --- Her reaching out ---
    "reach_out": {"depth": "partial",
                  "tests": [f"{CYCLES}::test_need_spell_social_care_reaches_out"],
                  "note": "The social trigger runs through social_care against the fake LLM and a fake Discord bot; the nightly silence/dream triggers are fast-suite only (tests/test_reach_out.py)."},

    # --- One agent loop ---
    "agent_loop": {
        "depth": "runs",
        "tests": [f"{AGENT_LOOP}::test_reflection_session_runs_through_the_turn",
                  f"{AGENT_LOOP}::test_reflection_session_is_legacy_with_the_lever_off",
                  f"{AGENT_LOOP}::test_websocket_chat_mid_session_ends_the_session",
                  f"{AGENT_LOOP}::test_reflection_session_runs_on_a_local_model_assignment",
                  f"{AGENT_LOOP}::test_core_router_tool_runs_for_real_in_a_session",
                  f"{AGENT_LOOP}::test_workspace_write_in_a_session_is_visible_to_kohl",
                  f"{AGENT_LOOP}::test_a_wake_runs_a_session_with_her_reason"],
        "note": "Provider-neutral: the last test runs the same Turn on an Ollama assignment. "
                "Per-client checks (Anthropic caching, OpenAI, Ollama) are fast-suite: "
                "tests/test_agent_loop_models.py.",
    },
    "agent_loop_chat": {
        "depth": "runs",
        "tests": [f"{CHAT_ENTRY}::test_on_the_loop_every_entry_point_saves_what_the_old_path_saves",
                  f"{AGENT_LOOP}::test_a_private_message_folds_into_the_session",
                  f"{AGENT_LOOP}::test_an_answer_written_as_text_is_caught_before_the_session_ends"],
        "note": "Each of the five chat entry points runs the scripted turn on the old path and on "
                "the loop, against the fake LLM, and saves the same rows, memory, marks and "
                "observations; token usage is filed per model call on the loop.",
    },

    # --- Heartbeat ---
    "heartbeat": {
        "depth": "runs",
        "tests": [f"{HEARTBEAT_BOOT}::test_migrated_jobs_run_on_heartbeat_not_synkratos",
                  f"{HEARTBEAT_BOOT}::test_a_heartbeat_run_is_logged",
                  f"{FALLBACK}::test_fallback_skips_the_job_heartbeat_owns",
                  f"{CUTOVER_BOOT}::test_old_loops_stand_down_for_heartbeat",
                  f"{CUTOVER_BOOT}::test_thymos_tick_and_day_phase_check_run_on_heartbeat"],
        "note": "Run evidence: one goal_refinement run, one Thymos tick and one day-phase check through Heartbeat. The rest check registration, that the old loops stand down, and the fallback guard. The simulated-day test (run log = ledger) is outside smoke: tests/test_heartbeat_cutover.py (full job; it needs the anthropic SDK for the fake LLM).",
    },

    "art_choice": {
        "depth": "none",
        "tests": [],
        "note": "generate_image_action is not run in smoke. Fast-suite: tests/test_art_choice.py.",
    },
}

# Smoke tests for the spine: what runs with every lever off (boot, chat,
# auth, routes, tools). Listed so that every smoke test is classified.
SPINE = {
    "boot": ["tests/smoke/test_app_boot.py",
             f"{LEVER_WIRING}::test_endpoint_lists_levers_and_requires_admin",
             f"{CYCLES}::test_grimoire_attached_to_thymos_without_starting_it",
             f"{CYCLES}::test_scheduler_loop_not_started"],
    "chat turn": ["tests/smoke/test_ws_chat_turn.py",
                  "tests/smoke/test_http_chat_paths.py",
                  "tests/smoke/test_chat_turn_hazards.py",
                  "tests/smoke/test_chat_event_loop.py",
                  "tests/smoke/test_chat_entry_points.py"],
    "tools": ["tests/smoke/test_tool_routability.py",
              "tests/smoke/test_tool_execution.py"],
    "auth": ["tests/smoke/test_auth_unified.py",
             "tests/smoke/test_auth_ownership.py"],
    "admin and routes": ["tests/smoke/test_admin_area.py",
                         "tests/smoke/test_frontend_endpoints.py",
                         "tests/smoke/test_drift_routes.py",
                         "tests/smoke/test_authenticity_patterns_route.py",
                         "tests/smoke/test_llm_routing_admin.py",
                         "tests/smoke/test_admin_peopledex.py",
                         "tests/smoke/test_push_quiet_hours_endpoints.py"],
    "journals": ["tests/smoke/test_journal_lock_enforced.py"],
    "memory and people": ["tests/smoke/test_narrative_thread_update.py",
                          "tests/smoke/test_peopledex_observe.py"],
    "spells": ["tests/smoke/test_spells_parse.py"],
    "benchmark harness (Tiers 2-3)": ["tests/smoke/test_benchmark_harness.py"],
}

DEPTHS = ("runs", "partial", "gate", "none")
