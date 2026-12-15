"""Entry points besides HTTP apps: MCP tools/resources/prompts, Celery tasks, Temporal activities and workflows, Prefect
flows, Django URL patterns (from ROOT_URLCONF, following include()) and Django REST Framework routers."""

from __future__ import annotations

import ast
import hashlib
from typing import TYPE_CHECKING

from .decls import BUILTINS, Graph, attribute_chain
from .modules import Module

if TYPE_CHECKING:
    from .routes import RouteFinder

MCP_TYPES = {"fastmcp.FastMCP", "fastmcp.server.FastMCP", "fastmcp.server.server.FastMCP", "mcp.server.fastmcp.FastMCP", "mcp.server.FastMCP"}
CELERY_TYPES = {"celery.Celery", "celery.app.Celery"}
MCP_KINDS = {"tool": "TOOL", "resource": "RESOURCE", "prompt": "PROMPT"}
PREFECT_FLOWS = {"prefect.flow", "prefect.flows.flow"}
DJANGO_PATHS = {"django.urls.path", "django.urls.re_path", "django.conf.urls.url"}
DJANGO_INCLUDE = {"django.urls.include", "django.conf.urls.include"}
# Methods a class-based view runs through as_view() and dispatch().
VIEW_METHODS = {"dispatch", "get", "post", "put", "patch", "delete", "head", "options", "get_queryset", "get_object", "get_context_data", "form_valid", "list", "retrieve", "create", "update", "partial_update", "destroy"}
DRF_ROUTERS = {"rest_framework.routers.DefaultRouter", "rest_framework.routers.SimpleRouter"}
DRF_ACTION = "rest_framework.decorators.action"
# SimpleRouter.routes: the HTTP methods of the list route (prefix/) and of the detail route (prefix/{lookup}/), and the
# viewset action each one runs.
DRF_LIST = {"get": "list", "post": "create"}
DRF_DETAIL = {"get": "retrieve", "put": "update", "patch": "partial_update", "delete": "destroy"}
DRF_STANDARD = frozenset([*DRF_LIST.values(), *DRF_DETAIL.values()])
HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
# Standard actions of DRF's own classes. A base class from outside the project that is not listed here may define any
# of them, so it counts as defining all of them: a route too many, never one missing.
DRF_PROVIDED: dict[str, frozenset[str]] = {
    "rest_framework.views.APIView": frozenset(),
    "rest_framework.generics.GenericAPIView": frozenset(),
    "rest_framework.viewsets.ViewSetMixin": frozenset(),
    "rest_framework.viewsets.ViewSet": frozenset(),
    "rest_framework.viewsets.GenericViewSet": frozenset(),
    "rest_framework.viewsets.ReadOnlyModelViewSet": frozenset({"list", "retrieve"}),
    "rest_framework.viewsets.ModelViewSet": DRF_STANDARD,
    "rest_framework.mixins.ListModelMixin": frozenset({"list"}),
    "rest_framework.mixins.CreateModelMixin": frozenset({"create"}),
    "rest_framework.mixins.RetrieveModelMixin": frozenset({"retrieve"}),
    "rest_framework.mixins.UpdateModelMixin": frozenset({"update", "partial_update"}),
    "rest_framework.mixins.DestroyModelMixin": frozenset({"destroy"}),
}


def _hash(node: ast.AST) -> str:
    return hashlib.sha1(ast.dump(node, include_attributes=False).encode()).hexdigest()[:16]


def _entry(key: str, module: Module, line: int, kind: str, anchors: list[int], inline: str) -> dict:
    return {"key": key, "file": module.file, "line": line, "kind": kind, "anchors": sorted(set(anchors)), "inline": inline}


def _strings(expr: ast.expr) -> list[str] | None:
    """The items of a list or tuple of string literals; None for anything else."""
    if not isinstance(expr, (ast.List, ast.Tuple)) or not all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in expr.elts):
        return None
    return [e.value for e in expr.elts if isinstance(e, ast.Constant)]


