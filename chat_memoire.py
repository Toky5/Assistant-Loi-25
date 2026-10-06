import os 
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

MODEL = "openai/gpt-oss-20b"
MAX_HISTORY = 10
SYSTEM_PROMPT = "Tu reponds toujours en français, de facon concise."

def build_client() -> OpenAI:
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise ValueError("GROQ_API_KEY is not set in the environment variables.")
    return OpenAI(
        api_key=key,
        base_url="https://api.groq.com/openai/v1"
    )


class Conversation:
    def __init__(self, client: OpenAI, system_prompt: str = SYSTEM_PROMPT, max_history: int = MAX_HISTORY):
        self.client = client
        self.messages = [{"role": "system", "content": system_prompt}]
        self.max_history = max_history

    def _context(self) -> list:
        return [self.messages[0]] + self.messages[1:][-self.max_history:]

    def send(self, user_input: str) -> str:
        self.messages.append({"role": "user", "content": user_input})
        response = self.client.chat.completions.create(
            model=MODEL,
            messages=self._context()
        )
        reply = response.choices[0].message.content
        self.messages.append({"role": "assistant", "content": reply})
        return reply
        
    
def run_cli(conversation: Conversation) -> None:
    while True:
        user_input = input("\nToi : ")
        if user_input.lower() in ("quit", "exit"):
            break
        print(f"\nAssistant : {conversation.send(user_input)}")


if __name__ == "__main__":
    run_cli(Conversation(build_client()))