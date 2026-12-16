"""Определение изменённых модулей: git diff или явный каталог."""
import subprocess
from pathlib import Path
from .parser import parse_functions


def module_bsl_files(root: Path, cfg: dict):
    """Все модули в выгрузке конфигурации."""
    cfg_dir = root / cfg['sources']['config_dir']
    return sorted(cfg_dir.rglob('Ext/' + cfg['sources']['module_ext'].replace('Ext/', '', 1)
                                if False else 'Module.bsl'))


def changed_files(root: Path, ref: str):
    """Файлы, изменённые относительно git-рефа (учёт shallow-клона CI)."""
    for candidate in (ref, f'origin/{ref}', f'origin/{ref}...HEAD', f'{ref}...HEAD'):
        r = subprocess.run(['git', '-c', 'core.quotepath=false', 'diff', '--name-only', f'{candidate}...HEAD'],
                           cwd=root, capture_output=True, text=True)
        if r.returncode == 0:
            return [Path(root / line.strip()) for line in r.stdout.splitlines() if line.strip()]
    raise RuntimeError(f'Не удалось вычислить diff относительно {ref}: {r.stderr.strip()}')


def collect_functions(root: Path, cfg: dict, diff_ref: str | None):
    """Собирает функции для анализа.

    Возвращает список словарей: {module, path, func, params, exported, body, metrics}.
    Если diff_ref задан — только модули, изменённые относительно рефа; иначе — все.
    """
    ext_suffix = cfg['sources']['module_ext'].split('/')[-1]  # Module.bsl
    if diff_ref:
        files = [p for p in changed_files(root, diff_ref) if p.name == ext_suffix and p.exists()]
    else:
        files = [p for p in module_bsl_files(root, cfg) if p.name == ext_suffix]

    result = []
    for path in files:
        text = path.read_text(encoding='utf-8-sig', errors='replace')
        module_name = path.parent.parent.name
        for fn in parse_functions(text):
            result.append({
                'module': module_name,
                'path': str(path.relative_to(root)),
                **fn,
            })
    return result


def build_coverage_index(root: Path, cfg: dict) -> set:
    """Индекс вызовов 'Модуль.Функция' по всем тестовым файлам проекта."""
    import re
    tcfg = cfg.get('tests', {})
    index = set()
    for rel in tcfg.get('paths', []):
        d = Path(root) / rel
        if not d.exists():
            continue
        exts = tuple(tcfg.get('extensions', ['.bsl']))
        for f in d.rglob('*'):
            if f.suffix not in exts:
                continue
            text = f.read_text(encoding='utf-8-sig', errors='replace')
            for m, fn in re.findall(r'([\w]+)\.([\w]+)\s*\(', text):
                index.add(f'{m}.{fn}')
    return index
