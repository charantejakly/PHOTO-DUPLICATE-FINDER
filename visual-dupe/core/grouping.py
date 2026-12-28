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
    """Groups images by exact SHA-256 hash."""
    hash_map = {}
    for record in image_records:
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
    record_map = {r['filepath']: r for r in image_records}
    
    # Initialize all items in UF
    for r in image_records:
        uf.add(r['filepath'])
        
    for p1, p2, sim in similarity_matrix:
        if sim >= threshold:
            uf.union(p1, p2)
            
    groups = uf.get_groups()
    
    result = []
    for group_paths in groups:
        if len(group_paths) > 1:
            result.append([record_map[p] for p in group_paths])
            
    return result
