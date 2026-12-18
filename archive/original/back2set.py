import os
import sys
import time
import itertools
import traceback
import multiprocessing as mp

import numpy as np
import pandas as pd
from numba import njit
from colorama import init as colorama_init, Fore, Style

# ============================================================
# CONFIG
# ============================================================
SIZE = 16
ROT = 4
N = SIZE * SIZE
BORDER = -1

CSV_PATH = "data/eternity2/eternity2_256.csv"

MAX_WORKERS = 24

SHOW_WORKER_START = True
SHOW_JOB_DETAILS = True

USE_DOUBLE_SET = True

EMPTY_CELLS_PRINT_THRESHOLD = 250

# Répertoire des solutions sauvegardées
SOLUTIONS_DIR = "solutions_double_set_search"

# Si tu as déjà une solution connue avec 66 pièces du set B,
# le programme démarre directement avec la borne 65.
# Mets None pour repartir sans borne initiale.
KNOWN_BEST_SETB = 61

# Pièces fixes utilisateur :
# format = (i, j, numero_piece_1based, rotation)
FIXED_PIECES_USER = [
    (8, 7, 139, 0),
    (13, 2, 181, 0),
    (2, 13, 255, 0),
    (2, 2, 208, 0),
    (13, 13, 249, 1),
]

# ============================================================
# COLOR LOGGING PYTHON
# ============================================================
colorama_init(autoreset=True)

def ts():
    return time.strftime("%H:%M:%S")

def log_info(msg):
    print(f"{Style.BRIGHT}{Fore.CYAN}[{ts()}][INFO]{Style.RESET_ALL} {msg}", flush=True)

def log_ok(msg):
    print(f"{Style.BRIGHT}{Fore.GREEN}[{ts()}][OK]{Style.RESET_ALL} {msg}", flush=True)

def log_warn(msg):
    print(f"{Style.BRIGHT}{Fore.YELLOW}[{ts()}][WARN]{Style.RESET_ALL} {msg}", flush=True)

def log_err(msg):
    print(f"{Style.BRIGHT}{Fore.RED}[{ts()}][ERR]{Style.RESET_ALL} {msg}", flush=True)

def log_job(job_id, msg, color=Fore.MAGENTA):
    print(f"{Style.BRIGHT}{color}[{ts()}][JOB {job_id:02d}]{Style.RESET_ALL} {msg}", flush=True)

# ============================================================
# DATA
# ============================================================
def load_tiles(file_path=CSV_PATH):
    tiles = pd.read_csv(file_path, header=None).values.astype(np.int16)
    if tiles.shape != (256, 4):
        raise ValueError(f"CSV invalide: shape={tiles.shape}, attendu=(256,4)")
    return tiles

def precompute_rotations(tiles):
    t_rot = np.empty((tiles.shape[0], ROT, 4), dtype=np.int16)
    for p in range(tiles.shape[0]):
        for r in range(ROT):
            t_rot[p, r] = np.roll(tiles[p], -r)
    return t_rot

def classify_base_pieces(tiles):
    corners = []
    edges = []
    inner = []

    for p in range(tiles.shape[0]):
        nb = int(np.sum(tiles[p] == BORDER))
        if nb == 2:
            corners.append(p)
        elif nb == 1:
            edges.append(p)
        elif nb == 0:
            inner.append(p)
        else:
            raise ValueError(f"Pièce {p+1}: nb bords gris invalide = {nb}")

    if len(corners) != 4:
        raise ValueError(f"Nombre de coins invalide: {len(corners)} au lieu de 4")

    return (
        np.array(corners, dtype=np.int16),
        np.array(edges, dtype=np.int16),
        np.array(inner, dtype=np.int16),
    )

def convert_user_fixed(user_fixed):
    out = []
    for i, j, piece1, orient in user_fixed:
        if not (0 <= i < SIZE and 0 <= j < SIZE):
            raise ValueError(f"Position fixe invalide: {(i, j)}")
        out.append((i, j, piece1 - 1, orient % 4))
    return out

