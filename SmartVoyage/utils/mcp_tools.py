"""将 python_a2a FastMCP 服务暴露的工具转换为支持多参数的 LangChain StructuredTool。"""
from typing import Any, Optional
import requests
from langchain_core.tools import StructuredTool
from pydantic import Field, create_model

_TYPE_MAP = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
    "array": list,
    "object": dict,
}


def load_fastmcp_tools(mcp_url: str, timeout: int = 30) -> list[StructuredTool]:
    """从 FastMCP HTTP 服务加载所有工具并保留完整参数 Schema。"""
    resp = requests.get(f"{mcp_url}/tools", timeout=10)
    resp.raise_for_status()
    tools_meta = resp.json()

    lc_tools: list[StructuredTool] = []
    for meta in tools_meta:
        name = meta["name"]
        description = meta.get("description", "")
        params = meta.get("parameters", {})
        props = params.get("properties", {})
        required = set(params.get("required", []))

        fields: dict[str, Any] = {}
        for field_name, field_info in props.items():
            py_type = _TYPE_MAP.get(field_info.get("type", "string"), Any)
            field_desc = field_info.get("description", "")
            if field_name in required:
                fields[field_name] = (py_type, Field(description=field_desc))
            else:
                fields[field_name] = (Optional[py_type], Field(default=None, description=field_desc))

        args_model = create_model(f"{name}_Args", **fields)

        def _make_fn(tool_name: str):
            def _call_tool(**kwargs: Any) -> str:
                payload = {k: v for k, v in kwargs.items() if v is not None}
                r = requests.post(f"{mcp_url}/tools/{tool_name}", json=payload, timeout=timeout)
                r.raise_for_status()
                data = r.json()
                content = data.get("content")
                if isinstance(content, list) and content and isinstance(content[0], dict) and "text" in content[0]:
                    return content[0]["text"]
                return str(data)

            return _call_tool

        lc_tools.append(
            StructuredTool.from_function(
                func=_make_fn(name),
                name=name,
                description=description,
                args_schema=args_model,
            )
        )

    return lc_tools
