"""Markdown-рендер отчёта."""

HEADERS = {
    'covered': '✅ Уже покрыто',
    'unit_test': '🟢 Покрыть юнит-тестом',
    'integration': '🔵 Интеграционный тест',
    'non_unit': '🟣 E2E (Vanessa)',
    'nondeterministic': '🟡 Сначала рефакторинг',
    'skip_wrapper': '⚪ Пропустить (обёртка)',
    'low_priority': '⚪ Низкий приоритет',
}


def render(groups: dict, explanations: dict | None = None) -> str:
    out = ['## BSL Test Triage — рекомендации по новым функциям', '']
    if explanations:
        out += [explanations.get('intro', ''), '']
    order = ['unit_test', 'integration', 'non_unit', 'nondeterministic',
             'skip_wrapper', 'low_priority', 'covered']
    for cat in order:
        items = groups.get(cat)
        if not items:
            continue
        out.append(f"### {HEADERS[cat]} ({len(items)})")
        out.append('')
        for it in items:
            m = it['metrics']
            out.append(f"**`{it['module']}.{it['name']}`** — {it['path']}:{it['start_line']}")
            out.append('')
            for r in it['reasons']:
                out.append(f"- {r}")
            if explanations and it['name'] in explanations.get('functions', {}):
                out.append('')
                out.append(f"> 🤖 {explanations['functions'][it['name']]}")
            if explanations and it['name'] in explanations.get('tests', {}):
                out.append('')
                out.append('```bsl')
                out.append(explanations['tests'][it['name']])
                out.append('```')
            out.append('')
    return '\n'.join(out)
