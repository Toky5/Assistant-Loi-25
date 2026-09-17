import os
import json
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

MODEL = "openai/gpt-oss-20b"
SYSTEM_PROMPT = "Tu reponds toujours en français, de facon concise."


def build_client() -> OpenAI:
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise ValueError("GROQ_API_KEY absente — verifie ton .env")
    return OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1")


# ---------- 1. Le tool : une fonction Python ordinaire ----------

def get_weather(city: str) -> str:
    data = {"Montréal": "-5°C, neige", "Paris": "12°C, pluie"}
    return data.get(city, "Ville inconnue")

def calculate(expression: str) -> str:
    try:
        return str(eval(expression, {"__builtins__": {}}))
    except Exception as e:
        return f"Erreur: {e}"


# ---------- 2. Sa notice, destinee au modele ----------

TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Donne la meteo actuelle d'une ville",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "Le nom de la ville"}
                },
                "required": ["city"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "Calcule une expression mathematique",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "L'expression mathematique à calculer"}
                },
                "required": ["expression"],
            },
        },#
    }
]

# ---------- 3. La table qui traduit un nom en fonction ----------

TOOL_FUNCTIONS = {"get_weather": get_weather, "calculate": calculate}


class Agent:
    def __init__(self, client: OpenAI):
        self.client = client
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    def send(self, user_input: str) -> str:
        self.messages.append({"role": "user", "content": user_input})

        for _ in range(5):
            response = self.client.chat.completions.create(
                model=MODEL,
                messages=self.messages,
                tools=TOOLS_SCHEMA,
                parallel_tool_calls=False,
            )
            message = response.choices[0].message
            for m in self.messages:
                role = m["role"] if isinstance(m, dict) else m.role
            print(f"   > {role}")
            self.messages.append(message)

            if not message.tool_calls:
                return message.content

            for call in message.tool_calls:
                name = call.function.name
                try:
                    args = json.loads(call.function.arguments)
                except json.JSONDecodeError:
                    result = f"Erreur: arguments invalides pour {name}"
                else:
                    func = TOOL_FUNCTIONS.get(name)
                    if func is None:
                        result = f"Erreur : tool '{name}' inexistant. Disponibles : {list(TOOL_FUNCTIONS)}"
                    else:
                        try: 
                            result = func(**args)
                        except Exception as e:
                            result = f"Erreur lors de l'appel de {name}: {e}"
                print(f"  [tool] {name}({args if 'args' in dir() else '?'}) -> {result}") 

                self.messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": str(result),
                })           

        return "Trop de tours, abandon."


def run_cli(agent: Agent) -> None:
    while True:
        user_input = input("\nToi : ")
        if user_input.lower() in ("quit", "exit"):
            break
        print(f"\nAssistant : {agent.send(user_input)}")


if __name__ == "__main__":
    run_cli(Agent(build_client()))