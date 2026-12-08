"""Identity routing: which identity may perform each agentic SDLC operation, and why.

Each rule cites the source it was checked against. `route()` answers the
question an orchestrator must ask before every call: given who initiated this,
which credential do we use, and is it allowed at all?
"""

from __future__ import annotations

from dataclasses import dataclass

CHECKED = "8 Dec 2026"

USER = "user-to-server (PAT, OAuth app token or GitHub App user token)"
APP = "GitHub App installation token"
WORKFLOW = "GitHub Actions GITHUB_TOKEN"
COPILOT = "Copilot identity (shared automation / cloud agent)"
REPO_SECRET = "repository Agents secret (COPILOT_MCP_*)"
HUMAN = "named human reviewer"
ENTRA_USER = "engineer's own token (on-behalf-of)"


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
    Rule("knowledge_per_user_trimming", (ENTRA_USER,), (REPO_SECRET,),
         "Per-user permission trimming needs the engineer's own token at the knowledge service. A cloud agent's MCP "
         "server receives a stored COPILOT_MCP_* secret instead, so scope what the server can see.",
         "https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/configure-mcp-servers"),
    Rule("run_agentic_workflow", (WORKFLOW,), (),
         "GitHub Agentic Workflows run in Actions; with 'copilot-requests: write' the Actions token pays for Copilot "
         "inference through the organisation. Writes go through declared safe outputs, not the agent.",
         "https://github.github.com/gh-aw/reference/auth/"),
    Rule("merge_pull_request", (HUMAN,), (COPILOT, APP, WORKFLOW),
         "Agents open pull requests; rulesets require a human approval and passing gates before merge.",
         "https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets"),
    Rule("deploy_to_environment", (HUMAN,), (COPILOT, WORKFLOW),
         "The github-pages environment requires a named reviewer before the deploy job runs. Required reviewers need a "
         "public repository or GitHub Enterprise for private repositories.",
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


@dataclass(frozen=True)
class Hop:
    hop: str
    acts_as: str
    credential: str
    audit_shows: str
    honest_note: str


# Who is the identity at each hop of one agent run, from the engineer's desktop
# (or a workflow) through the cloud agent to an MCP server and the tools behind it.
HOPS: tuple[Hop, ...] = (
    Hop("1 Engineer desktop -> GitHub (gh agent-task, VS Code, Copilot CLI /delegate)",
        "the engineer", USER,
        "session initiator = the engineer; agent_session.task_started with user + agent_session_id",
        "Fire-and-forget: the session keeps running after the laptop closes."),
    Hop("1' Workflow / schedule / other system -> GitHub",
        "the workflow or the system's identity", f"{WORKFLOW}; {USER} to start agent work",
        "workflow run actor; agent session attributed to the token's user or to Copilot (shared automation)",
        "GITHUB_TOKEN and App installation tokens cannot start a cloud agent; use a user token, a native "
        "Automation or a gh-aw safe output with a user token."),
    Hop("2 GitHub -> cloud agent session (Actions runner or cloud sandbox)",
        "Copilot, on behalf of the initiator", "short-lived token scoped to this repository",
        "commits co-authored by the initiator; PR authored by the initiator; actor:Copilot with actor_is_agent",
        "The agent can only push to copilot/* branches and cannot approve or merge its own PR."),
    Hop("3 Cloud agent -> MCP server (repo MCP settings or custom-agent mcp-servers)",
        "the repository / organisation, not the engineer", REPO_SECRET,
        "the MCP server's own logs (the session log lists each MCP tool call)",
        "Secrets are injected as env vars or headers; remote OAuth servers are not supported, so the "
        "engineer's own token does not reach the MCP server. Scope what the secret can see."),
    Hop("4 MCP server -> downstream tool (Jira, Confluence, API centre)",
        "whatever the MCP server is configured as (service account / API token)", "the downstream system's credential",
        "the downstream system's audit log",
        "Per-user permission trimming is not available from a cloud agent today; use a scoped service identity."),
    Hop("5 Pull request -> merge -> deployment",
        "named humans", HUMAN,
        "PR review + environment approval events (deployment_review) with the approver's login",
        "Agents never merge or deploy; required reviewers on the environment hold the release."),
)


def hops() -> list[dict]:
    return [{"hop": h.hop, "acts_as": h.acts_as, "credential": h.credential, "audit_shows": h.audit_shows,
             "honest_note": h.honest_note, "checked": CHECKED} for h in HOPS]
