E = 0
S = 1
W = 2
N = 3

TYPE_CORNER = 0
TYPE_EDGE = 1
TYPE_INNER = 2


class PieceDef:
    def __init__(self, id, E=0, S=0, W=0, N=0, copy_idx=0, base_id=None):
        self.id = id
        self.colors = [E, S, W, N]
        self.copy_idx = copy_idx
        self.base_id = id if base_id is None else base_id
        gray_count = self.colors.count(0)
        if gray_count == 2:
            self.type = TYPE_CORNER
        elif gray_count == 1:
            self.type = TYPE_EDGE
        else:
            self.type = TYPE_INNER

    def get_color(self, idx):
        return self.colors[idx]

    def set_color(self, idx, color):
        self.colors[idx] = color

    def get_type(self):
        return self.type

    def __repr__(self):
        return f"PieceDef(id={self.id}, base_id={self.base_id}, copy={self.copy_idx}, colors={self.colors})"


class PuzzleDefinition:
    def __init__(self):
        self.height = 0
        self.width = 0
        self.edge_colors = 0
        self.inner_color = 0
        self.corners = []
        self.edges = []
        self.inner = []
        self.hints = []
        self.all = {}
        self.pieces = []
        self.base_to_ids = {}

    def _append_piece(self, piece):
        self.pieces.append(piece)
        self.all[piece.id] = piece
        self.base_to_ids.setdefault(piece.base_id, []).append(piece.id)
        if piece.get_type() == TYPE_CORNER:
            self.corners.append(piece)
        elif piece.get_type() == TYPE_EDGE:
            self.edges.append(piece)
        else:
            self.inner.append(piece)

    def load(self, filename, hints=None, second_copy=False):
        self.pieces = []
        self.hints = []
        self.corners = []
        self.edges = []
        self.inner = []
        self.all = {}
        self.base_to_ids = {}

        with open(filename, "r") as f:
            header = f.readline().strip().split(",")
            height, width, edge_colors, inner_colors = header[:4]
            self.height = int(height)
            self.width = int(width)
            self.edge_colors = int(edge_colors)
            self.inner_color = int(inner_colors)

            raw_pieces = []
            for _ in range(self.height * self.width):
                line = f.readline().strip()
                items = line.split(",")
                items = [int(x) if x else 0 for x in items]
                items.extend([0] * (5 - len(items)))
                raw_pieces.append(items[:5])

        for items in raw_pieces:
            piece_id, cE, cS, cW, cN = items
            self._append_piece(PieceDef(piece_id, cE, cS, cW, cN, copy_idx=0, base_id=piece_id))

        if second_copy:
            offset = self.height * self.width
            for items in raw_pieces:
                piece_id, cE, cS, cW, cN = items
                dup_id = piece_id + offset
                self._append_piece(PieceDef(dup_id, cE, cS, cW, cN, copy_idx=1, base_id=piece_id))

        if hints:
            with open(hints, "r") as f:
                for line in f.readlines():
                    i, j, piece_id, piece_orientation = line.strip().split(",")
                    i = int(i)
                    j = int(j)
                    piece_id = int(piece_id)
                    piece_orientation = int(piece_orientation)
                    if piece_id not in self.all and second_copy:
                        base_id = ((piece_id - 1) % (self.height * self.width)) + 1
                        piece_id = self.base_to_ids.get(base_id, [base_id])[0]
                    self.hints.append((i, j, piece_id, piece_orientation))


class PieceRef:
    def __init__(self, piece_def, dir, i, j):
        self.piece_def = piece_def
        self.dir = dir
        self.i = i
        self.j = j

    def get_color(self, pos):
        idx = (pos - self.dir) % 4
        return self.piece_def.get_color(idx)

    def set_color(self, pos, color):
        idx = (pos - self.dir) % 4
        self.piece_def.set_color(idx, color)