def build_instance_pool(tiles, fixed_user_base, use_double_set=True):
    fixed_base_ids = set(p for _, _, p, _ in fixed_user_base)

    inst_base = []
    inst_set = []
    inst_tiles = []

    for p in range(tiles.shape[0]):
        inst_base.append(p)
        inst_set.append(0)
        inst_tiles.append(tiles[p])

    if use_double_set:
        for p in range(tiles.shape[0]):
            if p in fixed_base_ids:
                continue
            inst_base.append(p)
            inst_set.append(1)
            inst_tiles.append(tiles[p])

    inst_tiles = np.asarray(inst_tiles, dtype=np.int16)
    inst_base = np.asarray(inst_base, dtype=np.int16)
    inst_set = np.asarray(inst_set, dtype=np.int8)

    return inst_tiles, inst_base, inst_set

def classify_instances(inst_tiles):
    corners = []
    edges = []
    inner = []

    for pid in range(inst_tiles.shape[0]):
        nb = int(np.sum(inst_tiles[pid] == BORDER))
        if nb == 2:
            corners.append(pid)
        elif nb == 1:
            edges.append(pid)
        elif nb == 0:
            inner.append(pid)
        else:
            raise ValueError(f"Instance {pid}: nb bords gris invalide = {nb}")

    return (
        np.array(corners, dtype=np.int16),
        np.array(edges, dtype=np.int16),
        np.array(inner, dtype=np.int16),
    )

def map_fixed_to_instances(user_fixed_base, inst_base, inst_set):
    out = []
    for i, j, base_p, r in user_fixed_base:
        matches = np.where((inst_base == base_p) & (inst_set == 0))[0]
        if len(matches) != 1:
            raise ValueError(f"Impossible de mapper la pièce fixe base={base_p+1} vers le set A")
        inst_id = int(matches[0])
        out.append((i, j, inst_id, r))
    return out

# ============================================================
# COINS
# ============================================================
def forced_corner_rotation(t_rot_piece, target_pos):
    for r in range(ROT):
        top, right, bottom, left = map(int, t_rot_piece[r])

        if target_pos == "tl" and top == BORDER and left == BORDER:
            return r
        if target_pos == "tr" and top == BORDER and right == BORDER:
            return r
        if target_pos == "br" and bottom == BORDER and right == BORDER:
            return r
        if target_pos == "bl" and bottom == BORDER and left == BORDER:
            return r
    return -1

def build_corner_assignments_from_instances(corner_instances, t_rot, inst_base, fixed_base_set):
    corner_cells = [
        (0, 0, "tl"),
        (0, SIZE - 1, "tr"),
        (SIZE - 1, SIZE - 1, "br"),
        (SIZE - 1, 0, "bl"),
    ]

    base_corner_ids = sorted(set(int(inst_base[p]) for p in corner_instances))
    if len(base_corner_ids) != 4:
        raise ValueError(f"Nombre de coins de base invalide: {len(base_corner_ids)} au lieu de 4")

    base_to_instances = {}
    for b in base_corner_ids:
        lst = [int(pid) for pid in corner_instances if int(inst_base[pid]) == b]
        base_to_instances[b] = lst

    jobs = []

    for perm_base in itertools.permutations(base_corner_ids, 4):
        instance_options = []
        valid_perm = True

        for base_piece, (i, j, label) in zip(perm_base, corner_cells):
            candidates = []
            for pid in base_to_instances[base_piece]:
                r = forced_corner_rotation(t_rot[pid], label)
                if r >= 0:
                    candidates.append((i, j, pid, r))
            if not candidates:
                valid_perm = False
                break
            instance_options.append(candidates)

        if not valid_perm:
            continue

        for combo in itertools.product(*instance_options):
            used_inst = set()
            ok = True

            for _, _, pid, _ in combo:
                if pid in used_inst:
                    ok = False
                    break
                used_inst.add(pid)

            if ok and len(used_inst) == 4:
                jobs.append(list(combo))

    return jobs

