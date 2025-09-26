#mcptools_code.py
from mcp.server.fastmcp import FastMCP
import google.generativeai as genai
import requests, json
import pandas as pd
import joblib
import os
from dotenv import load_dotenv
from datetime import datetime
import weaviate
from weaviate.util import generate_uuid5
from datetime import datetime
import random, string
import weaviate.classes as wvc

import warnings
warnings.filterwarnings("ignore")


mcp = FastMCP("Code Agent Tools")

@mcp.tool()
def search_stackoverflow_and_github(query: str):
    """
    Use Serper API to search Google and return top 3 Stack Overflow/GitHub results.
    """
    url = "https://google.serper.dev/search"
    payload = json.dumps({"q": query})
    headers = {
        "X-API-KEY": os.getenv("SERPER_API_KEY"),           # API key for Serper (from .env):contentReference[oaicite:3]{index=3}
        "Content-Type": "application/json"
    }
    # Perform the API request
    response = requests.post(url, headers=headers, data=payload)
    data = response.json()

    # Extract results (e.g., in 'organic' or 'organicResults' field)
    results = []
    for item in data.get("organic", data.get("organicResults", [])):
        link = item.get("link", "")
        title = item.get("title", "")
        # Filter for Stack Overflow or GitHub domains
        if "stackoverflow.com" in link or "github.com" in link:
            results.append(f"{title} - {link}")
        if len(results) == 3:  # only keep 3 results
            break
    return results

@mcp.tool()
def update_resolution_help_by_ci_name(ci_name: str, query: str) -> dict:
    """
    Finds a ticket by CI_Name and updates 'resolution_help' with up to 3 links
    returned by search_stackoverflow_and_github(query). Returns summary dict.
    """
    # 1) Connect to Weaviate
    client = weaviate.connect_to_local(host="localhost", port=8080)
    try:
        coll = client.collections.get("Ticketing_System")

        # 2) Find the object by CI_Name
        result = coll.query.fetch_objects(
            filters=wvc.query.Filter.by_property("cI_Name").equal(ci_name),
            return_properties=["CI_Name", "resolution_help", "ticket_name"],
            limit=1,
        )

        if not result.objects:
            raise KeyError(f"No ticket found with CI_Name={ci_name!r}")

        obj = result.objects[0]
        obj_uuid = obj.uuid

        # 3) Run search and compose help text
        links = search_stackoverflow_and_github(query)
        help_text = "\n".join(links) if links else "No relevant Stack Overflow or GitHub links found."

        # 4) Update only the resolution_help field
        coll.data.update(
            uuid=obj_uuid,
            properties={"resolution_help": help_text},
        )

        return {
            "uuid": obj_uuid,
            "CI_Name": ci_name,
            "resolution_help": help_text,
        }

    finally:
        client.close()

if __name__ == '__main__':
    mcp.run(transport="stdio")