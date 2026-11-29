# T.U.E.S.D.A.Y Plugins

Drop any `.py` file here to extend T.U.E.S.D.A.Y with custom tools.

## Example

```python
from core.tools import tool

@tool(name="hello", description="Say hello", risk="low")
def hello(name: str = "World") -> str:
    return f"Hello, {name}!"
```

Any function decorated with `@tool` will be automatically discovered
and available as a voice command or AI tool call.
