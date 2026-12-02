import uuid
from collections import deque
from collections.abc import Iterable
from app.services.errors import CycleError


def topological_sort(
    node_ids: Iterable[uuid.UUID],
    edges: Iterable[tuple[uuid.UUID, uuid.UUID]],
) -> list[uuid.UUID]:
    nodes = list(dict.fromkeys(node_ids))
    in_degree = {n: 0 for n in nodes}
    graph: dict[uuid.UUID, list[uuid.UUID]] = {n: [] for n in nodes}

    for src, dst in edges:
        if src not in in_degree or dst not in in_degree:
            raise ValueError("edge references an unknown node")
        graph[src].append(dst)
        in_degree[dst] += 1

    queue = deque(n for n in nodes if in_degree[n] == 0)
    order: list[uuid.UUID] = []

    while queue:
        node = queue.popleft()
        order.append(node)
        for nxt in graph[node]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)

    if len(order) != len(nodes):
        raise CycleError("graph contains a cycle")
    return order