def merge_fixed(corner_job, user_fixed):
    pos_map = {}
    piece_map = {}

    for i, j, p, r in corner_job:
        pos_map[(i, j)] = (p, r)
        piece_map[p] = (i, j, r)

    for i, j, p, r in user_fixed:
        if (i, j) in pos_map:
            p0, r0 = pos_map[(i, j)]
            if p0 != p or r0 != r:
                return None

        if p in piece_map:
            i0, j0, r0 = piece_map[p]
            if (i0, j0, r0) != (i, j, r):
                return None

        pos_map[(i, j)] = (p, r)
        piece_map[p] = (i, j, r)

    merged = [(i, j, p, r) for (i, j), (p, r) in pos_map.items()]
    merged.sort()
    return np.array(merged, dtype=np.int16)

# ============================================================
# COLOR MAPS + BUCKETS
# ============================================================
def build_color_maps(t_rot):
    vals = np.unique(t_rot.reshape(-1)).astype(np.int16)
    color_to_id = {int(v): i for i, v in enumerate(vals.tolist())}

    if BORDER not in color_to_id:
        raise ValueError("La couleur de bord -1 est absente")

    t_rot_cid = np.empty_like(t_rot, dtype=np.int16)
    for p in range(t_rot.shape[0]):
        for r in range(ROT):
            for d in range(4):
                t_rot_cid[p, r, d] = color_to_id[int(t_rot[p, r, d])]

    return vals, color_to_id, t_rot_cid, np.int16(color_to_id[BORDER])

def build_candidate_buckets(t_rot_cid, corners, edges, inner, n_colors):
    max_candidates = t_rot_cid.shape[0] * ROT
    bucket = -np.ones((3, n_colors, n_colors, max_candidates), dtype=np.int32)
    count = np.zeros((3, n_colors, n_colors), dtype=np.int32)
    type_lists = (corners, edges, inner)

    for pos_t in range(3):
        plist = type_lists[pos_t]
        for p in plist:
            for r in range(ROT):
                top = int(t_rot_cid[p, r, 0])
                left = int(t_rot_cid[p, r, 3])
                idx = int(count[pos_t, top, left])
                bucket[pos_t, top, left, idx] = np.int32(p * 4 + r)
                count[pos_t, top, left] = np.int32(idx + 1)

    return bucket, count

def build_order():
    order = []
    for i in range(SIZE):
        for j in range(SIZE):
            order.append((i, j))
    return np.array(order, dtype=np.int16)

# ============================================================
# NUMBA CORE
# ============================================================
@njit(cache=False)
def pos_type_of(i, j):
    b = 0
    if i == 0:
        b += 1
    if i == SIZE - 1:
        b += 1
    if j == 0:
        b += 1
    if j == SIZE - 1:
        b += 1

    if b == 2:
        return 0
    elif b == 1:
        return 1
    else:
        return 2

@njit(cache=False)
def matches_border_constraints(i, j, t, border_id):
    if i == 0:
        if t[0] != border_id:
            return False
    else:
        if t[0] == border_id:
            return False

    if j == SIZE - 1:
        if t[1] != border_id:
            return False
    else:
        if t[1] == border_id:
            return False

    if i == SIZE - 1:
        if t[2] != border_id:
            return False
    else:
        if t[2] == border_id:
            return False

    if j == 0:
        if t[3] != border_id:
            return False
    else:
        if t[3] == border_id:
            return False

    return True

@njit(cache=False)
def prefill_fixed(board_p, board_r, used, fixed_arr, inst_set):
    placed = 0
    used_setb = 0

    for k in range(fixed_arr.shape[0]):
        i = int(fixed_arr[k, 0])
        j = int(fixed_arr[k, 1])
        p = int(fixed_arr[k, 2])
        r = int(fixed_arr[k, 3])

        if used[p] != 0:
            return False, placed, used_setb

        board_p[i, j] = p
        board_r[i, j] = r
        used[p] = 1
        placed += 1
        used_setb += int(inst_set[p])

    return True, placed, used_setb

