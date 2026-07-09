import random
from collections import defaultdict
from core.defs import PieceRef, N, E, S, W


class Board:
    FIXED_PIECES_USER = [
        (8, 7, 139, 0),
        (13, 2, 181, 0),
        (2, 13, 255, 0),
        (2, 2, 208, 0),
        (13, 13, 249, 1),
    ]

    BASE_SET_SIZE = 256

    def __init__(self, puzzle_def):
        self.puzzle_def = puzzle_def
        self.second_copy = bool(getattr(puzzle_def, "second_copy", False))
        self.board = [self.puzzle_def.width * [None] for _ in range(self.puzzle_def.height)]

        # Ancien mapping par id simple conservé pour compat, pointe vers la 1re occurrence
        self.board_by_id = {}

        # Nouveau mapping par instance unique
        self.board_by_key = {}

        # Compteur d'occurrences posées par piece_def.id
        self.placed_count_by_id = defaultdict(int)

        self.marks = [self.puzzle_def.width * [None] for _ in range(self.puzzle_def.height)]
        self.hints = [self.puzzle_def.width * [None] for _ in range(self.puzzle_def.height)]

        for i, j, hint_id, hint_orientation in puzzle_def.hints:
            piece = puzzle_def.all.get(hint_id)
            if piece is not None:
                self.hints[i][j] = piece
                self.hints[i][j].dir = hint_orientation

        self._fixed_base_ids_0based = set(piece1 - 1 for _, _, piece1, _ in self.FIXED_PIECES_USER)
        self._solver_instance_to_piece1_set = self._build_solver_instance_to_piece1_set_map()

    # ============================================================
    # MAPPING IDS SOLVEUR -> (BASE PIECE, SET_ID)
    # ============================================================
    def _build_solver_instance_to_piece1_set_map(self):
        mapping = {}

        inst_id = 0
        for base0 in range(self.BASE_SET_SIZE):
            mapping[inst_id] = (base0 + 1, 0)
            inst_id += 1

        for base0 in range(self.BASE_SET_SIZE):
            if base0 in self._fixed_base_ids_0based:
                continue
            mapping[inst_id] = (base0 + 1, 1)
            inst_id += 1

        return mapping

    def _solver_orientation_to_board_orientation(self, orientation):
        return (3 - int(orientation)) % 4

    def _make_piece_instance_key(self, piece_id_1based, copy_idx):
        return (int(piece_id_1based), int(copy_idx))

    def _register_ref(self, ref):
        piece_id = ref.piece_def.id
        key = getattr(ref, "instance_key", None)
        copy_idx = getattr(ref, "copy_idx", 0)

        if key is None:
            key = self._make_piece_instance_key(piece_id, copy_idx)
            ref.instance_key = key
            ref.copy_idx = copy_idx

        self.board_by_key[key] = ref

        if piece_id not in self.board_by_id:
            self.board_by_id[piece_id] = ref

    def _unregister_ref(self, ref):
        if ref is None:
            return

        piece_id = ref.piece_def.id
        key = getattr(ref, "instance_key", None)

        if key in self.board_by_key:
            del self.board_by_key[key]

        if piece_id in self.board_by_id and self.board_by_id[piece_id] is ref:
            replacement = None
            for other in self.board_by_key.values():
                if other.piece_def.id == piece_id:
                    replacement = other
                    break
            if replacement is None:
                del self.board_by_id[piece_id]
            else:
                self.board_by_id[piece_id] = replacement

    def _count_piece_on_board(self, piece_id_1based):
        c = 0
        for row in self.board:
            for cell in row:
                if cell and cell.piece_def.id == piece_id_1based:
                    c += 1
        return c

    def _next_copy_idx_for_piece(self, piece_id_1based):
        used = set()
        for key in self.board_by_key.keys():
            pid, copy_idx = key
            if pid == piece_id_1based:
                used.add(copy_idx)

        max_allowed = 1 if self.second_copy else 0
        for k in range(max_allowed + 1):
            if k not in used:
                return k
        return None

    def _decode_piece_from_csv_parts(self, parts, raw_line=""):
        """
        Retourne:
            piece_id_1based, copy_idx, board_orientation
        Formats supportés:
            4 colonnes: i,j,instance_id,orientation
            6 colonnes: i,j,instance_id,base_piece_1based,set_id,rotation
        """
        if len(parts) == 4:
            _, _, piece_id_raw, orientation = parts
            piece_id_raw = int(piece_id_raw)
            board_orientation = self._solver_orientation_to_board_orientation(orientation)

            if piece_id_raw in self._solver_instance_to_piece1_set:
                piece_id_1based, set_id = self._solver_instance_to_piece1_set[piece_id_raw]
                copy_idx = set_id
                return piece_id_1based, copy_idx, board_orientation

            if 1 <= piece_id_raw <= self.BASE_SET_SIZE:
                return piece_id_raw, 0, board_orientation

            if 0 <= piece_id_raw < self.BASE_SET_SIZE:
                return piece_id_raw + 1, 0, board_orientation

            raise ValueError(f"ID pièce/instance inconnu dans le fichier: {piece_id_raw} | ligne={raw_line}")

        if len(parts) == 6:
            _, _, instance_id, base_piece_1based, set_id, rotation = parts
            instance_id = int(instance_id)
            base_piece_1based = int(base_piece_1based)
            set_id = int(set_id)
            board_orientation = self._solver_orientation_to_board_orientation(rotation)

            if not (1 <= base_piece_1based <= self.BASE_SET_SIZE):
                raise ValueError(f"base_piece_1based invalide: {base_piece_1based} | ligne={raw_line}")

            copy_idx = 1 if set_id == 1 else 0
            return base_piece_1based, copy_idx, board_orientation

        raise ValueError(f"Ligne invalide: {raw_line}")

    def clear(self):
        self.board = [self.puzzle_def.width * [None] for _ in range(self.puzzle_def.height)]
        self.board_by_id = {}
        self.board_by_key = {}
        self.placed_count_by_id = defaultdict(int)

    def load(self, filename):
        self.clear()

        with open(filename, "r", encoding="utf-8") as f:
            for raw_line in f.readlines():
                line = raw_line.strip()
                if not line:
                    continue

                if line.lower().startswith("i,j,"):
                    continue

                parts = [x.strip() for x in line.split(",")]
                if len(parts) not in (4, 6):
                    raise ValueError(f"Ligne invalide dans {filename}: {line}")

                i = int(parts[0])
                j = int(parts[1])

                piece_id_1based, copy_idx, piece_orientation = self._decode_piece_from_csv_parts(parts, raw_line=line)

                if piece_id_1based not in self.puzzle_def.all:
                    raise ValueError(
                        f"Pièce {piece_id_1based} absente de puzzle_def.all | ligne={line}"
                    )

                if copy_idx > 0:
                    self.second_copy = True

                self.put_piece(i, j, self.puzzle_def.all[piece_id_1based], piece_orientation, copy_idx=copy_idx)

        self.fix_orientation()

    def save(self, filename):
        with open(filename, "w", encoding="utf-8") as f:
            for i in range(self.puzzle_def.height):
                for j in range(self.puzzle_def.width):
                    ref = self.board[i][j]
                    if ref:
                        p = ref.piece_def.id
                        r = ref.dir
                        orientation = ((4 - r) % 4 + 3) % 4
                        copy_idx = getattr(ref, "copy_idx", 0)
                        f.write(f"{i},{j},{p},{copy_idx},{orientation}\n")

    def max_score(self):
        return self.puzzle_def.width * (self.puzzle_def.height - 1) \
               + self.puzzle_def.height * (self.puzzle_def.width - 1)

    def neighbours_count(self, i, j):
        count = 0
        for _ in self.enumerate_neigbours(i, j, diagonal=False):
            count += 1
        return count

    def enumerate_neigbours(self, i, j, diagonal=False):
        if j < self.puzzle_def.width - 1 and self.board[i][j + 1]:
            yield self.board[i][j + 1]
        if j > 0 and self.board[i][j - 1]:
            yield self.board[i][j - 1]
        if i < self.puzzle_def.height - 1 and self.board[i + 1][j]:
            yield self.board[i + 1][j]
        if i > 0 and self.board[i - 1][j]:
            yield self.board[i - 1][j]

        if diagonal:
            if j < self.puzzle_def.width - 1:
                if i < self.puzzle_def.height - 1 and self.board[i + 1][j + 1]:
                    yield self.board[i + 1][j + 1]
                if i > 0 and self.board[i - 1][j + 1]:
                    yield self.board[i - 1][j + 1]
            if i < self.puzzle_def.height - 1:
                if j < self.puzzle_def.width - 1 and self.board[i + 1][j + 1]:
                    yield self.board[i + 1][j + 1]
                if j > 0 and self.board[i + 1][j - 1]:
                    yield self.board[i + 1][j - 1]

    def enumerate_corners(self):
        height = self.puzzle_def.height
        width = self.puzzle_def.width
        yield 0, 0
        yield 0, width - 1
        yield height - 1, 0
        yield height - 1, width - 1

    def enumerate_top_edges(self):
        width = self.puzzle_def.width
        for k in range(1, width - 1):
            yield 0, k

    def enumerate_right_edges(self):
        height = self.puzzle_def.height
        width = self.puzzle_def.width
        for k in range(1, height - 1):
            yield k, width - 1

    def enumerate_bottom_edges(self):
        height = self.puzzle_def.height
        width = self.puzzle_def.width
        for k in range(1, width - 1):
            yield height - 1, k

    def enumerate_left_edges(self):
        height = self.puzzle_def.height
        for k in range(1, height - 1):
            yield k, 0

    def enumerate_edges(self):
        for i, j in self.enumerate_bottom_edges():
            yield i, j
        for i, j in self.enumerate_left_edges():
            yield i, j
        for i, j in self.enumerate_right_edges():
            yield i, j
        for i, j in self.enumerate_top_edges():
            yield i, j

    def enumerate_inner(self):
        height = self.puzzle_def.height
        width = self.puzzle_def.width
        for i in range(1, height - 1):
            for j in range(1, width - 1):
                yield i, j

    def put_piece(self, i, j, piece_def, dir, copy_idx=None):
        if copy_idx is None:
            copy_idx = self._next_copy_idx_for_piece(piece_def.id)
            if copy_idx is None:
                raise Exception(
                    f"ID {piece_def.id} dépasse le nombre d'occurrences autorisées "
                    f"(second_copy={self.second_copy})"
                )

        if not self.second_copy and copy_idx > 0:
            raise Exception(f"ID {piece_def.id} copy_idx={copy_idx} interdit sans second_copy")

        instance_key = self._make_piece_instance_key(piece_def.id, copy_idx)
        if instance_key in self.board_by_key:
            raise Exception(
                f"Instance {instance_key} déjà placée sur le board "
                f"(piece_id={piece_def.id}, copy_idx={copy_idx})"
            )

        ref = PieceRef(piece_def, dir, i, j)
        ref.copy_idx = copy_idx
        ref.instance_key = instance_key

        self.board[i][j] = ref
        self._register_ref(ref)

    def randomize(self):
        corner_idxs = list(range(len(self.puzzle_def.corners)))
        edges_idxs = list(range(len(self.puzzle_def.edges)))
        inners_idxs = list(range(len(self.puzzle_def.inner)))

        random.shuffle(corner_idxs)
        random.shuffle(edges_idxs)
        random.shuffle(inners_idxs)

        height = self.puzzle_def.height
        width = self.puzzle_def.width

        self.put_piece(0, 0, self.puzzle_def.corners[corner_idxs[0]], E)
        self.put_piece(0, width - 1, self.puzzle_def.corners[corner_idxs[1]], S)
        self.put_piece(height - 1, 0, self.puzzle_def.corners[corner_idxs[2]], N)
        self.put_piece(height - 1, width - 1, self.puzzle_def.corners[corner_idxs[3]], W)

        idx = 0
        for x, y in self.enumerate_top_edges():
            self.put_piece(x, y, self.puzzle_def.edges[edges_idxs[idx]], E)
            idx += 1
        for x, y in self.enumerate_right_edges():
            self.put_piece(x, y, self.puzzle_def.edges[edges_idxs[idx]], S)
            idx += 1
        for x, y in self.enumerate_bottom_edges():
            self.put_piece(x, y, self.puzzle_def.edges[edges_idxs[idx]], W)
            idx += 1
        for x, y in self.enumerate_left_edges():
            self.put_piece(x, y, self.puzzle_def.edges[edges_idxs[idx]], N)
            idx += 1

        idx = 0
        for x, y in self.enumerate_inner():
            self.put_piece(x, y, self.puzzle_def.inner[inners_idxs[idx]], E)
            idx += 1

        for i in range(height):
            for j in range(width):
                if self.hints[i][j]:
                    hint_id = self.hints[i][j].id
                    if hint_id not in self.board_by_id:
                        continue
                    curr_i = self.board_by_id[hint_id].i
                    curr_j = self.board_by_id[hint_id].j
                    self.exchange(curr_i, curr_j, i, j)
                    if self.hints[i][j].dir != -1:
                        self.board[i][j].dir = self.hints[i][j].dir

        self.fix_orientation()

    def fix_orientation(self):
        height = self.puzzle_def.height
        width = self.puzzle_def.width

        if self.board[0][0]:
            self.board[0][0].dir = E
        if self.board[0][width - 1]:
            self.board[0][width - 1].dir = S
        if self.board[height - 1][0]:
            self.board[height - 1][0].dir = N
        if self.board[height - 1][width - 1]:
            self.board[height - 1][width - 1].dir = W

        for x, y in self.enumerate_top_edges():
            if self.board[x][y]:
                self.board[x][y].dir = E
        for x, y in self.enumerate_right_edges():
            if self.board[x][y]:
                self.board[x][y].dir = S
        for x, y in self.enumerate_bottom_edges():
            if self.board[x][y]:
                self.board[x][y].dir = W
        for x, y in self.enumerate_left_edges():
            if self.board[x][y]:
                self.board[x][y].dir = N

    def heuristic_orientation(self):
        did_change = True
        k = 0
        while did_change:
            k += 1
            did_change = False
            for i, j in self.enumerate_inner():
                if self.board[i][j]:
                    if not self.hints[i][j]:
                        best_dir = 0
                        best_score = 0
                        orig_dir = self.board[i][j].dir
                        for dir in range(4):
                            self.board[i][j].dir = dir
                            score = self.evaluate_piece(i, j)
                            if score > best_score:
                                best_score = score
                                best_dir = dir
                        if best_dir != orig_dir:
                            did_change = True
                        self.board[i][j].dir = best_dir
        if k > 1:
            print(f"heuristic required {k} iterations")

    def exchange(self, i1, j1, i2, j2):
        ref1 = self.board[i1][j1]
        ref2 = self.board[i2][j2]

        self.board[i1][j1], self.board[i2][j2] = ref2, ref1

        if self.board[i1][j1]:
            self.board[i1][j1].i = i1
            self.board[i1][j1].j = j1
            self._register_ref(self.board[i1][j1])

        if self.board[i2][j2]:
            self.board[i2][j2].i = i2
            self.board[i2][j2].j = j2
            self._register_ref(self.board[i2][j2])

    def evaluate_piece(self, i, j):
        if self.board[i][j]:
            return self.evaluate_at(self.board[i][j], i, j)
        return 0

    def evaluate_at(self, piece, i, j):
        matching = 0
        if piece:
            if j < self.puzzle_def.width - 1 and self.board[i][j + 1]:
                if piece.get_color(E) == self.board[i][j + 1].get_color(W):
                    matching += 1
            if j > 0 and self.board[i][j - 1]:
                if piece.get_color(W) == self.board[i][j - 1].get_color(E):
                    matching += 1
            if i < self.puzzle_def.height - 1 and self.board[i + 1][j]:
                if piece.get_color(S) == self.board[i + 1][j].get_color(N):
                    matching += 1
            if i > 0 and self.board[i - 1][j]:
                if piece.get_color(N) == self.board[i - 1][j].get_color(S):
                    matching += 1
        return matching

    def evaluate(self):
        height = self.puzzle_def.height
        width = self.puzzle_def.width
        matching = 0

        for a in range(height):
            for b in range(width - 1):
                if self.board[a][b] and self.board[a][b + 1]:
                    if self.board[a][b].get_color(E) == self.board[a][b + 1].get_color(W):
                        matching += 1

        for a in range(width):
            for b in range(height - 1):
                if self.board[b][a] and self.board[b + 1][a]:
                    if self.board[b][a].get_color(S) == self.board[b + 1][a].get_color(N):
                        matching += 1

        return matching

    def is_corner(self, i, j):
        return (i == 0 and j == 0) or \
               (i == 0 and j == self.puzzle_def.width - 1) or \
               (i == self.puzzle_def.height - 1 and j == 0) or \
               (i == self.puzzle_def.height - 1 and j == self.puzzle_def.width - 1)

    def is_inner(self, i, j):
        return (0 < i < self.puzzle_def.height - 1) and (0 < j < self.puzzle_def.width - 1)

    def is_edge(self, i, j):
        return not self.is_inner(i, j) and not self.is_corner(i, j)