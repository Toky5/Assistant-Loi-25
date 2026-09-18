import os
import requests
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver

load_dotenv()
CONFIG = {"configurable": {"thread_id": "conversation-1"}}

model = ChatOpenAI(
    model="openai/gpt-oss-20b",
    api_key=os.getenv("GROQ_API_KEY"),
    base_url="https://api.groq.com/openai/v1",
)


def get_weather(city: str) -> str:
    """Donne la météo actuelle d'une ville."""
    geo = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": city, "count": 1, "language": "fr"},
        timeout=10,
    ).json()
    if not geo.get("results"):
        return f"Ville introuvable : {city}"
    p = geo["results"][0]
    data = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={"latitude": p["latitude"], "longitude": p["longitude"],
                "current": "temperature_2m,wind_speed_10m"},
        timeout=10,
    ).json()
    c = data["current"]
    return f"{p['name']} : {c['temperature_2m']}°C, vent {c['wind_speed_10m']} km/h"


agent = create_agent(
    model,
    tools=[get_weather],
    system_prompt="Tu reponds toujours en français, de facon concise.",
    checkpointer = InMemorySaver(),
)




if __name__ == "__main__":

    for chunk in agent.stream(
        {"messages": [{"role": "user", "content": "Quelle météo à Montréal ?"}]},
        CONFIG,
        stream_mode="updates",
    ):
        print(chunk)
    print("\n--- test de la mémoire ---")
    result = agent.invoke({
        "messages": [{"role": "user", "content": "Et il fait quel vent là-bas ?"}]
    }, CONFIG)
    print(result["messages"][-1].content)