@njit(cache=False)
def validate_fixed_local(board_p, board_r, fixed_arr, t_rot_cid, border_id):
    for k in range(fixed_arr.shape[0]):
        i = int(fixed_arr[k, 0])
        j = int(fixed_arr[k, 1])
        p = int(board_p[i, j])
        r = int(board_r[i, j])
        t = t_rot_cid[p, r]

        if not matches_border_constraints(i, j, t, border_id):
            return False

        if i > 0 and board_p[i - 1, j] != -1:
            p2 = int(board_p[i - 1, j])
            r2 = int(board_r[i - 1, j])
            if t_rot_cid[p2, r2, 2] != t[0]:
                return False

        if j > 0 and board_p[i, j - 1] != -1:
            p2 = int(board_p[i, j - 1])
            r2 = int(board_r[i, j - 1])
            if t_rot_cid[p2, r2, 1] != t[3]:
                return False

        if i + 1 < SIZE and board_p[i + 1, j] != -1:
            p2 = int(board_p[i + 1, j])
            r2 = int(board_r[i + 1, j])
            if t[2] != t_rot_cid[p2, r2, 0]:
                return False

        if j + 1 < SIZE and board_p[i, j + 1] != -1:
            p2 = int(board_p[i, j + 1])
            r2 = int(board_r[i, j + 1])
            if t[1] != t_rot_cid[p2, r2, 3]:
                return False

    return True

@njit(cache=False)
def next_unfilled(order, board_p, start_idx):
    for z in range(start_idx, order.shape[0]):
        i = int(order[z, 0])
        j = int(order[z, 1])
        if board_p[i, j] == -1:
            return z
    return -1

@njit(cache=False)
def compute_required_top_left(i, j, board_p, board_r, t_rot_cid, border_id):
    if i == 0:
        req_top = border_id
    else:
        p = int(board_p[i - 1, j])
        r = int(board_r[i - 1, j])
        req_top = int(t_rot_cid[p, r, 2])

    if j == 0:
        req_left = border_id
    else:
        p = int(board_p[i, j - 1])
        r = int(board_r[i, j - 1])
        req_left = int(t_rot_cid[p, r, 1])

    return req_top, req_left

@njit(cache=False)
def has_future_candidate_for_cell(
    i, j, board_p, board_r, used,
    t_rot_cid, bucket, bucket_count, border_id
):
    pos_t = pos_type_of(i, j)

    if i == 0:
        req_top = border_id
    else:
        if board_p[i - 1, j] == -1:
            return True
        p = int(board_p[i - 1, j])
        r = int(board_r[i - 1, j])
        req_top = int(t_rot_cid[p, r, 2])

    if j == 0:
        req_left = border_id
    else:
        if board_p[i, j - 1] == -1:
            return True
        p = int(board_p[i, j - 1])
        r = int(board_r[i, j - 1])
        req_left = int(t_rot_cid[p, r, 1])

    cnt = int(bucket_count[pos_t, req_top, req_left])
    for idx in range(cnt):
        enc = int(bucket[pos_t, req_top, req_left, idx])
        p = enc // 4
        r = enc - 4 * p

        if used[p] != 0:
            continue

        t = t_rot_cid[p, r]

        if not matches_border_constraints(i, j, t, border_id):
            continue

        if j + 1 < SIZE and board_p[i, j + 1] != -1:
            p2 = int(board_p[i, j + 1])
            r2 = int(board_r[i, j + 1])
            if t[1] != t_rot_cid[p2, r2, 3]:
                continue

        if i + 1 < SIZE and board_p[i + 1, j] != -1:
            p2 = int(board_p[i + 1, j])
            r2 = int(board_r[i + 1, j])
            if t[2] != t_rot_cid[p2, r2, 0]:
                continue

        return True

    return False

@njit(cache=False)
def forward_check_neighbors(
    i, j, board_p, board_r, used,
    t_rot_cid, bucket, bucket_count, border_id
):
    if j + 1 < SIZE and board_p[i, j + 1] == -1:
        if not has_future_candidate_for_cell(i, j + 1, board_p, board_r, used, t_rot_cid, bucket, bucket_count, border_id):
            return False

    if i + 1 < SIZE and board_p[i + 1, j] == -1:
        if not has_future_candidate_for_cell(i + 1, j, board_p, board_r, used, t_rot_cid, bucket, bucket_count, border_id):
            return False

    return True

@njit(cache=False)
def print_empty_cells(board_p):
    print("Cases vides restantes :")
    empty_count = 0
    for ii in range(SIZE):
        for jj in range(SIZE):
            if board_p[ii, jj] == -1:
                print(" - (", ii, ",", jj, ")")
                empty_count += 1
    print("Total cases vides =", empty_count)

