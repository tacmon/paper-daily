#!/bin/bash
# Stage 0 without a model: run the source patrol and write a short report for stage A.
#   stage0_patrol.sh <run-dir>
# Query tuning (research_queries.json) is left to stage A, which updates it for the next day.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; RUN_DIR="$1"; REP="$RUN_DIR/codex-reports/00-patrol.md"
mkdir -p "$RUN_DIR/codex-reports" "$RUN_DIR/logs"; cd "$ROOT" || exit 2
{
  echo "# 00 来源巡查（脚本执行，未经模型）"; echo
  echo "执行时间：$(date -Iseconds)"; echo
  timeout 300 .runtime/semantic-venv/bin/python prototype_v2/prepare.py > "$RUN_DIR/logs/prepare.log" 2>&1
  echo "- prepare.py 退出码：$?（日志 logs/prepare.log）"
  timeout 60 python3 prototype_v2/open_workbench.py --ensure > "$RUN_DIR/logs/workbench.log" 2>&1
  echo "- open_workbench --ensure 退出码：$?"
  echo "- 当天日期：$(python3 paper_library.py today 2>/dev/null)"
  echo; echo "## 各篇状态"; echo
  for m in papers/*/metadata.json; do
    python3 -c "import json,sys;m=json.load(open(sys.argv[1]));print('-',m.get('id') or sys.argv[1].split('/')[1],m.get('status'),(m.get('title') or '')[:70])" "$m"
  done
  echo; echo "## 来源状态（harvest-status.json 摘要）"; echo
  python3 - <<'PY'
import json
try:
    h=json.load(open('prototype_v2/data/harvest-status.json'))
    items=h.get('sources') or h.get('results') or h
    bad=[(k,v) for k,v in (items.items() if isinstance(items,dict) else enumerate(items)) if isinstance(v,dict) and v.get('status') not in ('ok','complete','completed',None)]
    print(f"- 非正常来源 {len(bad)} 项：" + '；'.join(f"{v.get('name',k)}={v.get('status')}" for k,v in bad[:12]))
except Exception as e:
    print(f'- 读取失败：{e}')
PY
  echo; echo "## 候选 shortlist"; echo
  cat prototype_v2/data/daily-shortlist.md 2>/dev/null || echo "（无 daily-shortlist.md）"
} > "$REP"
cp prototype_v2/data/daily-shortlist.json "$RUN_DIR/codex-reports/" 2>/dev/null
echo "patrol report: $REP"
