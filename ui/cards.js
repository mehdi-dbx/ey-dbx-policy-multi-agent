// The cards of the canvas: one per component of the target architecture.
//
// `id` of a built card is the node name the back end emits (agent/events.py NODES); a test keeps
// the two lists equal. `code` names the file and function that does the work; a test checks that
// it exists. Cards with built: false are in the target architecture but not in this blueprint.
window.CANVAS_BANDS = [
  { id: "channels", label: "Actors & channels" },
  { id: "platform", label: "Policy Platform — UI & agents" },
  { id: "data", label: "State & repositories" },
];

window.CANVAS_CARDS = [
  { id: "zella", band: "channels", col: 1, name: "Zella", role: "Employee chatbot calling in from outside",
    tech: "OAuth · service principal", code: "clients/zella_sim.py · main", built: true },
  { id: "ui", band: "channels", col: 3, name: "Policy Platform UI", role: "Where authors, approvers and HR work",
    tech: "Databricks App · static page", code: "ui/app.js · sendText", built: true },

  { id: "orchestrator", band: "platform", row: 1, col: 3, name: "Orchestrator Agent",
    role: "Decides which agent handles the request", tech: "LangGraph StateGraph",
    code: "agent/orchestrator.py · build_orchestrator", built: true },
  { id: "model", band: "platform", row: 1, col: 5, name: "Model", role: "The LLM behind every agent",
    tech: "Unity Gateway", code: "agent/models.py · build_chat_model", built: true },
  { id: "policy_query", band: "platform", row: 2, col: 1, name: "Policy Query Agent",
    role: "Answers questions from published policies", tech: "LangGraph agent",
    code: "agent/policy_query.py · build", built: true },
  { id: "policy_author", band: "platform", row: 2, col: 3, name: "Policy Author Agent",
    role: "Drafts and rewords policy text", tech: "LangGraph agent",
    code: "agent/policy_author.py · build", built: true },
  { id: "approval_assistant", band: "platform", row: 2, col: 5, name: "Approval Assistant Agent",
    role: "Explains changes to approvers", tech: "not in this blueprint", built: false },

  { id: "sessions", band: "data", row: 1, col: 1, name: "Agent sessions",
    role: "Keeps the conversation across refreshes", tech: "Managed session store · Lakebase",
    code: "agent/agent.py · run_agent", built: true },
  { id: "policy_tools", band: "data", row: 1, col: 3, name: "Policy tools", role: "Tools the agents call",
    tech: "MCP · Unity Catalog functions", code: "agent/policy_tools.py · announce_tool_call", built: true },
  { id: "policy_repo", band: "data", row: 1, col: 5, name: "Published Policy Repo", role: "The policies",
    tech: "Unity Catalog table", code: "setup/seed.py · main", built: true },
  { id: "memory", band: "data", row: 2, col: 1, name: "Agent memory", role: "Remembers facts about the user",
    tech: "Managed memory store · Lakebase", code: "agent/agent.py · create_agent_graph", built: true },
  { id: "approval_workflows", band: "data", row: 2, col: 3, name: "Policy & Exception Approval",
    role: "Human approval chains · DocuSign", tech: "not in this blueprint", built: false },
  { id: "exception_repo", band: "data", row: 2, col: 5, name: "Exception Repository",
    role: "Approved exceptions", tech: "not in this blueprint", built: false, half: true },
  { id: "ingestion", band: "data", row: 2, col: 6, name: "Ingestion & Knowledge Graph",
    role: "SharePoint → extraction → graph", tech: "not in this blueprint", built: false, half: true },
];

// Paths a request can take between cards. An `edge` event lights the matching one.
window.CANVAS_EDGES = [
  ["ui", "orchestrator"],
  ["zella", "policy_query"],
  ["orchestrator", "policy_query"],
  ["orchestrator", "policy_author"],
  ["policy_query", "policy_tools"],
  ["policy_author", "policy_tools"],
  ["policy_tools", "policy_repo"],
];
