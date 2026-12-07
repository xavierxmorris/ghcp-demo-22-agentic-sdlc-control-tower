"""Identity routing: which identity may perform each agentic SDLC operation, and why.

Each rule cites the source it was checked against. `route()` answers the
question an orchestrator must ask before every call: given who initiated this,
which credential do we use, and is it allowed at all?
"""

from __future__ import annotations

from dataclasses import dataclass

CHECKED = "7 Dec 2026"

USER = "user-to-server (PAT, OAuth app token or GitHub App user token)"
APP = "GitHub App installation token"
WORKFLOW = "GitHub Actions GITHUB_TOKEN"
COPILOT = "Copilot identity (shared automation / cloud agent)"
REPO_SECRET = "repository Agents secret (COPILOT_MCP_*)"
HUMAN = "named human reviewer"
ENTRA_USER = "engineer's Entra token (on-behalf-of)"


@dataclass(frozen=True)
class Rule:
    operation: str
    allowed: tuple[str, ...]
    rejected: tuple[str, ...]
    note: str
    source: str


RULES: tuple[Rule, ...] = (
    Rule("discover_repos_and_read_issues", (APP, WORKFLOW, USER), (),
         "Prefer the App installation for org-wide discovery: no person's seat or session is involved.",
         "https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/about-authentication-with-a-github-app"),
    Rule("create_issues_from_spec", (APP, WORKFLOW, USER), (),
         "Issue creation is ordinary repository write; use the workflow token inside Actions or the App outside.",
         "https://docs.github.com/en/rest/issues/issues#create-an-issue"),
    Rule("assign_copilot_or_create_agent_task", (USER,), (APP, WORKFLOW),
         "Agent tasks API: 'only supports user-to-server tokens... GitHub App installation access tokens are not supported.' "
         "Issue assignment to Copilot also requires a user token. The user is billed and becomes the session initiator.",
         "https://docs.github.com/en/copilot/how-tos/use-copilot-agents/cloud-agent/use-cloud-agent-via-the-api"),
    Rule("run_shared_automation", (COPILOT,), (),
         "Shared automations act as Copilot and bill the repository owner; personal automations act as their creator. "
         "Automations need a private or internal repository.",
         "https://docs.github.com/en/copilot/concepts/agent-capabilities/agent-powered-workflows-and-operations/about-automations"),
    Rule("cloud_agent_calls_repo_mcp_server", (REPO_SECRET,), (ENTRA_USER,),
         "Repository MCP config injects COPILOT_MCP_* secrets as env vars or static headers. Remote servers that need "
         "OAuth are not supported, so the engineer's own token does not flow to the server.",
         "https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/configure-mcp-servers"),
    Rule("foundry_iq_per_user_trimming", (ENTRA_USER,), (REPO_SECRET,),
         "Permission trimming needs the user's token in x-ms-query-source-authorization; 'without the token, "
         "permission-enabled sources return results unfiltered.' A static repository secret cannot carry it.",
         "https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/foundry-iq-connect"),
    Rule("merge_pull_request", (HUMAN,), (COPILOT, APP, WORKFLOW),
         "Agents open pull requests; rulesets require a human approval and passing gates before merge.",
         "https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets"),
    Rule("deploy_to_environment", (HUMAN,), (COPILOT,),
         "Deployment environments with required reviewers keep the release decision with a person.",
         "https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments"),
)

BY_OPERATION = {rule.operation: rule for rule in RULES}


def check(operation: str, identity: str) -> dict:
    rule = BY_OPERATION[operation]
    allowed = identity in rule.allowed
    return {"operation": operation, "identity": identity, "allowed": allowed,
            "use_instead": None if allowed else list(rule.allowed), "why": rule.note, "source": rule.source}


def route(operation: str, initiator: str) -> dict:
    """Pick the credential for an operation given who started it.

    initiator: 'engineer' (desktop / IDE / CLI), 'schedule' (cron or automation),
    'issue-event' (workflow), or 'jira' (GitHub Copilot for Jira app).
    """
    rule = BY_OPERATION[operation]
    if operation == "assign_copilot_or_create_agent_task":
        if initiator == "engineer":
            plan = "Use the engineer's own gh login (gh agent-task create). The engineer is the session initiator."
        elif initiator == "jira":
            plan = "GitHub Copilot for Jira starts the session as the connected Jira user who has write access."
        else:
            plan = ("A workflow cannot use its installation/GITHUB_TOKEN. Either use a native automation (Copilot identity), "
                    "or a broker that holds a dedicated managed user's user-to-server token in a protected environment.")
        return {"operation": operation, "initiator": initiator, "credential": USER if initiator != "schedule" else
                f"{COPILOT} or brokered {USER}", "plan": plan, "source": rule.source}
    return {"operation": operation, "initiator": initiator, "credential": rule.allowed[0], "plan": rule.note,
            "source": rule.source}


def matrix() -> list[dict]:
    return [{"operation": r.operation, "allowed": list(r.allowed), "rejected": list(r.rejected), "note": r.note,
             "source": r.source, "checked": CHECKED} for r in RULES]
