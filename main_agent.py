#main_agent.py
import os
import sys
import boto3
import warnings
warnings.filterwarnings("ignore")

from strands import Agent
from strands.models import BedrockModel
from strands import tool
from dotenv import load_dotenv, find_dotenv
from strands.tools.mcp import MCPClient
from mcp import stdio_client, StdioServerParameters

# Load environment variables
load_dotenv(find_dotenv())
AWS_REGION = os.getenv("AWS_REGION", "us-west-2")
AWS_ACCESS_KEY = os.getenv("AWS_ACCESS_KEY")
AWS_SECRET_KEY = os.getenv("AWS_SECRET_KEY")
BEDROCK_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "us.anthropic.claude-3-7-sonnet-20250219-v1:0")

# Bedrock Session/Model setup
session = boto3.Session(
    region_name=AWS_REGION,
    aws_access_key_id=AWS_ACCESS_KEY,
    aws_secret_access_key=AWS_SECRET_KEY,
)

bedrock_model = BedrockModel(
    boto_session=session,
    model_config={
        "model_id": BEDROCK_MODEL_ID,
        "max_tokens": 300,
        "temperature": 0.2,
        "cache_prompt": "default",
        "cache_tools": "default"
    },
)

# Global variables to hold the agents
diagnostic_agent_instance = None
code_agent_instance = None

