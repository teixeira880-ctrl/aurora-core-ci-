# Aurora test gateway for ConstruPilot (127.0.0.1:8001)

Isolated, additive folder. No existing Aurora file was changed. Aurora on :8000 is not touched.
Upstream: local Ollama (127.0.0.1:11434) only; aliases aurora-fast -> granite3.3:2b, aurora-pro -> qwen3:4b-instruct-2507-q4_K_M.

1. Create key (printed once):  .\MANAGE_AURORA_TEST_KEY.ps1 create
2. Start:                       .\START_AURORA_TEST_API.ps1
3. Real tests:                  .\TEST_AURORA_TEST_API.ps1   (writes results\real_test_results.md)
4. Stop:                        .\STOP_AURORA_TEST_API.ps1
Rotate: .\MANAGE_AURORA_TEST_KEY.ps1 rotate [-GraceMinutes 10]   Revoke: ... revoke -All | -Id <id>
Limits (env AURORA_GW_*): 10 chat req/min/key, 1 generation + 2 queued, body 128 KB, max_tokens 1024, queue wait 20 s, generation 75 s.
Cloudflare Tunnel: only AFTER results\real_test_results.md shows 0 FAIL:  cloudflared tunnel --url http://127.0.0.1:8001
