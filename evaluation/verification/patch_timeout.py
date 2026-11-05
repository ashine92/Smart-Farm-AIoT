with open('backend/app/agents/farm_agent.py', 'r', encoding='utf-8') as f:
    content = f.read()

target = "async with asyncio.timeout(3.0):"
replacement = "async with asyncio.timeout(8.0):"

if target in content:
    content = content.replace(target, replacement, 1)
    print("Replaced successfully")
else:
    print("Target not found")

with open('backend/app/agents/farm_agent.py', 'w', encoding='utf-8', newline='') as f:
    f.write(content)

