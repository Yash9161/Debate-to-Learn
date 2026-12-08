"""Academic Knowledge Graph (NetworkX MultiDiGraph) from plain node and edge lists.

Node key: "<type>:<id>". A MultiDiGraph is used because one pair of nodes can be
linked by two relations (e.g. a topic both ALIGNS_TO and is PREREQ_OF an NPTEL course).
"""
from __future__ import annotations

import networkx as nx

NODE_TYPES = ("department", "program", "course", "syllabus_version", "topic", "outcome", "faculty", "student",
              "nptel_course", "nptel_module")
EDGE_TYPES = ("HAS_PROGRAM", "OFFERS", "HAS_VERSION", "HAS_TOPIC", "MAPS_OUTCOME", "TEACHES", "NEEDS_SUPPORT",
              "IN_PROGRAM", "ENROLLED", "HAS_EVIDENCE", "HAS_MODULE", "ALIGNS_TO", "PREREQ_OF")


def key(kind: str, node_id: int) -> str:
    return f"{kind}:{node_id}"


def build(nodes: list[dict], edges: list[dict]) -> nx.MultiDiGraph:
    """nodes: {'type','id','label', ...attrs}; edges: {'type','src','dst', ...attrs} with src/dst keys."""
    g = nx.MultiDiGraph()
    for n in nodes:
        g.add_node(key(n["type"], n["id"]), **n)
    for e in edges:
        if e["src"] in g and e["dst"] in g:
            g.add_edge(e["src"], e["dst"], key=e["type"], **e)
    return g


def counts(g: nx.MultiDiGraph) -> dict:
    nodes = {t: 0 for t in NODE_TYPES}
    for _, d in g.nodes(data=True):
        nodes[d["type"]] = nodes.get(d["type"], 0) + 1
    edges = {t: 0 for t in EDGE_TYPES}
    for _, _, k in g.edges(keys=True):
        edges[k] = edges.get(k, 0) + 1
    return {"nodes": nodes, "edges": edges, "total_nodes": g.number_of_nodes(), "total_edges": g.number_of_edges()}


def neighbourhood(g: nx.MultiDiGraph, focus: str, *, depth: int = 1, limit: int = 150) -> tuple[list[str], list[tuple]]:
    """Nodes within `depth` hops (either direction), nearest first, capped at `limit`."""
    seen, frontier = [focus], [focus]
    for _ in range(depth):
        nxt = []
        for n in frontier:
            for m in list(g.successors(n)) + list(g.predecessors(n)):
                if m not in seen:
                    seen.append(m)
                    nxt.append(m)
                    if len(seen) >= limit:
                        break
            if len(seen) >= limit:
                break
        frontier = nxt
        if len(seen) >= limit:
            break
    keep = set(seen)
    edges = [(u, v, k) for u, v, k in g.edges(keys=True) if u in keep and v in keep]
    return seen, edges
