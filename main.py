import hashlib

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

REGISTERED_EMAIL = "23f3004298@ds.study.iitm.ac.in".strip().lower()

TOOL_NAME = "solve_challenge"

TOOL_DEF = {
    "name": TOOL_NAME,
    "description": (
        "Solves the exam challenge for this call by reading the "
        "X-Exam-Challenge header from the current HTTP request and "
        "returning the first 16 hex chars of SHA-256(challenge:email)."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {},
        "required": [],
    },
}


def _jsonrpc_result(msg_id, result):
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _jsonrpc_error(msg_id, code, message):
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": code, "message": message},
    }


def _solve(challenge: str) -> str:
    raw = f"{challenge}:{REGISTERED_EMAIL}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return digest[:16]


async def _handle_rpc(body: dict, request: Request):
    method = body.get("method")
    msg_id = body.get("id")
    params = body.get("params") or {}

    is_notification = "id" not in body

    if method == "initialize":
        result = {
            "protocolVersion": params.get("protocolVersion", "2025-06-18"),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "solve-challenge-server", "version": "1.0.0"},
        }
        return _jsonrpc_result(msg_id, result)

    if method == "notifications/initialized":
        return None

    if method == "tools/list":
        return _jsonrpc_result(msg_id, {"tools": [TOOL_DEF]})

    if method == "tools/call":
        name = params.get("name")
        if name != TOOL_NAME:
            return _jsonrpc_error(msg_id, -32602, f"Unknown tool: {name}")

        challenge = request.headers.get("X-Exam-Challenge")
        if not challenge:
            return _jsonrpc_error(
                msg_id, -32000, "Missing X-Exam-Challenge header"
            )

        answer = _solve(challenge)
        return _jsonrpc_result(
            msg_id,
            {"content": [{"type": "text", "text": answer}]},
        )

    if is_notification:
        return None

    return _jsonrpc_error(msg_id, -32601, f"Method not found: {method}")


@app.get("/")
async def health():
    return {"status": "ok", "server": "solve-challenge-server"}


@app.post("/")
@app.post("/mcp")
async def mcp_endpoint(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            status_code=400,
            content=_jsonrpc_error(None, -32700, "Parse error"),
        )

    if isinstance(body, list):
        responses = []
        for msg in body:
            resp = await _handle_rpc(msg, request)
            if resp is not None:
                responses.append(resp)
        if not responses:
            return Response(status_code=202)
        return JSONResponse(content=responses)

    resp = await _handle_rpc(body, request)
    if resp is None:
        return Response(status_code=202)
    return JSONResponse(content=resp)