#mcptools_diagnostic.py
from mcp.server.fastmcp import FastMCP
import google.generativeai as genai
import requests, json
import pandas as pd
import joblib
import os
from dotenv import load_dotenv, find_dotenv
from datetime import datetime
import weaviate
from weaviate.util import generate_uuid5
from datetime import datetime
import random, string
import weaviate.classes as wvc
import pickle
import warnings
warnings.filterwarnings("ignore")
import sys
import os
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

mcp = FastMCP("Diagnostic Agent Tools")

@mcp.tool()
def predict_priority(impact: int, urgency: int, category: str, ci_cat: str) -> str:
    """Predict ticket priority - Minimal version"""
    
    impact = int(impact)
    urgency = int(urgency)
    category = str(category)
    ci_cat = str(ci_cat)
    
    score = impact * urgency
    
    if score <= 4:
        result = 'Low Priority'
    elif score <= 9:
        result = 'Medium Priority' 
    elif score <= 16:
        result = 'High Priority'
    else:
        result = 'Critical Priority'
    
    if category.lower() == 'incident' and score >= 12:
        result = 'Critical Priority'
    elif category.lower() == 'problem' and score >= 15:
        result = 'Critical Priority'
    
    return result

@mcp.tool()
def get_latest_tickets_client(
    index_name: str = "Ticketing_System",
    k: int = 5
):
    """
    Fetch all tickets, sort by open_Time in Python,
    and return the top k.
    """
    client = weaviate.connect_to_local(host="localhost", port=8080)
    if not client.is_ready():
        raise ConnectionError("Weaviate not ready")
    coll = client.collections.get(index_name)

    # pull everything
    objs = list(coll.iterator())

    # parse open_Time and sort descending
    def parse_time(o):
        ts = o.properties.get("open_Time") or ""
        try:
            return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return datetime.min

    objs.sort(key=parse_time, reverse=True)

    # extract the top k
    latest = []
    for obj in objs[:k]:
        p = obj.properties
        latest.append({
            "ticket_name":    p.get("ticket_name"),
            "cI_Subcat":      p.get("cI_Subcat"),
            "category":       p.get("category"),
            "open_Time":      p.get("open_Time"),
            "resolution_hrs": p.get("resolution_hrs"),
            "resolution_help":p.get("resolution_help"),
        })
    return latest

@mcp.tool()
def retrieve_by_ticket_priority_vector(
    query_text: str,
    index_name: str = "Ticketing_System",
    embedding_model: str = "models/text-embedding-004"
) -> dict:
    """
    Returns up to `limit` ticket objects most similar to `query_text`
    along the 'ticket_priority_vector'.
    """
    load_dotenv(find_dotenv())
    # 1) configure Gemini embeddings
    genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

    # 2) connect to local Weaviate
    client = weaviate.connect_to_local(host="localhost", port=8080)

    # 3) verify the class exists
    if not client.collections.exists(index_name):
        raise KeyError(f"Index {index_name!r} does not exist.")
    coll = client.collections.get(index_name)

    # 4) embed the query
    emb = genai.embed_content(model=embedding_model, content=query_text)["embedding"]

    # 5) perform the near_vector search
    resp = coll.query.near_vector(
        emb,
        limit=5,
        target_vector="ticket_priority_vector",
        certainty=0.7
    )

    # 6) close the connection
    client.close()

    # 7) return only the properties for each hit
    return {"results": [obj.properties for obj in resp.objects]}

@mcp.tool()
def average_resolution_time(query_text: str) -> dict:
    """
    Calculates the average resolution_hrs for the top 5 most similar tickets.
    """
    results = retrieve_by_ticket_priority_vector(query_text)["results"]

    # Extract resolution_hrs values
    hours = [ticket["resolution_hrs"] for ticket in results if "resolution_hrs" in ticket]

    if not hours:
        return {"average_resolution_hrs": None}

    avg_hours = sum(hours) / len(hours)

    return {"average_resolution_hrs": avg_hours}

@mcp.tool()
def add_ticket(ticket_name: str,
               CI_Cat: str,
               Category: str = "incident",
               CI_Subcat: str = "Server Based Application",
               impact: int = 3,
               priority: int = 3,
               urgency: int = 3) -> dict:
    """
    Adds a new ticket to Weaviate and vectorizes using Gemini embeddings.
    """
    load_dotenv(find_dotenv())
    # 1) Configure Gemini API and model
    genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
    EMBED_MODEL = "models/text-embedding-004"

    # 2) Connect to local Weaviate
    client = weaviate.connect_to_local(host="localhost", port=8080)

    # 3) Get the collection
    coll = client.collections.get("Ticketing_System")

    CI_Name = "".join(random.choices(string.ascii_uppercase, k=3)) + \
              "".join(random.choices(string.digits, k=6))

    # 4) Prepare properties
    props = {
        "CI_Name": CI_Name,
        "CI_Cat": CI_Cat,
        "CI_Subcat": CI_Subcat,
        "Impact": impact,
        "Urgency": urgency,
        "Priority": priority,
        "number_cnt": 0,
        "Category": Category,
        "No_of_Reassignments": 0,
        "Open_Time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "No_of_Related_Interactions": 0,
        "resolution_hrs": 0,
        "ticket_name": ticket_name,
        "resolution_help": "N/A"
    }

    # 5) Combine fields for vectorization
    combined = " ".join([ticket_name, CI_Cat, CI_Subcat, Category])

    # 6) Create embedding
    emb = genai.embed_content(model=EMBED_MODEL, content=combined)["embedding"]

    # 7) Generate UUID
    uuid = generate_uuid5(ticket_name)

    # 8) Upsert into Weaviate
    coll.data.insert(
        properties=props,
        uuid=uuid,
        vector={"ticket_priority_vector": emb}
    )

    # 9) Close connection
    client.close()

    # 10) Print and return the inserted ticket
    print("Added ticket:", props)
    return props

# Adding test
if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--stdio":
        mcp.run(transport="stdio")
    else:
        # Test mode - run a quick test
        print("Testing predict_priority...")
        result = predict_priority(2, 4, 'incident', 'application')
        print(f"Result: {result}")