"""Independent Xiangqi move validator. Coordinates: a0 is red's left rook.

No engine, move ranking, opening database, or third-party source code.
Draw policy is deliberately outside this adapter.
"""
from dataclasses import dataclass

INITIAL_FEN = 'rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w - - 0 1'


def other(side):
    return 'black' if side == 'red' else 'red'


def side_of(piece):
    return 'red' if piece.isupper() else 'black'


def square(text):
    return ord(text[0]) - 97, int(text[1])


def coord(x, y):
    return chr(97 + x) + str(y)


@dataclass
class RulesAdapter:
    board: dict
    turn: str = 'red'
    halfmove: int = 0
    fullmove: int = 1

    @classmethod
    def from_fen(cls, fen):
        fields = fen.split()
        rows = fields[0].split('/')
        if len(rows) != 10 or fields[1] not in ('w', 'b'):
            raise ValueError('Invalid FEN')
        board = {}
        for y, row in zip(range(9, -1, -1), rows):
            x = 0
            for p in row:
                if p.isdigit():
                    x += int(p)
                elif p in 'KABNRCPkabnrcp':
                    board[x, y] = p
                    x += 1
                else:
                    raise ValueError('Invalid piece')
            if x != 9:
                raise ValueError('Invalid row')
        if list(board.values()).count('K') != 1 or list(board.values()).count('k') != 1:
            raise ValueError('Exactly two generals required')
        return cls(board, 'red' if fields[1] == 'w' else 'black',
                   int(fields[4]) if len(fields) > 4 else 0,
                   int(fields[5]) if len(fields) > 5 else 1)

    def ascii(self):
        return [''.join(self.board.get((x, y), '.') for x in range(9)) for y in range(9, -1, -1)]

    def fen(self):
        rows = []
        for row in self.ascii():
            out, empty = '', 0
            for p in row:
                if p == '.':
                    empty += 1
                else:
                    out += (str(empty) if empty else '') + p
                    empty = 0
            rows.append(out + (str(empty) if empty else ''))
        return '/'.join(rows) + f" {'w' if self.turn == 'red' else 'b'} - - {self.halfmove} {self.fullmove}"

    def position_key(self):
        return ' '.join(self.fen().split()[:2])

    def targets(self, src):
        x, y = src
        p = self.board[src]
        kind, side = p.upper(), side_of(p)
        palace = range(0, 3) if side == 'red' else range(7, 10)
        out = []
        if kind in ('R', 'C'):
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny, screen = x + dx, y + dy, False
                while 0 <= nx <= 8 and 0 <= ny <= 9:
                    dst = (nx, ny)
                    occupied = dst in self.board
                    if kind == 'R':
                        out.append(dst)
                        if occupied:
                            break
                    elif not screen:
                        if occupied:
                            screen = True
                        else:
                            out.append(dst)
                    elif occupied:
                        out.append(dst)
                        break
                    nx, ny = nx + dx, ny + dy
        elif kind == 'N':
            for dx, dy in ((1, 2), (-1, 2), (1, -2), (-1, -2), (2, 1), (2, -1), (-2, 1), (-2, -1)):
                leg = (x + (dx // 2 if abs(dx) == 2 else 0), y + (dy // 2 if abs(dy) == 2 else 0))
                if leg not in self.board:
                    out.append((x + dx, y + dy))
        elif kind == 'B':
            for dx, dy in ((2, 2), (2, -2), (-2, 2), (-2, -2)):
                ny = y + dy
                if (ny <= 4 if side == 'red' else ny >= 5) and (x + dx // 2, y + dy // 2) not in self.board:
                    out.append((x + dx, ny))
        elif kind in ('A', 'K'):
            steps = ((1, 1), (1, -1), (-1, 1), (-1, -1)) if kind == 'A' else ((1, 0), (-1, 0), (0, 1), (0, -1))
            out += [(x + dx, y + dy) for dx, dy in steps if 3 <= x + dx <= 5 and y + dy in palace]
        elif kind == 'P':
            out.append((x, y + (1 if side == 'red' else -1)))
            if (y >= 5 if side == 'red' else y <= 4):
                out += [(x - 1, y), (x + 1, y)]
        return [dst for dst in out if 0 <= dst[0] <= 8 and 0 <= dst[1] <= 9
                and (dst not in self.board or side_of(self.board[dst]) != side)]

    def in_check(self, side=None):
        side = side or self.turn
        king = next(sq for sq, p in self.board.items() if p == ('K' if side == 'red' else 'k'))
        enemy_king = next(sq for sq, p in self.board.items() if p == ('k' if side == 'red' else 'K'))
        if king[0] == enemy_king[0] and not any((king[0], y) in self.board for y in range(min(king[1], enemy_king[1]) + 1, max(king[1], enemy_king[1]))):
            return True
        return any(king in self.targets(src) for src, p in self.board.items() if side_of(p) != side)

    def pushed(self, move):
        src, dst = square(move[:2]), square(move[2:])
        board = self.board.copy()
        captured = board.get(dst)
        p = board.pop(src)
        board[dst] = p
        # Xiangqi FEN counts non-capturing plies; a pawn advance is not a reset.
        # This counter is informational and never supplies arena draw decisions.
        return RulesAdapter(board, other(self.turn), 0 if captured else self.halfmove + 1,
                            self.fullmove + (self.turn == 'black'))

    def legal_moves(self):
        moves = []
        for src, p in self.board.items():
            if side_of(p) != self.turn:
                continue
            for dst in self.targets(src):
                if self.board.get(dst, '').upper() == 'K':
                    continue  # Generals are never captured; mate/stalemate ends play.
                move = coord(*src) + coord(*dst)
                if not self.pushed(move).in_check(self.turn):
                    moves.append(move)
        return sorted(moves)
