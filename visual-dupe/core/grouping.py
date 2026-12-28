from core.paths import canonical_path_key
from core.similarity import calculate_combined_similarity


class UnionFind:
    def __init__(self):
        self.parent = {}
        self.rank = {}

    def add(self, item):
        if item not in self.parent:
            self.parent[item] = item
            self.rank[item] = 0

    def find(self, item):
        if self.parent[item] != item:
            self.parent[item] = self.find(self.parent[item])
        return self.parent[item]

    def union(self, item1, item2):
        root1 = self.find(item1)
        root2 = self.find(item2)

        if root1 != root2:
            if self.rank[root1] > self.rank[root2]:
                self.parent[root2] = root1
            elif self.rank[root1] < self.rank[root2]:
                self.parent[root1] = root2
            else:
                self.parent[root2] = root1
                self.rank[root1] += 1

    def get_groups(self):
        groups = {}
        for item in self.parent:
            root = self.find(item)
            if root not in groups:
                groups[root] = []
            groups[root].append(item)
        return list(groups.values())

def group_exact_duplicates(image_records: list[dict]) -> list[list[dict]]:
    """Groups images by exact SHA-256 hash, deduplicating identical file paths."""
    hash_map = {}
    seen_paths = set()
    for record in image_records:
        fp = record.get('filepath', '')
        key = canonical_path_key(fp)
        if not key or key in seen_paths:
            continue
        seen_paths.add(key)

        h = record.get('sha256')
        if not h:
            continue
        if h not in hash_map:
            hash_map[h] = []
        hash_map[h].append(record)

    return [group for group in hash_map.values() if len(group) > 1]


def group_similar_images(image_records: list[dict], similarity_matrix: list[tuple[str, str, float]], threshold: float) -> list[list[dict]]:
    """Groups images using Union-Find based on similarity threshold."""
    uf = UnionFind()
    record_map = {}
    key_to_filepath = {}

    for r in image_records:
        fp = r.get('filepath', '')
        key = canonical_path_key(fp)
        if not key or key in record_map:
            continue
        record_map[key] = r
        key_to_filepath[key] = fp
        uf.add(key)

    for p1, p2, sim in similarity_matrix:
        if sim >= threshold:
            k1 = canonical_path_key(p1)
            k2 = canonical_path_key(p2)
            if k1 in record_map and k2 in record_map and k1 != k2:
                uf.union(k1, k2)

    groups = uf.get_groups()

    result = []
    for group_keys in groups:
        if len(group_keys) > 1:
            result.append([record_map[k] for k in group_keys])

    return result


def classify_group_matches(
    group_records: list[dict],
    best_record: dict,
    threshold: float,
    is_exact_group: bool = False,
) -> dict[str, dict]:
    """
    Classifies each member of a group by direct similarity against best_record.
    Returns mapping: canonical_path_key -> {
        "similarity": float,   # 0..100 compared directly with best_record
        "is_direct": bool,     # True if exact group, is best_record, or sim >= threshold
        "is_indirect": bool,   # True if included only via chain matching
    }
    """
    info = {}
    best_key = canonical_path_key(best_record.get('filepath', '')) if best_record else ""

    for rec in group_records:
        key = canonical_path_key(rec.get('filepath', ''))
        if is_exact_group or rec is best_record or key == best_key:
            info[key] = {"similarity": 100.0, "is_direct": True, "is_indirect": False}
            continue

        sim = calculate_combined_similarity(
            best_record.get('phash', ''), rec.get('phash', ''),
            best_record.get('dhash', ''), rec.get('dhash', ''),
            best_record.get('ahash', ''), rec.get('ahash', ''),
        )
        is_direct = sim >= threshold
        info[key] = {
            "similarity": sim,
            "is_direct": is_direct,
            "is_indirect": not is_direct,
        }

    return info

