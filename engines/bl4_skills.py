"""Read and edit Borderlands 4 skill graphs on a character save."""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

CATALOG = Path(__file__).with_name("data") / "bl4_skill_nodes.json"


@lru_cache(maxsize=1)
def catalog() -> dict[str, Any]:
    if not CATALOG.is_file():
        return {"graphs": []}
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def _graphs(data: dict[str, Any]) -> list[dict[str, Any]]:
    progression = data.setdefault("progression", {})
    graphs = progression.get("graphs")
    if not isinstance(graphs, list):
        graphs = []
        progression["graphs"] = graphs
    return graphs


def _same(left: Any, right: Any) -> bool:
    return str(left or "").casefold() == str(right or "").casefold()


def _skill_graph(name: Any) -> bool:
    low = str(name or "").casefold()
    return low.startswith("progress") and "specialization" not in low


def _node_kind(node: dict[str, Any]) -> str:
    if "is_activated" in node and "points_spent" not in node:
        return "toggle"
    return "rank"


def _node_rank(node: dict[str, Any]) -> int:
    if _node_kind(node) == "toggle":
        return 1 if node.get("is_activated") else 0
    return int(node.get("points_spent") or 0)


def _find_graph(graphs: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    return next((graph for graph in graphs if isinstance(graph, dict) and _same(graph.get("name"), name)), None)


def _find_node(nodes: list[Any], name: str) -> dict[str, Any] | None:
    return next((node for node in nodes if isinstance(node, dict) and _same(node.get("name"), name)), None)


def _catalog_graph(name: str) -> dict[str, Any]:
    return next((graph for graph in catalog().get("graphs") or [] if _same(graph.get("name"), name)), {})


def _maximum(kind: str, info: dict[str, Any], rank: int) -> int:
    if kind == "toggle":
        return 1
    catalog_max = int(info.get("max") or 0)
    return max(catalog_max or 5, rank)


def read_skills(data: dict[str, Any], raw: bytes) -> dict[str, Any]:
    klass = str((data.get("state") or {}).get("class") or "")
    saved = [
        graph for graph in _graphs(data)
        if isinstance(graph, dict) and _skill_graph(graph.get("name"))
    ]
    chosen: list[dict[str, Any]] = []
    seen = set()
    for graph in catalog().get("graphs") or []:
        classes = graph.get("classes") or []
        if klass and klass in classes:
            chosen.append(graph)
            seen.add(str(graph.get("name") or "").casefold())
    for graph in saved:
        name = str(graph.get("name") or "")
        if name.casefold() not in seen:
            chosen.append({
                "name": name,
                "group": name.replace("_", " "),
                "group_def_name": graph.get("group_def_name") or "",
                "nodes": [],
            })
            seen.add(name.casefold())
    rows = []
    for meta in chosen:
        name = str(meta.get("name") or "")
        graph = next((row for row in saved if _same(row.get("name"), name)), {})
        present = [node for node in graph.get("nodes") or [] if isinstance(node, dict) and node.get("name")]
        catalog_nodes = list(meta.get("nodes") or [])
        used = set()
        nodes = []
        for info in catalog_nodes:
            node_name = str(info.get("name") or "")
            saved_node = _find_node(present, node_name) or {}
            if saved_node:
                used.add(str(saved_node.get("name") or "").casefold())
            kind = _node_kind(saved_node) if saved_node else str(info.get("kind") or "rank")
            rank = _node_rank(saved_node) if saved_node else 0
            nodes.append({
                "id": f"{name}::{node_name}",
                "graph": name,
                "name": node_name,
                "label": info.get("label") or node_name,
                "kind": kind,
                "rank": rank,
                "max": _maximum(kind, info, rank),
            })
        for saved_node in present:
            node_name = str(saved_node.get("name") or "")
            if node_name.casefold() in used:
                continue
            kind = _node_kind(saved_node)
            rank = _node_rank(saved_node)
            nodes.append({
                "id": f"{name}::{node_name}",
                "graph": name,
                "name": node_name,
                "label": node_name,
                "kind": kind,
                "rank": rank,
                "max": _maximum(kind, {}, rank),
            })
        if not nodes:
            continue
        rows.append({
            "name": name,
            "group": meta.get("group") or name.replace("_", " "),
            "nodes": nodes,
        })
    points = int(((data.get("progression") or {}).get("point_pools") or {}).get("characterprogresspoints") or 0)
    return {
        "revision": hashlib.sha256(raw).hexdigest(),
        "class_name": klass,
        "points": points,
        "graphs": rows,
        "note": (
            "Rank 0 removes a skill and gives its points back."
            if rows
            else "This character has no skills yet. Spend a point in game, then open it again."
        ),
    }


def apply_skills(data: dict[str, Any], ranks: dict[str, Any]) -> list[str]:
    if not isinstance(ranks, dict) or not ranks:
        raise ValueError("Choose at least one skill rank to change.")
    graphs = _graphs(data)
    spent = 0
    changed = 0
    for key, value in ranks.items():
        graph_name, _, node_name = str(key).partition("::")
        if not _skill_graph(graph_name) or not node_name:
            raise ValueError("Choose a skill from this character.")
        rank = int(value)
        meta = _catalog_graph(graph_name)
        known = {str(node.get("name") or "").casefold(): node for node in meta.get("nodes") or []}
        graph = _find_graph(graphs, graph_name)
        if graph is None:
            if not meta:
                raise ValueError(f"{graph_name} isn't one of this character's skill trees.")
            graph = {
                "name": meta.get("name") or graph_name,
                "group_def_name": meta.get("group_def_name") or "",
                "nodes": [],
            }
            graphs.append(graph)
        nodes = graph.setdefault("nodes", [])
        current = _find_node(nodes, node_name)
        info = known.get(node_name.casefold()) or {}
        if current is None and not info:
            raise ValueError(f"{node_name} isn't in this skill tree.")
        kind = _node_kind(current) if current else str(info.get("kind") or "rank")
        maximum = _maximum(kind, info, _node_rank(current) if current else 0)
        if not 0 <= rank <= maximum:
            raise ValueError(f"{node_name} rank must be between 0 and {maximum}.")
        before = _node_rank(current) if current else 0
        if rank == before:
            continue
        if kind == "rank":
            spent += rank - before
        write_name = str((current or {}).get("name") or info.get("name") or node_name)
        if rank == 0:
            graph["nodes"] = [
                node for node in nodes
                if not (isinstance(node, dict) and _same(node.get("name"), write_name))
            ]
        elif current is None:
            node = {"name": write_name}
            if kind == "toggle":
                node["is_activated"] = True
            else:
                node["points_spent"] = rank
            nodes.append(node)
        elif kind == "toggle":
            current["is_activated"] = True
            current.pop("points_spent", None)
        else:
            current["points_spent"] = rank
        changed += 1
    if not changed:
        return []
    pools = data.setdefault("progression", {}).setdefault("point_pools", {})
    points = int(pools.get("characterprogresspoints") or 0) - spent
    if points < 0:
        raise ValueError("This build spends more skill points than the character has available.")
    from .bl4_inv import character_level

    level = character_level(data) or 1
    allotted = max(0, int(level) - 1)
    spent_now = 0
    for graph in graphs:
        if not isinstance(graph, dict) or not _skill_graph(graph.get("name")):
            continue
        for node in graph.get("nodes") or []:
            if isinstance(node, dict) and _node_kind(node) == "rank":
                spent_now += _node_rank(node)
    if spent > 0 and spent_now > allotted:
        raise ValueError(f"This build uses more than the {allotted} skill points you get at level {level}.")
    pools["characterprogresspoints"] = points
    return [f"Updated {changed} skill rank(s)"]