@njit(cache=False)
def dfs(
    order, start_idx, current_depth, current_setb_used, max_setb_allowed, job_id,
    board_p, board_r, used, inst_set,
    t_rot_cid, bucket, bucket_count, border_id,
    stats
):
    # stats[0] = nodes
    # stats[1] = best_depth_local

    if current_depth > stats[1]:
        stats[1] = current_depth
        print(
            "[JOB", job_id, "] RECORD LOCAL:", current_depth, "/", N,
            "pieces placees | setB =", current_setb_used, "| nodes =", stats[0]
        )

        if current_depth >= EMPTY_CELLS_PRINT_THRESHOLD:
            print("[JOB", job_id, "] Depth >=", EMPTY_CELLS_PRINT_THRESHOLD, "=> affichage des emplacements vides")
            print_empty_cells(board_p)

    z = next_unfilled(order, board_p, start_idx)
    if z < 0:
        return True

    stats[0] += 1

    i = int(order[z, 0])
    j = int(order[z, 1])
    pos_t = pos_type_of(i, j)

    req_top, req_left = compute_required_top_left(i, j, board_p, board_r, t_rot_cid, border_id)
    cnt = int(bucket_count[pos_t, req_top, req_left])

    for idx in range(cnt):
        enc = int(bucket[pos_t, req_top, req_left, idx])
        p = enc // 4
        r = enc - 4 * p

        if used[p] != 0:
            continue

        new_setb_used = current_setb_used + int(inst_set[p])
        if new_setb_used > max_setb_allowed:
            continue

        t = t_rot_cid[p, r]

        if not matches_border_constraints(i, j, t, border_id):
            continue

        if j + 1 < SIZE and board_p[i, j + 1] != -1:
            p2 = int(board_p[i, j + 1])
            r2 = int(board_r[i, j + 1])
            if t[1] != t_rot_cid[p2, r2, 3]:
                continue

        if i + 1 < SIZE and board_p[i + 1, j] != -1:
            p2 = int(board_p[i + 1, j])
            r2 = int(board_r[i + 1, j])
            if t[2] != t_rot_cid[p2, r2, 0]:
                continue

        used[p] = 1
        board_p[i, j] = p
        board_r[i, j] = r

        if forward_check_neighbors(i, j, board_p, board_r, used, t_rot_cid, bucket, bucket_count, border_id):
            if dfs(
                order, z + 1, current_depth + 1, new_setb_used, max_setb_allowed, job_id,
                board_p, board_r, used, inst_set,
                t_rot_cid, bucket, bucket_count, border_id,
                stats
            ):
                return True

        used[p] = 0
        board_p[i, j] = -1
        board_r[i, j] = -1

    return False

@njit(cache=False)
def warmup_numba(t_rot_cid, bucket, bucket_count, border_id, inst_set):
    board_p = np.full((SIZE, SIZE), -1, dtype=np.int32)
    board_r = np.full((SIZE, SIZE), -1, dtype=np.int8)
    used = np.zeros(t_rot_cid.shape[0], dtype=np.uint8)
    order = np.zeros((1, 2), dtype=np.int16)
    stats = np.zeros(2, dtype=np.int64)
    empty_fixed = np.zeros((0, 4), dtype=np.int16)

    _ = matches_border_constraints(0, 0, t_rot_cid[0, 0], border_id)
    _ = next_unfilled(order, board_p, 0)
    _ = prefill_fixed(board_p, board_r, used, empty_fixed, inst_set)
    _ = validate_fixed_local(board_p, board_r, empty_fixed, t_rot_cid, border_id)
    _ = has_future_candidate_for_cell(0, 0, board_p, board_r, used, t_rot_cid, bucket, bucket_count, border_id)
    _ = forward_check_neighbors(0, 0, board_p, board_r, used, t_rot_cid, bucket, bucket_count, border_id)
    _ = print_empty_cells(board_p)

# ============================================================
# SAVE / STATS
# ============================================================
def count_setb_on_board(board_p, inst_set):
    return int(np.sum(inst_set[board_p] == 1))

