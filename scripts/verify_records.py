"""Optional independent rule cross-check. Run only in the isolated oracle venv.

No move selection: validates already recorded moves and compares legal sets.
cchess is NOT a runtime or ordinary test dependency and is not vendored.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app.domain.rules import RulesAdapter

ORACLE_COMMIT = '543d3d11b0cf49f298429957ee66113a5e4ba1b0'


def main():
    import cchess
    parser = argparse.ArgumentParser()
    parser.add_argument('records', nargs='*', default=['artifacts/phase0-real-game.json', 'artifacts/mock-game-40.json', 'artifacts/phase0-mock.json',
                                                     'artifacts/mock-game-120.json', *[f'artifacts/load-game-{i}.json' for i in range(1,6)]])
    args = parser.parse_args()
    results = []
    for name in args.records:
        record = json.loads((ROOT/name).read_text(encoding='utf-8'))
        oracle = cchess.Board(record['initial_fen'])
        own = RulesAdapter.from_fen(record['initial_fen'])
        positions = 0
        for entry in record['history']:
            reference_legal = {move.uci() for move in oracle.legal_moves}
            assert set(own.legal_moves()) == reference_legal, f'{name}: legal set mismatch at ply {entry["ply"]}'
            move = cchess.Move.from_uci(entry['move'])
            assert move in oracle.legal_moves, f'{name}: independent rejection at ply {entry["ply"]}'
            oracle.push(move)
            own = own.pushed(entry['move'])
            assert oracle.fen() == entry['fen_after'] == own.fen(), f'{name}: FEN mismatch at ply {entry["ply"]}'
            positions += 1
        results.append({'record':name,'accepted_plies':positions,'legal_sets_equal':True,'all_fens_equal':True})
    report = {'passed':True, 'oracle':'windshadow233/python-chinese-chess', 'commit':ORACLE_COMMIT,
              'scope':'Rule checks only; no engine, move selection, or external API; isolated test-only installation.', 'records':results}
    (ROOT/'artifacts/independent-rules.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True))


if __name__ == '__main__':
    main()
