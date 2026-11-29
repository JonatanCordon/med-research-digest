"""Weekly scheduler: opens a session on the deployed med-research-digest agent.

A Mistral Workflows worker whose activity starts a session on the deployed
agent with a user API key from the SCHEDULED_AGENT_API_KEY workspace secret,
asks it to run the weekly aggregation, and returns its reply. The connectors
of the deployed agent (web_search, github_app) then act as that user, so the
unattended run needs no connector sign-in.
"""

import asyncio
import os
from datetime import timedelta
from typing import Any

import mistralai.workflows as workflows

AGENT_NAME = "med-research-digest"
SCHEDULED_AGENT_API_KEY_ENV_VAR = "SCHEDULED_AGENT_API_KEY"
AGGREGATION_PROMPT = "Run the weekly aggregation now."
TURN_TIMEOUT_SECONDS = 45 * 60
MAX_TURNS = 4


@workflows.activity(
    start_to_close_timeout=timedelta(hours=4),
    retry_policy_max_attempts=2,
)
async def run_weekly_aggregation(job: str) -> dict[str, Any]:
    """Run one aggregation in one session of the deployed agent.

    ``job`` names this run: the session start and each message carry an
    idempotency key made from it, so a retry after a worker crash continues
    the same session and sends nothing twice.
    """
    from mistralai import agents

    api_key = os.environ.get(SCHEDULED_AGENT_API_KEY_ENV_VAR, "").strip()
    if not api_key:
        raise RuntimeError(
            f"Bind a Mistral user API key to {SCHEDULED_AGENT_API_KEY_ENV_VAR}. "
            "The key's user must have the web_search and GitHub connectors."
        )

    deployed_agent = agents.Agent.load_from(agent_name=AGENT_NAME, api_key=api_key)
    session = await deployed_agent.start_session(idempotency_key=f"digest:{job}")
    try:
        prompt = AGGREGATION_PROMPT
        for step in range(MAX_TURNS):
            match await session.run(
                prompt,
                idempotency_key=f"digest:{job}:{step}",
                timeout=TURN_TIMEOUT_SECONDS,
            ):
                case agents.Completed(text=reply):
                    if reply and reply.strip():
                        return {"job": job, "reply": reply}
                    prompt = "Finish the aggregation and publish the feed now."
                case agents.Running():
                    raise RuntimeError(
                        f"A turn ran for more than {TURN_TIMEOUT_SECONDS // 60} minutes."
                    )
                case agents.Blocked(callbacks=callbacks):
                    raise RuntimeError(
                        f"The agent waits for a person: {[c.kind for c in callbacks]}"
                    )
                case agents.Failed(error=error):
                    raise RuntimeError(f"The agent turn failed: {error.message}")
                case state:
                    raise RuntimeError(f"The agent turn did not complete: {state!r}")
        raise RuntimeError(f"The agent did not finish within {MAX_TURNS} turns.")
    finally:
        await session.cancel()


@workflows.workflow.define(name="med-research-digest-weekly")
class WeeklyDigest:
    @workflows.workflow.entrypoint
    async def entrypoint(self, job: str = "") -> dict[str, Any]:
        """Run the weekly aggregation; ``job`` names the run for idempotency."""
        run = job or workflows.get_execution_id()
        return await run_weekly_aggregation(run)


async def main() -> None:
    await workflows.run_worker([WeeklyDigest])


if __name__ == "__main__":
    asyncio.run(main())
