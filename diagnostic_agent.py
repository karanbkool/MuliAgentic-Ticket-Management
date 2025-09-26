#diagnostic_agent.py
import os, boto3, sys
from strands import Agent
from strands.models import BedrockModel
from dotenv import load_dotenv, find_dotenv
from mcp.server.fastmcp import FastMCP
from strands.tools.mcp import MCPClient
from mcp import stdio_client, StdioServerParameters
from strands import tool
import warnings
warnings.filterwarnings("ignore")

mcp = FastMCP("Diagnostic Agent and Code Assist Agent")

load_dotenv(find_dotenv())

AWS_REGION = os.getenv("AWS_REGION")
AWS_ACCESS_KEY = os.getenv("AWS_ACCESS_KEY")
AWS_SECRET_KEY = os.getenv("AWS_SECRET_KEY")

BEDROCK_MODEL_ID = "us.amazon.nova-pro-v1:0"

@tool()
def diagnostic_agent(query: str) -> str:
    """Diagnostic agent that predicts ticket priority and retrieves information."""
    response = agent(query)
    return str(response)

system_prompt = """
You are a diagnostic agent that predicts ticket priority and retrieves information about tickets.
You can use the following tools:
1. `predict_priority`: Predicts the priority of a ticket based on its description.
2. `get_latest_tickets_client`: Retrieves the latest tickets from the ticketing system.
3. `retrieve_by_ticket_priority_vector`: Retrieves tickets similar to a given query based on their priority vector.
4. `average_resolution_time`: Calculates the average resolution time for tickets similar to a given query.
5. `add_ticket`: Adds a new ticket to the ticketing system."""

session = boto3.Session(
        region_name=AWS_REGION,
        aws_access_key_id=AWS_ACCESS_KEY,
        aws_secret_access_key=AWS_SECRET_KEY,
    )


bedrock_model = BedrockModel(
    boto_session=session,
    model_config={
        "model_id": BEDROCK_MODEL_ID,
        "max_tokens": 250,
        "temperature": 0.1,
        "cache_prompt": "default",
        "cache_tools": "default"    
    }
)
server_path = os.path.abspath("mcptools_diagnostic.py")

mcp_client = MCPClient(lambda: stdio_client(
    StdioServerParameters(
        command=sys.executable,  
        args=["-u", server_path, "--stdio"],
        cwd=os.path.dirname(server_path) 
    )))

with mcp_client:
    tools = mcp_client.list_tools_sync()

    agent = Agent(model=bedrock_model, tools=tools, system_prompt=system_prompt)

    if __name__=='__main__':

        if len(sys.argv) > 1 and sys.argv[1].lower() in {"--stdio", "stdio"}:
            mcp.run(transport="stdio")
            sys.exit(0)

        # Pretty CLI banner (for local testing)
        print("*" * 60)
        print("🧩  WELCOME TO YOUR TICKET DIAGNOSTICS ASSISTANT")
        print("*" * 60)
        print()
        print("I can help you with:")
        print("• Predict ticket priority (predict_priority)")
        print("• List latest tickets (get_latest_tickets_client)")
        print("• Retrieve similar tickets (retrieve_by_ticket_priority_vector)")
        print("• Calculate average resolution time (average_resolution_time)")
        print("• Add a new ticket (add_ticket)")
        print()
        print("💡 Tips:")
        print("• Include details like Impact, Urgency, Category, CI_Cat when possible.")
        print("• Try:  Predict priority: Impact=2, Urgency=3, Category=incident, CI_Cat=batch")
        print("• Try:  Similar to: nightly batch job failed due to S3 timeout")
        print("• Try:  Add ticket: ticket_name='API latency', CI_Cat='backend', Category='incident'")
        print()
        print("⌨️  Type 'exit' to quit anytime.")
        print("*" * 60)
        print()

        while True:
            try:
                user_input = input("🧑‍💻 You: ").strip()

                if not user_input:
                    print("• Please enter a message or type 'exit' to quit.")
                    continue

                if user_input.lower() in {"exit", "quit", "bye", "goodbye"}:
                    print()
                    print("=" * 50)
                    print("👋 Thanks for using Ticket Diagnostics Assistant!")
                    print("✅ Have a great day ahead!")
                    print("=" * 50)
                    break

                print("🤖 Diagnoser:", end=" ")
                response = diagnostic_agent(user_input)
                print(response)

            except KeyboardInterrupt:
                print("\n^C — exiting.")
                break
            except Exception as e:
                print(f"❗ Error: {e}")