def save_solution(board_p, board_r, inst_base, inst_set, setb_count, job_id, round_idx, solutions_dir=SOLUTIONS_DIR):
    os.makedirs(solutions_dir, exist_ok=True)

    stamp = time.strftime("%Y%m%d_%H%M%S")
    filename = f"solution_setB_{setb_count:03d}_round_{round_idx:03d}_job_{job_id:02d}_{stamp}.csv"
    path = os.path.join(solutions_dir, filename)

    with open(path, "w", encoding="utf-8") as f:
        f.write("i,j,instance_id,base_piece_1based,set_id,rotation\n")
        for i in range(SIZE):
            for j in range(SIZE):
                p = int(board_p[i, j])
                r = int(board_r[i, j])
                base_piece = int(inst_base[p]) + 1
                set_id = int(inst_set[p])
                f.write(f"{i},{j},{p},{base_piece},{set_id},{r}\n")

    return path

# ============================================================
# WORKER
# ============================================================
def worker_main(job_id, fixed_arr, max_setb_allowed, inst_set, t_rot_cid, bucket, bucket_count, border_id, result_queue):
    try:
        if SHOW_WORKER_START:
            log_job(job_id, f"worker démarré | fixed={fixed_arr.shape[0]} pièces | max_setB={max_setb_allowed}", Fore.BLUE)

        board_p = np.full((SIZE, SIZE), -1, dtype=np.int32)
        board_r = np.full((SIZE, SIZE), -1, dtype=np.int8)
        used = np.zeros(t_rot_cid.shape[0], dtype=np.uint8)
        order = build_order()

        ok, placed0, setb0 = prefill_fixed(board_p, board_r, used, fixed_arr, inst_set)
        if not ok:
            result_queue.put(("done", job_id, "prefill_failed", 0, 0.0, placed0, setb0))
            return

        if setb0 > max_setb_allowed:
            result_queue.put(("done", job_id, "prefill_setb_over_limit", 0, 0.0, placed0, setb0))
            return

        if not validate_fixed_local(board_p, board_r, fixed_arr, t_rot_cid, border_id):
            result_queue.put(("done", job_id, "invalid_fixed_local", 0, 0.0, placed0, setb0))
            return

        warmup_numba(t_rot_cid, bucket, bucket_count, border_id, inst_set)

        stats = np.zeros(2, dtype=np.int64)
        stats[1] = placed0

        t0 = time.time()

        solved = dfs(
            order, 0, int(placed0), int(setb0), int(max_setb_allowed), int(job_id),
            board_p, board_r, used, inst_set,
            t_rot_cid, bucket, bucket_count, border_id,
            stats
        )

        elapsed = time.time() - t0

        if solved:
            result_queue.put((
                "solution",
                job_id,
                board_p.copy(),
                board_r.copy(),
                int(stats[0]),
                elapsed,
                int(stats[1]),
                int(count_setb_on_board(board_p, inst_set))
            ))
        else:
            result_queue.put((
                "done",
                job_id,
                "exhausted",
                int(stats[0]),
                elapsed,
                int(stats[1]),
                int(setb0)
            ))

    except Exception:
        err = traceback.format_exc()
        result_queue.put(("done", job_id, f"exception\n{err}", 0, 0.0, 0, 0))

