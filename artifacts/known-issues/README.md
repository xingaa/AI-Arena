# 历史失败证据：FEN 计数器

2026-12-04 的独立规则校验发现：原实现将兵卒前进也视为 FEN 第五字段的清零条件。中国象棋 FEN 的该字段应计双方连续未吃子的半回合数，只在吃子后清零。

`mock-game-40-before-fen-counter-fix.json` 第 12 半回合 `i6i5` 首次呈现差异：原导出 counter=0，独立规则库 counter=2。棋盘、行棋方、合法走法一致。这个计数器未参与 arena-xq-v1 的重复/步数和棋判定，因此没有改变这些对局的胜负；但棋谱兼容性有缺陷。

已修正 `RulesAdapter.pushed()`，新增回归测试，并重新实际运行 4/40/120 半回合模拟赛和 5 场并发赛。旧证据保留在本目录，不能算作修复后的验收。根目录 `artifacts/` 同名测试棋谱是重新运行的真实 HTTP 测试输出，不是改写旧棋谱。原始两 Codex 棋手短赛没有兵卒步，未受此问题影响，原始证据保持不变。

来源：[中国象棋 FEN 规范](https://www.xqbase.com/protocol/cchess_fen.htm)；独立规则库 commit 与比对结果见 [`../independent-rules.json`](../independent-rules.json)。
