#!/usr/bin/env python3
"""Quick test to check DashScope token usage in LLM responses."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

from config import config
from langchain_openai import ChatOpenAI

llm = ChatOpenAI(
    model=config.OPENAI_MODEL,
    temperature=0.1,
    streaming=False,
    max_tokens=10,
    openai_api_key=config.OPENAI_API_KEY,
    openai_api_base=config.OPENAI_BASE_URL,
)

resp = llm.invoke([{'role': 'user', 'content': 'say hi'}])
print('response_metadata keys:', list(resp.response_metadata.keys()) if resp.response_metadata else 'None')

rm = resp.response_metadata
if 'token_usage' in rm:
    print('token_usage:', rm['token_usage'])
if 'usage' in rm:
    print('usage:', rm['usage'])

print('usage_metadata:', resp.usage_metadata)

# Also test streaming
print('\n--- Streaming test ---')
total_tokens = 0
for chunk in llm.stream([{'role': 'user', 'content': 'say hello in 5 words'}]):
    if hasattr(chunk, 'usage_metadata') and chunk.usage_metadata:
        print('stream chunk usage:', chunk.usage_metadata)
    rm2 = chunk.response_metadata if hasattr(chunk, 'response_metadata') else {}
    if 'token_usage' in rm2:
        print('stream chunk token_usage:', rm2['token_usage'])
