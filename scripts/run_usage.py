#!/usr/bin/env python3
"""Summarise model usage of one three-stage daily run.

    python3 scripts/run_usage.py qa/daily-2026-11-28 [--json]

Claude: the `result` event of qa/<run>/logs/claude-{a,c}.jsonl (tokens and
reported cost). Codex: every ~/.codex/sessions rollout whose session_meta cwd
is this library and whose start time lies inside the run window from
logs/runner.jsonl; tokens are the last cumulative token_count. Codex has no
cost field, so only tokens are reported. Resumed Codex threads append to the
original rollout, so they are counted once, under the thread's start time.
"""
import glob, json, os, sys
from datetime import datetime, timezone


def iso(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone(timezone.utc)


def claude_usage(log):
    for line in open(log, errors='replace'):
        try:
            j = json.loads(line)
        except ValueError:
            continue
        if j.get('type') == 'result':
            u = j.get('usage', {})
            return {'turns': j.get('num_turns'), 'cost_usd': j.get('total_cost_usd'),
                    'minutes': round(j.get('duration_ms', 0) / 60000, 1),
                    'input': u.get('input_tokens', 0), 'cache_read': u.get('cache_read_input_tokens', 0),
                    'cache_write': u.get('cache_creation_input_tokens', 0), 'output': u.get('output_tokens', 0)}
    return None


def codex_sessions(root, start, end):
    out = []
    for f in glob.glob(os.path.expanduser('~/.codex/sessions/*/*/*/rollout-*.jsonl')):
        meta, last, model = None, None, None
        with open(f, errors='replace') as fh:
            for i, line in enumerate(fh):
                try:
                    j = json.loads(line)
                except ValueError:
                    continue
                p = j.get('payload') if isinstance(j.get('payload'), dict) else {}
                if i == 0:
                    if j.get('type') != 'session_meta' or os.path.realpath(p.get('cwd', '')) != root:
                        break
                    t = iso(p.get('timestamp') or j['timestamp'])
                    if not (start <= t <= end):
                        break
                    meta = t
                if p.get('type') == 'token_count' and p.get('info'):
                    last = p['info']['total_token_usage']
                model = p.get('model') or model
        if meta and last:
            out.append({'start': meta.isoformat(), 'file': os.path.basename(f), 'model': model,
                        'input': last.get('input_tokens', 0), 'cached': last.get('cached_input_tokens', 0),
                        'output': last.get('output_tokens', 0), 'reasoning': last.get('reasoning_output_tokens', 0)})
    return sorted(out, key=lambda r: r['start'])


def main():
    run_dir = os.path.realpath(sys.argv[1])
    root = os.path.realpath(os.path.join(run_dir, '..', '..'))
    events = [json.loads(l) for l in open(os.path.join(run_dir, 'logs', 'runner.jsonl'))]
    start = min(iso(e['at']) for e in events)
    end = max(iso(e['at']) for e in events)
    rep = {'run': os.path.basename(run_dir), 'window_utc': [start.isoformat(), end.isoformat()], 'claude': {}}
    for stage in ('a', 'c'):
        log = os.path.join(run_dir, 'logs', f'claude-{stage}.jsonl')
        if os.path.exists(log):
            rep['claude'][stage] = claude_usage(log)
    rep['codex'] = codex_sessions(root, start, end)
    if '--json' in sys.argv:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
        return
    print(f"{rep['run']}  window(UTC) {start:%m-%d %H:%M} -> {end:%H:%M}")
    tc = 0
    for s, u in rep['claude'].items():
        if u:
            tc += u['cost_usd'] or 0
            print(f"  Claude {s.upper()}: {u['turns']} turns, {u['minutes']} min, ${u['cost_usd']:.2f}, "
                  f"cache_read {u['cache_read']/1e6:.1f}M, cache_write {u['cache_write']/1e3:.0f}k, out {u['output']/1e3:.0f}k")
    print(f"  Claude total: ${tc:.2f}")
    ti = tcache = to = 0
    for r in rep['codex']:
        ti += r['input']; tcache += r['cached']; to += r['output']
        print(f"  Codex {r['start'][11:16]}Z {r['model']}: in {r['input']/1e6:.2f}M (cached {r['cached']/1e6:.2f}M), out {r['output']/1e3:.1f}k")
    print(f"  Codex total ({len(rep['codex'])} threads): in {ti/1e6:.2f}M, cached {tcache/1e6:.2f}M, "
          f"uncached {(ti-tcache)/1e6:.2f}M, out {to/1e3:.0f}k")


if __name__ == '__main__':
    main()
