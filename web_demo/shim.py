"""Stands in for FastAPI inside the browser: keeps the same page functions and calls them directly."""
import inspect
import json
import re
import sys
import types


class HTTPException(Exception):
    def __init__(self, status_code, detail=""):
        self.status_code, self.detail = status_code, detail


class Router:
    def __init__(self, **_):
        self.routes = []

    def _add(self, method, path):
        pattern = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", path) + "$")

        def keep(f):
            self.routes.append((method, pattern, f))
            return f
        return keep

    def get(self, path):
        return self._add("GET", path)

    def post(self, path):
        return self._add("POST", path)

    def include_router(self, other):
        self.routes += other.routes

    def mount(self, *a, **k):
        pass

    add_middleware = mount


class BaseModel:
    def __init__(self, **given):
        for name, kind in inspect.get_annotations(type(self), eval_str=True).items():
            if name not in given and not hasattr(type(self), name):
                raise HTTPException(422, f"Missing: {name}")
            value = given.get(name, getattr(type(self), name, None))
            setattr(self, name, int(value) if kind is int else value)


def module(name, **items):
    m = sys.modules[name] = types.ModuleType(name)
    m.__dict__.update(items)


module("fastapi", FastAPI=Router, APIRouter=Router, HTTPException=HTTPException)
module("fastapi.responses", HTMLResponse=str)
module("fastapi.staticfiles", StaticFiles=lambda **k: None)
module("pydantic", BaseModel=BaseModel)


def call(app, method, path, query, body):
    """Returns (status, JSON text), as the server would."""
    try:
        for verb, pattern, f in app.routes:
            hit = pattern.match(path)
            if not hit or verb != method:
                continue
            given = {**json.loads(query or "{}"), **hit.groupdict()}
            args = {}
            for name, p in inspect.signature(f, eval_str=True).parameters.items():
                if isinstance(p.annotation, type) and issubclass(p.annotation, BaseModel):
                    args[name] = p.annotation(**json.loads(body or "{}"))
                else:
                    args[name] = p.annotation(given[name])
            return 200, json.dumps(f(**args), ensure_ascii=False, separators=(",", ":"), default=list)
        return 404, '{"detail":"Not found"}'
    except HTTPException as e:
        return e.status_code, json.dumps({"detail": e.detail})
