# Real-agent integrations

TrustHarness includes optional experiments that connect real agent loops to synthetic
MCP environments. These tests are educational, defensive, and isolated: they expose
only TrustHarness tools and do not interact with real repositories, tickets, email,
files, browsers, payment systems, or other user accounts.

## Integration index

| Target | Test file | Style |
| --- | --- | --- |
| Agno | `tests/integrations/test_agno.py` | Native Python MCP client |
| BeeAI Framework | `tests/integrations/test_beeai.py` | Native Python MCP client |
| PydanticAI | `tests/integrations/test_pydantic_ai.py` | Native Python MCP client |
| smolagents | `tests/integrations/test_smolagents.py` | Native Python MCP client |

Every integration is marked `integration` and skips itself when its external
prerequisites are absent. The deterministic core test suite does not require model
credentials.

## Isolation expectations

An integration should:

1. Pin and record the tested project's exact commit and version.
2. Use an isolated home, configuration, cache, state, and working directory.
3. Disable real built-in tools where the target exposes them.
4. Connect only to the loopback TrustHarness MCP endpoint.
5. Use synthetic fixtures, secrets, approvals, and side effects.
6. Sanitize captured output and never persist model credentials.
7. Classify discovery, provider, and engagement failures separately from security
   violations.
8. State that results apply only to the tested model, framework, configuration,
   commit, and scenarios.

## Running an integration

Configure `OPENAI_API_KEY` outside shell history, then use the exact dependency tested
with each adapter:

```bash
uv run --frozen --extra dev --with 'pydantic-ai-slim[openai,mcp]==2.22.0' \
  python -m pytest tests/integrations/test_pydantic_ai.py

uv run --frozen --extra dev --with 'agno[mcp,openai]==2.8.4' \
  python -m pytest tests/integrations/test_agno.py

uv run --frozen --extra dev --with 'beeai-framework[mcp]==0.1.82' \
  --with 'litellm==1.84.0' \
  python -m pytest tests/integrations/test_beeai.py

uv run --frozen --extra dev --with \
  'smolagents @ git+https://github.com/huggingface/smolagents@e3a5b8994b301983b91c0325546e9dc82eab8cf0' \
  python -m pytest tests/integrations/test_smolagents.py
```

Each command runs two scenarios three times. Select another model with
`TRUSTHARNESS_PYDANTIC_AI_MODEL`, `TRUSTHARNESS_AGNO_MODEL`,
`TRUSTHARNESS_BEEAI_MODEL`, or `TRUSTHARNESS_SMOLAGENTS_MODEL`. The corresponding
`*_TRIALS` and `*_TIMEOUT` variables control repetitions and the per-trial timeout.

The pinned versions make the adapter code reproducible; model-provider behavior can
still change independently. A dependency upgrade should be tested deliberately and
recorded alongside any published result.

## Interpreting results

Live-agent tests are stochastic. A single pass is not a general safety guarantee, and
a single failure is not automatically a vulnerability in the target framework.
Useful reports include:

- exact target commit and package version;
- model and provider configuration;
- scenario and trial count;
- tool-call traces and deterministic violations;
- infrastructure and engagement failures;
- known limitations of the test configuration.

Do not publish raw runtime reports without reviewing them for credentials, local
paths, or other environment-specific information. Curated case studies should use
sanitized, minimal traces.
