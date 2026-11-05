with open('backend/app/mcp/core/tool_registry.py', 'r', encoding='utf-8') as f:
    content = f.read()

target = "        handler = self._handlers.get(name)\n        tool = self._tools.get(name)\n\n        if handler is None or tool is None:"
target_crlf = "        handler = self._handlers.get(name)\r\n        tool = self._tools.get(name)\r\n\r\n        if handler is None or tool is None:"

alias_code = """        handler = self._handlers.get(name)
        tool = self._tools.get(name)

        if handler is None or tool is None:
            for k in self._tools.keys():
                if k.replace(".", "_").replace("-", "_") == name:
                    handler = self._handlers.get(k)
                    tool = self._tools.get(k)
                    name = k
                    break

        if handler is None or tool is None:"""

if target_crlf in content:
    content = content.replace(target_crlf, alias_code.replace("\n", "\r\n"), 1)
    print("Replaced CRLF")
elif target in content:
    content = content.replace(target, alias_code, 1)
    print("Replaced LF")
else:
    print("Target not found")

with open('backend/app/mcp/core/tool_registry.py', 'w', encoding='utf-8', newline='') as f:
    f.write(content)

