import argparse
import csv
import os
import pygame

from core.defs import PuzzleDefinition
from core import board as board_module
from ui.headless import BoardUi


def load_partial_solution_csv(board, csv_path):
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        for row in reader:
            if not row or len(row) < 4:
                continue

            i = int(row[0])
            j = int(row[1])
            piece_id = int(row[2])
            orientation = int(row[3])

            piece = board.puzzle_def.all[piece_id]
            board.put_piece(i, j, piece, orientation)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("-conf", required=True)
    parser.add_argument("-hints", default=None)
    parser.add_argument("-load", default=None, help="CSV produit par save_board_csv()")
    args = parser.parse_args()

    puzzle_def = PuzzleDefinition()
    puzzle_def.load(args.conf, args.hints)

    board = board_module.Board(puzzle_def)

    if args.load:
        load_partial_solution_csv(board, args.load)
    else:
        board.randomize()
        board.heuristic_orientation()

    for i in range(puzzle_def.height):
        for j in range(puzzle_def.width):
            if board.board[i][j]:
                board.marks[i][j] = board.board[i][j].piece_def.id

    ui = BoardUi(board)
    ui.init()

    score = board.evaluate()
    os.makedirs("img", exist_ok=True)
    ui.save(f"img/partial_solution_{score}_with_marks.jpg", marks=True)
    ui.save(f"img/partial_solution_{score}_without_marks.jpg", marks=False)

    pygame.quit()