def initialize_agents():
    """Initialize both agents with their MCP clients"""
    global diagnostic_agent_instance, code_agent_instance
    
    # Initialize Diagnostic Agent
    diagnostic_system_prompt = """
    You are a diagnostic agent that predicts ticket priority and retrieves information about tickets.
    You can use the following tools:
    1. `predict_priority`: Predicts the priority of a ticket based on its description.
    2. `get_latest_tickets_client`: Retrieves the latest tickets from the ticketing system.
    3. `retrieve_by_ticket_priority_vector`: Retrieves tickets similar to a given query based on their priority vector.
    4. `average_resolution_time`: Calculates the average resolution time for tickets similar to a given query.
    5. `add_ticket`: Adds a new ticket to the ticketing system."""
    
    diagnostic_bedrock_model = BedrockModel(
        boto_session=session,
        model_config={
            "model_id": "us.amazon.nova-pro-v1:0",
            "max_tokens": 250,
            "temperature": 0.1,
            "cache_prompt": "default",
            "cache_tools": "default"    
        }
    )
    
    diagnostic_server_path = os.path.abspath("mcptools_diagnostic.py")
    diagnostic_mcp_client = MCPClient(lambda: stdio_client(
        StdioServerParameters(
            command=sys.executable,  
            args=["-u", diagnostic_server_path, "--stdio"],
            cwd=os.path.dirname(diagnostic_server_path) 
        )))
    
    diagnostic_mcp_client.__enter__()
    diagnostic_tools = diagnostic_mcp_client.list_tools_sync()
    _excluded = {"search_stackoverflow_and_github", "update_resolution_help_by_ci_name"}
    d_tools = [
    t for t in diagnostic_tools
    if (getattr(t, "name", t.get("name") if isinstance(t, dict) else None) not in _excluded)]
    
    diagnostic_agent_instance = Agent(model=diagnostic_bedrock_model, tools=d_tools, system_prompt=diagnostic_system_prompt)
    
    # Initialize Code Agent
    code_system_prompt = (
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
    
    code_bedrock_model = BedrockModel(
        boto_session=session,
        model_config={
            "model_id": BEDROCK_MODEL_ID,
            "max_tokens": 200,
            "temperature": 0.2,
        },
    )
    
    code_server_path = os.path.abspath("mcptools_code.py")
    code_mcp_client = MCPClient(lambda: stdio_client(
        StdioServerParameters(
            command=sys.executable,
            args=["-u", code_server_path, "--stdio"],
            cwd=os.path.dirname(code_server_path),
        ))
    )
    
    code_mcp_client.__enter__()
    code_tools = code_mcp_client.list_tools_sync()
    _excluded = {"predict_priority", "get_latest_tickets_client", "retrieve_by_ticket_priority_vector", "average_resolution_time", "add_ticket"}
    c_tools = [
    t for t in code_tools
    if (getattr(t, "name", t.get("name") if isinstance(t, dict) else None) not in _excluded)]
    
    code_agent_instance = Agent(model=code_bedrock_model, tools=c_tools, system_prompt=code_system_prompt)

@tool()
def diagnostic_assistant(query: str) -> str:
    """Diagnostic agent that predicts ticket priority and retrieves information."""
    if diagnostic_agent_instance is None:
        return "Error: Diagnostic agent not initialized"
    response = diagnostic_agent_instance(query)
    return str(response)

@tool()
def code_assistant(query: str) -> str:
    """Code assistant that searches SO/GitHub and updates resolution_help by CI_Name."""
    if code_agent_instance is None:
        return "Error: Code agent not initialized"
    response = code_agent_instance(query)
    return str(response)

# System prompt for the main personal assistant
system_prompt = """
You are a Personal Assistant with access to specialized agents and tools to assist users comprehensively.

Your available tools:
1. `diagnostic_assistant` - For ticket management, priority prediction, and ticketing system operations
2. `code_assistant` - For coding help, debugging, Stack Overflow/GitHub searches, and technical resolutions

Usage Guidelines:
- Use `diagnostic_assistant` for:
  • Predicting ticket priority based on Impact, Urgency, Category, CI_Cat
  • Retrieving latest tickets or similar tickets
  • Calculating average resolution times
  • Adding new tickets to the system

- Use `code_assistant` for:
  • Debugging code issues and API errors
  • Searching for solutions on Stack Overflow and GitHub
  • Providing step-by-step fixes with code snippets
  • Updating ticket resolution help with technical solutions

- For complex requests, you can use both tools in sequence
- Always provide clear, actionable responses
- When using tools, explain what you're doing and why
- Cite sources when providing technical solutions

Remember: You're an intelligent coordinator that uses the right tool for the task at hand.
"""

def main():
    """Main function to run the Personal Assistant"""
    
    # Initialize the specialized agents first
    print("Initializing agents...")
    initialize_agents()
    print("Agents initialized successfully!")
    print()
    
    # Create the main agent with both diagnostic and code tools
    tools = [diagnostic_assistant, code_assistant]
    personal_assistant_agent = Agent(
        model=bedrock_model, 
        tools=tools, 
        system_prompt=system_prompt
    )
    
    # Display welcome banner
    print("=" * 70)
    print("🤖  WELCOME TO YOUR PERSONAL ASSISTANT  🤖")
    print("=" * 70)
    print()
    print("I'm your intelligent coordinator with access to:")
    print()
    print("🧩  DIAGNOSTIC CAPABILITIES:")
    print("   • Predict ticket priority")
    print("   • Retrieve and analyze tickets")
    print("   • Calculate resolution times")
    print("   • Add new tickets")
    print()
    print("🧰  CODE ASSISTANCE CAPABILITIES:")
    print("   • Debug code issues")
    print("   • Search Stack Overflow & GitHub")
    print("   • Provide technical solutions")
    print("   • Update ticket resolutions")
    print()
    print("💡  USAGE TIPS:")
    print("   • Be specific about your needs")
    print("   • For tickets: include Impact, Urgency, Category, CI_Cat when possible")
    print("   • For code: paste exact error messages or API calls")
    print("   • I can handle complex requests using multiple tools")
    print()
    print("📝  EXAMPLE REQUESTS:")
    print('   • "Predict priority for: Impact=2, Urgency=3, Category=incident"')
    print('   • "Debug this Python error: AttributeError in pandas DataFrame"')
    print('   • "Find similar tickets to: API timeout in payment service"')
    print('   • "How do I fix AWS S3 connection timeout in Python?"')
    print()
    print("⌨️   Type 'exit', 'quit', or 'bye' to quit anytime.")
    print("=" * 70)
    print()
    
    # Main interaction loop
    while True:
        try:
            user_input = input("🧑‍💻  You: ").strip()
            
            if not user_input:
                print("   💬  Please enter a message or type 'exit' to quit.")
                continue
            
            if user_input.lower() in {"exit", "quit", "bye", "goodbye"}:
                print()
                print("=" * 50)
                print("👋  Thanks for using Personal Assistant!")
                print("✅  Have a productive day!")
                print("=" * 50)
                break
            
            print("🤖  Assistant: ", end="")
            
            # Get response from the personal assistant agent
            response = personal_assistant_agent(user_input)
            print(response)
            print()
            
        except KeyboardInterrupt:
            print("\n")
            print("=" * 40)
            print("👋  Goodbye! (Ctrl+C detected)")
            print("=" * 40)
            break
        except Exception as e:
            print(f"❗  Error: {e}")
            print("   Please try again or contact support if the issue persists.")
            print()

if __name__ == "__main__":
    main()