class MoreEntries:
    def __init__(self, graph: Graph, finder: RouteFinder):
        self.g = graph
        self.f = finder
        self.entries: list[dict] = []
        self.problems: list[dict] = []
        self.objects: dict[str, str] = {}  # "module.NAME" -> "mcp" | "celery" | "drf"
        self.registered: dict[str, list[tuple[Module, ast.Call]]] = {}  # DRF router -> its register() calls
        self.members: dict[str, list[int]] = {}  # class id -> its methods
        for i, d in enumerate(graph.decls):
            if d.owner:
                self.members.setdefault(d.owner, []).append(i)

    def find_objects(self) -> None:
        for module in self.g.modules.values():
            for stmt in module.tree.body if module.tree else []:
                if isinstance(stmt, (ast.Assign, ast.AnnAssign)) and isinstance(stmt.value, ast.Call):
                    q = self.f.qualified(module, stmt.value.func) or ""
                    kind = "mcp" if q in MCP_TYPES else "celery" if q in CELERY_TYPES else "drf" if q in DRF_ROUTERS else None
                    targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
                    if kind and len(targets) == 1 and isinstance(targets[0], ast.Name):
                        self.objects[f"{module.name}.{targets[0].id}"] = kind

    def kind_of(self, module: Module, expr: ast.expr) -> str | None:
        name = self.object_name(module, expr)
        return self.objects[name] if name else None

    def object_name(self, module: Module, expr: ast.expr) -> str | None:
        """The "module.NAME" of the object an expression refers to, through imports and re-exports."""
        name = self.f.qualified(module, expr)
        for _ in range(6):
            if name is None:
                return None
            if name in self.objects:
                return name
            owner, _, attr = name.rpartition(".")
            mod = self.g.modules.get(owner)
            if mod is None or attr not in mod.imports:
                return None
            name = mod.imports[attr]
        return None

    def decorators(self) -> None:
        for i, decl in enumerate(self.g.decls):
            node, module = decl.node, decl.module
            if isinstance(node, ast.ClassDef):
                self.workflow_class(i, node, module)
                continue
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                base = dec.func if isinstance(dec, ast.Call) else dec
                call = dec if isinstance(dec, ast.Call) else None
                named = self.f.string(module, self.f.kwarg(call, "name")) if call else None
                q = self.f.qualified(module, base) or ""
                if isinstance(base, ast.Attribute) and base.attr in MCP_KINDS and self.kind_of(module, base.value) == "mcp":
                    first = self.f.string(module, call.args[0]) if call and call.args else None
                    label = named or (first if base.attr == "resource" else None) or node.name
                    self.entries.append(_entry(f"{MCP_KINDS[base.attr]} {label}", module, dec.lineno, "tool", [i], _hash(dec)))
                elif (isinstance(base, ast.Attribute) and base.attr == "task" and self.kind_of(module, base.value) == "celery") or q in ("celery.shared_task", "celery.app.shared_task"):
                    self.entries.append(_entry(f"TASK {named or f'{module.name}.{node.name}'}", module, dec.lineno, "task", [i], _hash(dec)))
                elif q == "temporalio.activity.defn":
                    self.entries.append(_entry(f"ACTIVITY {named or node.name}", module, dec.lineno, "task", [i], _hash(dec)))
                elif q in PREFECT_FLOWS:
                    # Prefect runs flows (deployments, schedules); tasks run inside them and are reached through them.
                    # A flow's default name is its function name with hyphens, as Prefect names it.
                    self.entries.append(_entry(f"FLOW {named or node.name.replace('_', '-')}", module, dec.lineno, "task", [i], _hash(dec)))

    def workflow_class(self, i: int, node: ast.ClassDef, module: Module) -> None:
        for dec in node.decorator_list:
            base = dec.func if isinstance(dec, ast.Call) else dec
            if self.f.qualified(module, base) == "temporalio.workflow.defn":
                named = self.f.string(module, self.f.kwarg(dec, "name")) if isinstance(dec, ast.Call) else None
                # Temporal calls the run, signal and query methods: every method of the workflow class runs.
                methods = [j for j, d in enumerate(self.g.decls) if d.owner == self.g.decls[i].id]
                self.entries.append(_entry(f"WORKFLOW {named or node.name}", module, dec.lineno, "task", [i, *methods], _hash(dec)))

    def mcp_calls(self) -> None:
        """`mcp.add_tool(fn)` registrations anywhere in the project."""
        for module in self.g.modules.values():
            for node in ast.walk(module.tree) if module.tree else []:
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_tool" and node.args and self.kind_of(module, node.func.value) == "mcp":
                    anchors = self.g.resolve_expr(module, node.args[0])
                    name = self.f.string(module, self.f.kwarg(node, "name")) or (anchors and self.g.decls[anchors[0]].id.rsplit(".", 1)[-1]) or None
                    if name:
                        self.entries.append(_entry(f"TOOL {name}", module, node.lineno, "tool", anchors, _hash(node)))

    # --- Django ------------------------------------------------------------------------------------------------------

    def django(self) -> None:
        roots: dict[str, Module] = {}
        for module in self.g.modules.values():
            for stmt in module.tree.body if module.tree else []:
                if isinstance(stmt, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "ROOT_URLCONF" for t in stmt.targets):
                    name = self.f.string(module, stmt.value)
                    if name and name in self.g.modules:
                        roots[name] = self.g.modules[name]
        for root in sorted(roots.values(), key=lambda m: m.name):
            self.urlconf(root, "", (), [])

    def urlconf(self, module: Module, prefix: str, seen: tuple[str, ...], anchors: list[int]) -> None:
        if module.name in seen or module.tree is None:
            return
        for stmt in module.tree.body:
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target] if isinstance(stmt, (ast.AugAssign, ast.AnnAssign)) else []
            if not any(isinstance(t, ast.Name) and t.id == "urlpatterns" for t in targets):
                continue
            for el in self.url_list(stmt.value):
                router = self.router_urls(module, el)
                if router is not None:
                    self.drf_routes(router, prefix, anchors)
                elif isinstance(el, ast.Call) and (self.f.qualified(module, el.func) or "") in DJANGO_PATHS:
                    self.pattern(module, el, prefix, (*seen, module.name), anchors)

    @staticmethod
    def url_list(value: ast.expr | None) -> list[ast.expr]:
        """The parts of a urlpatterns value: the items of a list or tuple, or a value such as `router.urls`, and the
        parts of each side of a sum (`[path(…)] + router.urls`)."""
        if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add):
            return MoreEntries.url_list(value.left) + MoreEntries.url_list(value.right)
        if isinstance(value, (ast.List, ast.Tuple)):
            return [e.value if isinstance(e, ast.Starred) else e for e in value.elts]
        return [] if value is None else [value]

    def pattern(self, module: Module, call: ast.Call, prefix: str, seen: tuple[str, ...], anchors: list[int]) -> None:
        route = self.f.string(module, call.args[0]) if call.args else None
        view = call.args[1] if len(call.args) > 1 else self.f.kwarg(call, "view")
        if route is None or view is None:
            self.f.problem(module, call, "Django URL pattern with a route or view farol cannot read")
            return
        if isinstance(view, ast.Call) and (self.f.qualified(module, view.func) or "") in DJANGO_INCLUDE and view.args:
            target = view.args[0].elts[0] if isinstance(view.args[0], ast.Tuple) and view.args[0].elts else view.args[0]
            router = self.router_urls(module, target)
            if router is not None:
                self.drf_routes(router, prefix + route, anchors)
                return
            name = self.f.string(module, target)
            included = self.g.modules.get(name) if name else None
            if included is None and isinstance(target, ast.Name) and target.id in module.imports:
                included = self.g.modules.get(module.imports[target.id])
            if included is None:
                self.f.problem(module, call, "Django include() of a module farol cannot find")
                return
            self.urlconf(included, prefix + route, seen, anchors)
            return
        target = view.func.value if isinstance(view, ast.Call) and isinstance(view.func, ast.Attribute) and view.func.attr == "as_view" else view
        found = self.g.resolve_expr(module, target)
        for j in list(found):
            if self.g.decls[j].kind == "class":
                found += [k for k, d in enumerate(self.g.decls) if d.owner == self.g.decls[j].id and d.id.rsplit(".", 1)[-1] in VIEW_METHODS]
        path = "/" + (prefix + route).lstrip("^").rstrip("$")
        self.entries.append(_entry(f"ANY {path}", module, call.lineno, "http", found + anchors, _hash(call)))

    # --- Django REST Framework routers -------------------------------------------------------------------------------

    def drf_registrations(self) -> None:
        """`router.register(prefix, ViewSet)` calls anywhere in the project, by router."""
        for module in self.g.modules.values():
            for node in ast.walk(module.tree) if module.tree else []:
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "register":
                    router = self.object_name(module, node.func.value)
                    if router and self.objects[router] == "drf":
                        self.registered.setdefault(router, []).append((module, node))

    def router_urls(self, module: Module, expr: ast.expr) -> str | None:
        """The router of a `router.urls` expression."""
        if isinstance(expr, ast.Attribute) and expr.attr == "urls":
            router = self.object_name(module, expr.value)
            if router and self.objects[router] == "drf":
                return router
        return None

    def drf_routes(self, router: str, prefix: str, anchors: list[int]) -> None:
        """The routes DRF builds for each viewset of the router, under the URLconf prefix: the list and detail routes of
        the standard actions the viewset has, and those of its `@action` methods. Each route is anchored on its action
        method, the viewset's classes and its other methods (get_queryset, get_serializer_class, perform_create…: DRF
        calls them from the actions), not on the methods of the other routes."""
        decl = self.g.lookup(router)
        made = self.g.decls[decl[0]] if decl else None
        constructor = getattr(made.node, "value", None) if made else None
        slash = "/"
        if made and isinstance(constructor, ast.Call):
            # trailing_slash is also the first positional parameter of both routers: SimpleRouter(False). DRF adds the
            # slash when it is truthy; a value that is neither a literal nor a module constant gives URLs farol cannot
            # know, so the router's routes are a route farol cannot read (fail closed).
            trailing = self.f.kwarg(constructor, "trailing_slash") or (constructor.args[0] if constructor.args else None)
            if trailing is not None:
                value = self.f.constant(made.module, trailing)
                if value is None:
                    self.f.problem(made.module, constructor, "DRF router with a trailing_slash farol cannot read")
                    return
                slash = "/" if value.value else ""
        for module, call in self.registered.get(router, []):
            name_arg = call.args[0] if call.args else self.f.kwarg(call, "prefix")
            viewset = call.args[1] if len(call.args) > 1 else self.f.kwarg(call, "viewset")
            name = self.f.string(module, name_arg) if name_arg is not None else None
            found = [c for c in self.g.resolve_expr(module, viewset) if self.g.decls[c].kind == "class"] if viewset is not None else []
            # A viewset class imported from a package counts as a base class from outside the project does. Anything
            # else that is no project class (`make_viewset()`, a variable) has actions farol cannot know: fail closed.
            outside = self.outside(module, viewset) if viewset is not None and not found else None
            if name is None or not (found or outside):
                self.f.problem(module, call, "DRF router register() with a prefix or viewset farol cannot read")
                continue
            classes, methods, provided, lookup = self.viewset(found[0]) if found else ([], {}, DRF_PROVIDED.get(outside or "", DRF_STANDARD), "pk")
            actions = self.drf_actions(methods)
            routed = {k for *_, k in actions} | {methods[a] for a in DRF_STANDARD if a in methods}
            common = classes + [k for k in methods.values() if k not in routed] + anchors
            detail = f"/{{{lookup}}}"
            routes = [(verb, slash, action) for verb, action in DRF_LIST.items()] + [(verb, detail + slash, action) for verb, action in DRF_DETAIL.items()]
            for verb, tail, action in routes:
                if action in methods or action in provided:
                    self.drf_entry(module, call, prefix, name, verb, tail, common + ([methods[action]] if action in methods else []))
            for verb, on_detail, url_path, k in actions:
                self.drf_entry(module, call, prefix, name, verb, (detail if on_detail else "") + f"/{url_path}{slash}", [*common, k])

    def outside(self, module: Module, expr: ast.expr) -> str | None:
        """The dotted name an expression imports from outside the project (through re-exports), else None."""
        name = self.f.qualified(module, expr)
        for _ in range(6):
            if name is None:
                return None
            owner, _, attr = name.rpartition(".")
            mod = self.g.modules.get(owner)
            if mod is None:
                parts = name.split(".")
                return None if any(".".join(parts[:n]) in self.g.modules for n in range(1, len(parts))) else name
            name = mod.imports.get(attr)
        return None

    def drf_entry(self, module: Module, call: ast.Call, prefix: str, name: str, verb: str, tail: str, anchors: list[int]) -> None:
        # DRF drops the leading slash of the routes of an empty prefix (`register("", ViewSet)`).
        path = "/" + (prefix + (name + tail if name else tail.lstrip("/"))).lstrip("^")
        self.entries.append(_entry(f"{verb.upper()} {path}", module, call.lineno, "http", anchors, _hash(call)))

    def viewset(self, cls: int) -> tuple[list[int], dict[str, int], frozenset[str], str]:
        """A viewset class and its project base classes, their methods (the definition of each name Python's method
        resolution order finds first), the standard actions of its base classes outside the project, and its URL lookup
        (lookup_url_kwarg or lookup_field, else pk)."""
        classes = self.mro(cls)
        methods: dict[str, int] = {}
        provided: set[str] = set()
        lookups: dict[str, str] = {}
        for c in classes:
            decl = self.g.decls[c]
            node = decl.node
            if not isinstance(node, ast.ClassDef):
                continue
            for k in self.members.get(decl.id, []):
                methods.setdefault(self.g.decls[k].id.rsplit(".", 1)[-1], k)
            for stmt in node.body:
                # DRF reads the class attribute, so `lookup_field: str = "slug"` counts as well as `lookup_field = "slug"`.
                target = stmt.targets[0] if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 else stmt.target if isinstance(stmt, ast.AnnAssign) else None
                value = stmt.value if isinstance(stmt, (ast.Assign, ast.AnnAssign)) else None
                if isinstance(target, ast.Name) and target.id in ("lookup_url_kwarg", "lookup_field") and value is not None:
                    lookups.setdefault(target.id, self.f.string(decl.module, value) or "")
            for base in node.bases:
                if self.project_class(decl.module, base) is None and not (isinstance(base, ast.Name) and base.id in BUILTINS):
                    provided |= DRF_PROVIDED.get(self.f.qualified(decl.module, base) or "", DRF_STANDARD)
        return classes, methods, frozenset(provided), lookups.get("lookup_url_kwarg") or lookups.get("lookup_field") or "pk"

    def project_class(self, module: Module, expr: ast.expr) -> int | None:
        return next((c for c in self.g.resolve_expr(module, expr) if self.g.decls[c].kind == "class"), None)

    def mro(self, cls: int, seen: tuple[int, ...] = ()) -> list[int]:
        """A class and its project base classes in Python's method resolution order (C3). Neither a breadth-first nor a
        depth-first walk of the bases follows it once a class has several: for `class V(A, B)`, Python looks in A, Base,
        B when only A derives from Base, and in A, B, Base when both do. Classes outside the project are left out: farol
        does not see their bases."""
        decl = self.g.decls[cls]
        bases = [b for b in (self.project_class(decl.module, e) for e in getattr(decl.node, "bases", [])) if b is not None and b not in (*seen, cls)]
        seqs = [self.mro(b, (*seen, cls)) for b in bases] + [bases]
        out = [cls]
        while seqs := [s for s in seqs if s]:
            # The first head that is in no other tail. Python rejects a class where there is none; any order does then.
            head = next((s[0] for s in seqs if not any(s[0] in t[1:] for t in seqs)), seqs[0][0])
            out.append(head)
            seqs = [[c for c in s if c != head] for s in seqs]
        return out

    def drf_actions(self, methods: dict[str, int]) -> list[tuple[str, bool, str, int]]:
        """Routes of the `@action` methods and of the `@<action>.mapping.<method>` methods of a viewset: (HTTP method,
        on the detail route, url_path, method)."""
        out: list[tuple[str, bool, str, int]] = []
        urls: dict[str, tuple[bool, str]] = {}
        for name, k in methods.items():
            decl = self.g.decls[k]
            for dec in getattr(decl.node, "decorator_list", []):
                if not isinstance(dec, ast.Call) or self.f.qualified(decl.module, dec.func) != DRF_ACTION:
                    continue
                args = dict(zip(("methods", "detail", "url_path"), dec.args)) | {kw.arg: kw.value for kw in dec.keywords if kw.arg}
                on_detail = args.get("detail")
                url_path = self.f.string(decl.module, args["url_path"]) if "url_path" in args else name
                # DRF's action() lowercases each item of any iterable of names; a list or tuple of literals can be read.
                verbs = ["get"] if "methods" not in args else _strings(args["methods"])
                if not isinstance(on_detail, ast.Constant) or not isinstance(on_detail.value, bool) or not url_path or not verbs:
                    self.f.problem(decl.module, dec, "DRF @action with a detail, url_path or methods farol cannot read")
                    continue
                urls[name] = (on_detail.value, url_path)
                out += [(verb.lower(), on_detail.value, url_path, k) for verb in verbs]
        for k in methods.values():
            for dec in getattr(self.g.decls[k].node, "decorator_list", []):
                chain = attribute_chain(dec)
                if chain and len(chain) == 3 and chain[0] in urls and chain[1] == "mapping" and chain[2] in HTTP_METHODS:
                    out.append((chain[2], *urls[chain[0]], k))
        return out


def find_more_entries(graph: Graph, finder: RouteFinder) -> tuple[list[dict], list[dict]]:
    more = MoreEntries(graph, finder)
    more.find_objects()
    more.drf_registrations()
    more.decorators()
    more.mcp_calls()
    more.django()
    return more.entries, more.problems
