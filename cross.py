"""Swap components joined by incompatible seams between exact solutions."""
from itertools import combinations
from verify import tiles, check, load
from hunt import pool, save, snapshot, recover, exclusive


def components(a, b):
    pending = {i for i in range(256) if a[i] != b[i]}
    while pending:
        group = [pending.pop()]
        for i in group:
            for d, j in enumerate((i-16, i+1, i+16, i-1)):
                if j not in pending or (abs(i-j)==1 and i//16!=j//16):
                    continue
                if tiles[a[i]//4][(a[i]+d)%4] != tiles[b[i]//4][(b[i]+d)%4]:
                    pending.remove(j)
                    group.append(j)
        yield group


def combine():
    recover()
    total = 0
    for p, q in combinations(list(pool), 2):
        a,b = load(p),load(q)
        groups = list(components(a,b))
        if not 2 <= len(groups) <= 16:
            continue
        for mask in range(1, (1 << len(groups))-1):
            c = a.copy()
            for k, group in enumerate(groups):
                if mask >> k & 1:
                    for i in group:
                        c[i] = b[i]
            total += 1
            try:
                score = check(c)
            except ValueError:
                continue
            save(c,score,mask,p)
    print("combinations", total)
    snapshot()


if __name__ == "__main__":
    with exclusive():
        combine()
