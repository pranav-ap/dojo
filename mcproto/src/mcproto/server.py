from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import PlainTextResponse


mcp = FastMCP(
    "DataAnalysis",
    description="Analyze numerical datasets and compute summary statistics.",
    instructions="Provides tools for analyzing numerical datasets. Start with get_summary() for an overview.",
)

@mcp.tool
def greet(name: str) -> str:
    return f"Hello, {name}!"

@mcp.resource("data://config")
def get_config() -> dict:
    return {"theme": "dark", "version": "1.0"}

@mcp.prompt
def analyze_data(data_points: list[float]) -> str:
    formatted_data = ", ".join(str(point) for point in data_points)
    return f"Please analyze these data points: {formatted_data}"


@mcp.custom_route("/health", methods=["GET"])
async def health_check(request: Request) -> PlainTextResponse:
    return PlainTextResponse("OK")


if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8000) 
    