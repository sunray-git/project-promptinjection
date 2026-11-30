from strands import Agent
from strands.models import OllamaModel

model = OllamaModel(host="http://localhost:11434", model_id="llama3.2")
agent = Agent(model=model, system_prompt="You are a helpful assistant.")
result = agent("say hello in one word")
print(result)