# ============================================================
# ROUND RUNNER
# ============================================================
def run_search_round(merged_jobs, max_setb_allowed, inst_base, inst_set, t_rot_cid, bucket, bucket_count, border_id):
    ctx = mp.get_context("spawn")
    result_queue = ctx.Queue()

    active = {}
    next_job_idx = 0
    global_t0 = time.time()

    def spawn_one(job_id, fixed_arr):
        if SHOW_JOB_DETAILS:
            pieces_txt = ", ".join(
                [
                    f"({int(x[0])},{int(x[1])})->I{int(x[2])}/B{int(inst_base[int(x[2])])+1}/S{int(inst_set[int(x[2])])}/r{int(x[3])}"
                    for x in fixed_arr[:8]
                ]
            )
            extra = "" if fixed_arr.shape[0] <= 8 else " ..."
            log_job(job_id, f"spawn | max_setB={max_setb_allowed} | fixed preview: {pieces_txt}{extra}", Fore.MAGENTA)

        p = ctx.Process(
            target=worker_main,
            args=(job_id, fixed_arr, max_setb_allowed, inst_set, t_rot_cid, bucket, bucket_count, border_id, result_queue),
        )
        p.start()
        active[job_id] = p

    initial = min(MAX_WORKERS, len(merged_jobs))
    for _ in range(initial):
        job_id, fixed_arr = merged_jobs[next_job_idx]
        spawn_one(job_id, fixed_arr)
        next_job_idx += 1

    winner = None

    while len(active) > 0:
        msg = result_queue.get()
        kind = msg[0]
        job_id = msg[1]

        proc = active.pop(job_id, None)
        if proc is not None:
            proc.join()

        if kind == "solution":
            _, job_id, board_p, board_r, nodes, elapsed, best_depth, setb_count = msg
            rate = (nodes / elapsed) if elapsed > 0 else 0.0
            log_job(
                job_id,
                f"SOLUTION trouvée | best_local={best_depth}/{N} | setB={setb_count} | nodes={nodes} | time={elapsed:.3f}s | rate={rate:,.0f} nodes/s",
                Fore.GREEN
            )
            winner = (job_id, board_p, board_r, nodes, elapsed, best_depth, setb_count)
            break

        else:
            _, job_id, status, nodes, elapsed, best_depth, setb0 = msg
            rate = (nodes / elapsed) if elapsed > 0 else 0.0

            if isinstance(status, str) and status.startswith("exception"):
                log_job(job_id, f"EXCEPTION worker\n{status}", Fore.RED)
            else:
                log_job(
                    job_id,
                    f"terminé sans solution | status={status} | best_local={best_depth}/{N} | setB_prefill={setb0} | nodes={nodes} | time={elapsed:.3f}s | rate={rate:,.0f} nodes/s",
                    Fore.YELLOW
                )

            if next_job_idx < len(merged_jobs):
                job_id2, fixed_arr2 = merged_jobs[next_job_idx]
                spawn_one(job_id2, fixed_arr2)
                next_job_idx += 1

    if winner is not None:
        log_info("Arrêt des autres workers du round...")
        for _, p in active.items():
            if p.is_alive():
                p.terminate()
        for _, p in active.items():
            p.join()

    total_elapsed = time.time() - global_t0
    return winner, total_elapsed

