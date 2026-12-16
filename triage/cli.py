"""CLI вход: python -m triage.cli --dir <каталог> | --diff <реф> [--report stdout|gitlab-mr]"""
import argparse
import sys
from pathlib import Path

import yaml

from .sources import collect_functions
from .metrics import enrich, classify, CATEGORY_TITLES
from .sources import build_coverage_index
from .explain import explain
from .report.render import render
from .report import gitlab_mr


def main():
    ap = argparse.ArgumentParser(prog='bsl-test-triage',
                                 description='Оценка функций 1С: какие стоит покрыть юнит-тестами')
    ap.add_argument('--config', default='triage.yml')
    ap.add_argument('--dir', help='Каталог с .bsl для анализа (вне выгрузки; напр., examples)')
    ap.add_argument('--diff', help='Git-реф: анализировать только изменённые модули (напр., main)')
    ap.add_argument('--report', choices=['stdout', 'gitlab-mr'], help='Переопределить report.mode')
    ap.add_argument('--no-llm', action='store_true', help='Не вызывать LLM (шаблонные причины)')
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding='utf-8'))
    # Корень РЕПОЗИТОРИЯ, а не cwd: джоба может запускаться из подкаталога
    import subprocess
    r = subprocess.run(['git', 'rev-parse', '--show-toplevel'],
                       capture_output=True, text=True)
    root = Path(r.stdout.strip()) if r.returncode == 0 else Path.cwd()

    if args.dir:
        # Демо-режим: анализ каталога .bsl как «виртуальных модулей»
        from .parser import parse_functions
        funcs = []
        for bsl in sorted(Path(args.dir).glob('*.bsl')):
            text = bsl.read_text(encoding='utf-8-sig', errors='replace')
            module = bsl.stem
            for fn in parse_functions(text):
                funcs.append({'module': module, 'path': str(bsl), **fn})
    else:
        funcs = collect_functions(root, cfg, args.diff)

    if not funcs:
        print('Изменённых функций не найдено — анализировать нечего.')
        return 0

    funcs = [enrich(f, cfg) for f in funcs]
    coverage = set() if args.dir else build_coverage_index(root, cfg)
    for f in funcs:
        cat, reasons = classify(f, cfg, coverage)
        f['category'], f['reasons'] = cat, reasons

    groups = {}
    for f in funcs:
        groups.setdefault(f['category'], []).append(f)

    explanations = None
    if not args.no_llm:
        # LLM получает только значимые категории; обёртки можно не тратить токены
        interesting = [f for f in funcs if f['category'] in ('unit_test', 'integration', 'nondeterministic')]
        explanations = explain(interesting, cfg)

    md = render(groups, explanations)

    mode = args.report or cfg['report']['mode']
    if mode == 'gitlab-mr':
        gitlab_mr.publish(md, cfg)
        print('Отчёт опубликован комментарием в MR.')
    else:
        print(md)
    return 0


if __name__ == '__main__':
    sys.exit(main())
