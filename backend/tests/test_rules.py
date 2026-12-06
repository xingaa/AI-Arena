import pytest
from backend.app.domain.rules import INITIAL_FEN, RulesAdapter, square


def position(pieces, turn='red'):
    return RulesAdapter({square(sq): p for sq, p in pieces.items()}, turn)


def test_initial_and_coordinate_roundtrip():
    board = RulesAdapter.from_fen(INITIAL_FEN)
    assert len(board.board) == 32
    assert board.fen() == INITIAL_FEN
    assert len(board.legal_moves()) == 44
    board = board.pushed('b2e2').pushed('b9c7')
    assert board.board[4, 2] == 'C' and board.board[2, 7] == 'n'
    assert board.turn == 'red'
    assert RulesAdapter.from_fen(board.fen()).ascii() == board.ascii()


def perft(board, depth):
    moves = board.legal_moves()
    return len(moves) if depth == 1 else sum(perft(board.pushed(move), depth - 1) for move in moves)


def test_reference_perft():
    # Independent published reference: github.com/nguyenpham/FelicityEgtb/blob/master/docs/Perft.md
    board = RulesAdapter.from_fen(INITIAL_FEN)
    assert perft(board, 2) == 1920
    assert perft(board, 3) == 79666


@pytest.mark.parametrize('extra,move,allowed', [
    ({'b0': 'N', 'b1': 'P'}, 'b0c2', False),
    ({'b0': 'N'}, 'b0c2', True),
    ({'c0': 'B', 'd1': 'P'}, 'c0e2', False),
    ({'c0': 'B'}, 'c0e2', True),
    ({'c4': 'B'}, 'c4e6', False),
    ({'a2': 'C', 'a4': 'P', 'a7': 'r'}, 'a2a7', True),
    ({'a2': 'C', 'a7': 'r'}, 'a2a7', False),
    ({'a2': 'C', 'a4': 'P', 'a5': 'p', 'a7': 'r'}, 'a2a7', False),
    ({'d0': 'A'}, 'd0c1', False),
    ({'d0': 'A'}, 'd0e1', True),
    ({'a3': 'P'}, 'a3b3', False),
    ({'a5': 'P'}, 'a5b5', True),
    ({'a5': 'P'}, 'a5a4', False),
    ({}, 'e0e1', True),
    ({}, 'e0c0', False),
    ({'a1': 'R', 'a3': 'P'}, 'a1a5', False),
])
def test_piece_constraints(extra, move, allowed):
    board = position({'e0': 'K', 'e9': 'k', 'e5': 'P', **extra})
    assert (move in board.legal_moves()) == allowed


def test_flying_general_and_self_check():
    board = position({'e0': 'K', 'e9': 'k', 'e5': 'R'})
    assert 'e5d5' not in board.legal_moves()
    assert 'e5e9' not in board.legal_moves()  # never capture general
    board = position({'e0': 'K', 'd9': 'k', 'e5': 'R', 'e8': 'r'})
    assert 'e5d5' not in board.legal_moves()
    assert 'e5e8' in board.legal_moves()


@pytest.mark.parametrize('extra,check', [({'e8': 'R', 'd8': 'R', 'f8': 'R'}, True),
                                        ({'d8': 'R', 'f8': 'R', 'a8': 'R'}, False)])
def test_mate_and_stalemate(extra, check):
    board = position({'e0': 'K', 'e9': 'k', 'e5': 'P', **extra}, 'black')
    assert board.in_check() == check
    assert board.legal_moves() == []


def test_black_rules_symmetry():
    board = RulesAdapter.from_fen(INITIAL_FEN)
    mirror = RulesAdapter({(8-x, 9-y): p.swapcase() for (x, y), p in board.board.items()}, 'black')
    def reflect(move):
        return ''.join(chr(97 + 8 - (ord(move[i])-97)) + str(9-int(move[i+1])) for i in (0, 2))
    assert set(map(reflect, board.legal_moves())) == set(mirror.legal_moves())


def test_xiangqi_fen_non_capture_counter():
    # XQBase FEN spec: count plies since the last capture, including pawn moves.
    board = RulesAdapter.from_fen(INITIAL_FEN).pushed('a3a4').pushed('a6a5')
    assert board.halfmove == 2
    assert board.fen().split()[4:] == ['2', '2']
    board = board.pushed('a4a5')
    assert board.halfmove == 0