# ============================================================
# MAIN
# ============================================================
def main():
    log_info("Chargement des tuiles de base...")
    base_tiles = load_tiles(CSV_PATH)
    log_ok(f"Tuiles de base chargées: {base_tiles.shape[0]} pièces")

    log_info("Classification des pièces de base...")
    base_corners, base_edges, base_inner = classify_base_pieces(base_tiles)
    log_ok(f"base: coins={len(base_corners)} | bords={len(base_edges)} | inner={len(base_inner)}")

    user_fixed_base = convert_user_fixed(FIXED_PIECES_USER)
    fixed_base_set = set(p for _, _, p, _ in user_fixed_base)

    log_info("Construction du pool d'instances (double set sans doubler les pièces fixes)...")
    inst_tiles, inst_base, inst_set = build_instance_pool(
        base_tiles,
        user_fixed_base,
        use_double_set=USE_DOUBLE_SET
    )
    log_ok(
        f"instances construites={inst_tiles.shape[0]} | "
        f"setA={np.sum(inst_set == 0)} | setB={np.sum(inst_set == 1)}"
    )

    log_info("Pré-calcul des rotations des instances...")
    t_rot = precompute_rotations(inst_tiles)
    log_ok("Rotations calculées")

    log_info("Classification coins / bords / intérieures sur les instances...")
    corners, edges, inner = classify_instances(inst_tiles)
    log_ok(f"instances: coins={len(corners)} | bords={len(edges)} | inner={len(inner)}")

    log_info("Compression des couleurs...")
    color_values, color_to_id, t_rot_cid, border_id = build_color_maps(t_rot)
    log_ok(f"couleurs distinctes={len(color_values)} | border_id={int(border_id)}")

    log_info("Mapping des pièces fixes utilisateur vers les instances du set A...")
    user_fixed = map_fixed_to_instances(user_fixed_base, inst_base, inst_set)
    log_ok(f"pièces fixes mappées={len(user_fixed)}")

    log_info("Génération des jobs coins à partir des instances...")
    corner_jobs = build_corner_assignments_from_instances(corners, t_rot, inst_base, fixed_base_set)
    log_ok(f"jobs coins générés={len(corner_jobs)}")

    log_info("Fusion des pièces fixes utilisateur avec les jobs coins...")
    merged_jobs = []
    seen_signatures = set()

    for job_id, cj in enumerate(corner_jobs):
        merged = merge_fixed(cj, user_fixed)
        if merged is not None:
            sig = tuple(map(tuple, merged.tolist()))
            if sig not in seen_signatures:
                seen_signatures.add(sig)
                merged_jobs.append((job_id, merged))

    log_ok(f"valid jobs after fixed merge: {len(merged_jobs)}")

    if len(merged_jobs) == 0:
        log_err("Aucun job valide après fusion des pièces fixes")
        sys.exit(1)

    log_info("Construction des buckets de candidats...")
    bucket, bucket_count = build_candidate_buckets(
        t_rot_cid, corners, edges, inner, len(color_values)
    )
    log_ok("Buckets construits")

    log_info("Création du dossier de sauvegarde des solutions...")
    os.makedirs(SOLUTIONS_DIR, exist_ok=True)
    log_ok(f"Dossier prêt: {SOLUTIONS_DIR}")

    log_info("Warmup Numba (process principal)...")
    warmup_numba(t_rot_cid, bucket, bucket_count, border_id, inst_set)
    log_ok("Warmup principal terminé")

    if KNOWN_BEST_SETB is not None:
        current_max_setb = KNOWN_BEST_SETB - 1
        best_found_setb = KNOWN_BEST_SETB
        log_info(f"Solution connue: setB={KNOWN_BEST_SETB} | démarrage de l'optimisation avec borne setB <= {current_max_setb}")
    else:
        current_max_setb = N
        best_found_setb = None
        log_info("Aucune solution connue fournie | démarrage sans borne sur setB")

    round_idx = 0
    saved_counts = set()

    while current_max_setb >= 0:
        round_idx += 1
        log_info(f"========== ROUND {round_idx} | recherche avec borne setB <= {current_max_setb} ==========")

        winner, total_elapsed = run_search_round(
            merged_jobs,
            current_max_setb,
            inst_base,
            inst_set,
            t_rot_cid,
            bucket,
            bucket_count,
            border_id
        )

        if winner is None:
            if best_found_setb is None:
                log_warn(f"FIN | aucune solution trouvée | total_wall={total_elapsed:.3f}s")
            else:
                log_ok(
                    f"FIN | aucune solution trouvée avec setB <= {current_max_setb} | "
                    f"meilleure solution connue = {best_found_setb} pièces du set B | total_wall={total_elapsed:.3f}s"
                )
            break

        job_id, board_p, board_r, nodes, elapsed, best_depth, setb_count = winner

        if setb_count not in saved_counts:
            path = save_solution(
                board_p,
                board_r,
                inst_base,
                inst_set,
                setb_count,
                job_id,
                round_idx,
                SOLUTIONS_DIR
            )
            saved_counts.add(setb_count)
            log_ok(
                f"Solution sauvegardée | setB={setb_count} | job={job_id} | "
                f"worker_time={elapsed:.3f}s | round_wall={total_elapsed:.3f}s | fichier={path}"
            )
        else:
            log_warn(f"Solution setB={setb_count} déjà sauvegardée auparavant, fichier non dupliqué")

        if best_found_setb is None or setb_count < best_found_setb:
            best_found_setb = setb_count

        current_max_setb = setb_count - 1

        if current_max_setb < 0:
            log_ok("Borne suivante < 0, arrêt.")
            break

        log_info(
            f"Nouvelle meilleure solution: setB={setb_count} | "
            f"reprise de la recherche avec borne setB <= {current_max_setb}"
        )

if __name__ == "__main__":
    main()