#code_agent.py
import os
import sys
import warnings
warnings.filterwarnings("ignore")

import boto3
from dotenv import load_dotenv, find_dotenv

from strands import Agent
from strands.models import BedrockModel
from strands import tool
# MCP client to talk to your tools server (mcptools_ticketing.py)
from strands.tools.mcp import MCPClient
from mcp import stdio_client, StdioServerParameters

# Keep parity with your diagnostic agent: expose this file as an MCP server with one tool
from mcp.server.fastmcp import FastMCP

# ─── Load env ──────────────────────────────────────────────────────────────────
load_dotenv(find_dotenv())
AWS_REGION = os.getenv("AWS_REGION", "us-west-2")
AWS_ACCESS_KEY = os.getenv("AWS_ACCESS_KEY")
AWS_SECRET_KEY = os.getenv("AWS_SECRET_KEY")
BEDROCK_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "us.anthropic.claude-3-7-sonnet-20250219-v1:0")

# ─── Bedrock Session/Model ─────────────────────────────────────────────────────
session = boto3.Session(
    region_name=AWS_REGION,
    aws_access_key_id=AWS_ACCESS_KEY,
    aws_secret_access_key=AWS_SECRET_KEY,
)

bedrock_model = BedrockModel(
    boto_session=session,
    model_config={
        "model_id": BEDROCK_MODEL_ID,
        "max_tokens": 200,
        "temperature": 0.2,
    },
)

# ─── System Prompt ─────────────────────────────────────────────────────────────
system_prompt = (
    "You are a Ticket Code Assist Agent.\n"
    "Use ONLY these tools:\n"
    "• search_stackoverflow_and_github — fetch relevant Stack Overflow/GitHub threads for the raw user query.\n"
    "• update_resolution_help_by_ci_name — after the user provides a CI_Name, write a concise resolution summary\n"
    "  (with key steps + cited links) into the ticket resolution_help for that CI_Name."
    "Workflow for ANY bug/error/API question:"
    "1) Call search_stackoverflow_and_github with the user's raw query.\n"
    "2) Summarize the top results (root cause, minimal fix, version constraints, caveats).\n"
    "3) Provide a concise, step-by-step fix and include short code snippets if needed.\n"
    "4) Cite the specific links you used.\n"
    "5) If the user wants to look up or store a resolution for a particular ticket after inputting the CI_Name"
    "   call update_resolution_help_by_ci_name with the CI_Name and your summarized resolution (including links)"
)

# ─── Optional MCP wrapper (parity with your diagnostic agent) ───────────────────
mcp = FastMCP("Ticket Code Assist Agent")

@tool()
def code_assist_agent(query: str) -> str:
    """Code assistant that searches SO/GitHub and updates resolution_help by CI_Name."""
    response = agent(query)
    return str(response)

# ─── Boot MCP server (mcptools_ticketing.py) and restrict tools ────────────────
server_path = os.path.abspath("mcptools_code.py")
if not os.path.exists(server_path):
    raise FileNotFoundError(f"Not found: {server_path}")


mcp_client = MCPClient(lambda: stdio_client(
    StdioServerParameters(
        command=sys.executable,
        args=["-u", server_path, "--stdio"],
        cwd=os.path.dirname(server_path),
    ))
)

with mcp_client:
    tools = mcp_client.list_tools_sync()

    # Build agent with ONLY the two tools requested
    agent = Agent(model=bedrock_model, tools=tools, system_prompt=system_prompt)

    if __name__ == '__main__':

        # If launched as an MCP server (optional)
        if len(sys.argv) > 1 and sys.argv[1].lower() in {"--stdio", "stdio"}:
            mcp.run(transport="stdio")
            sys.exit(0)

        # ─── Pretty CLI banner ─────────────────────────────────────────────────────
        print("*" * 60)
        print("🧰  WELCOME TO YOUR TICKET CODE ASSISTANT")
        print("*" * 60)
        print()
        print("I will:")
        print("• Search Stack Overflow & GitHub for fixes (search_stackoverflow_and_github)")
        print("• Update a ticket’s resolution_help by CI_Name (update_resolution_help_by_ci_name)")
        print()
        print("💡 Tips:")
        print("• Paste the exact error or API call.")
        print("• Provide the CI_Name if you want me to store the summarized resolution.")
        print()
        print("⌨️  Type 'exit' to quit anytime.")
        print("*" * 60)
        print()

        # ─── Simple REPL ───────────────────────────────────────────────────────────
        while True:
            try:
                user_input = input("🧑‍💻 You: ").strip()
                if not user_input:
                    print("• Please enter a message or type 'exit' to quit.")
                    continue

                if user_input.lower() in {"exit", "quit", "bye", "goodbye"}:
                    print()
                    print("=" * 50)
                    print("👋 Thanks for using Ticket Code Assist Agent!")
                    print("✅ Happy debugging!")
                    print("=" * 50)
                    break

                print("🤖 CodeAssist:", end=" ")
                out = code_assist_agent(user_input)
                print(out)

            except KeyboardInterrupt:
                print("\n^C — exiting.")
                break
            except Exception as e:
                print(f"❗ Error: {e}")

