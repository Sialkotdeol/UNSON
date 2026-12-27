"""Voice app: answers questions over HTTP on port 8000 (this laptop only). POST /ask {text, role, lang}."""
from functools import lru_cache

from aiohttp import web

from voice_app.brain import Brain, ROLES
from voice_app.meaning import load

MEANING = load()
brain = lru_cache(None)(lambda role: Brain(role, MEANING))


async def ask(req):
    d = await req.json()
    role = d.get("role", "event_host")
    if not (ROLES / f"{role}.yaml").is_file() or not role.replace("_", "").isalnum():
        return web.json_response({"error": "unknown role"}, status=404)
    return web.json_response(brain(role).answer(str(d["text"])[:400], d.get("lang")))


if __name__ == "__main__":
    app = web.Application()
    app.add_routes([web.post("/ask", ask), web.get("/", lambda r: web.json_response({"ok": True}))])
    web.run_app(app, host="127.0.0.1", port=8000, print=None)
