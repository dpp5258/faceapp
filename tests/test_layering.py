"""分层铁律守卫 — tests/test_layering.py

把 `CONTRIBUTING.md` §1 的两条**依赖方向**规则钉成自动测试：

    1. `features/` 不许 import `services/`、`backend/`、`views/`、`Controllers/`、PyQt6
       —— 纯算法层，零 Qt、零网络、零 SQL、零业务编排
    2. `services/` 不许 import `backend/`
       —— 服务层要能被任何宿主复用（当年桌面端就是直接挂在 services 上的）

## 为什么单独开一个文件

`tests/test_p2_services.py` 已经守了「services 不拉起 Qt」，但它禁的前缀是
`('PyQt6', 'PyQt5', 'views', 'Controllers')` —— **没有 `backend`**。
于是 `services/assessment_service.py` 里那句

    from backend.config import UPLOAD_DIR

在测试里**一直是绿的**，靠人工审计才被发现（已在 2026-12 改成从
`models.paths` 取，见 CONTRIBUTING.md §2.1）。规则写在文档里、却没人守，
就等于没有 —— 本文件把它补上。

## 为什么用 AST 而不是搜关键字

源码的注释和 docstring 里大量提到 `backend` / `PyQt6`（比如
`services/__init__.py` 写着「禁止在本层 import PyQt6」）。只有解析真实
import 语句才能既不误报也不漏报，嵌套在函数里的延迟导入也能扫到
（`ast.walk` 会进入函数体）。
"""

import ast
import glob
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# features/ 的禁用前缀（`models.paths` 不在此列：它是依赖图最底层，任何层都能引用）
FEATURE_FORBIDDEN = ('services', 'backend', 'views', 'Controllers', 'PyQt6', 'PyQt5')

# services/ 的禁用前缀（models 可以，backend 不行）
SERVICE_FORBIDDEN = ('backend',)


def _python_files(layer: str):
    """某一层下的全部 .py（递归；含子包）。"""
    pattern = os.path.join(BASE_DIR, layer, '**', '*.py')
    return sorted(glob.glob(pattern, recursive=True))


def _imported_modules(path: str):
    """产出 `(lineno, module_name)`：文件里**真实**被 import 的模块名。

    相对导入（`from .config import X`，`level > 0`）落在同包内，不算越界，
    统一产出空串跳过。
    """
    with open(path, encoding='utf-8') as fh:
        tree = ast.parse(fh.read(), filename=path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:                      # 相对导入：同包内，跳过
                continue
            yield node.lineno, (node.module or '')


def _violations(layer: str, forbidden) -> list:
    """扫描一层里的越界 import，返回 `路径:行号: import 模块` 形式的清单。"""
    found = []
    for path in _python_files(layer):
        rel = os.path.relpath(path, BASE_DIR)
        for lineno, module in _imported_modules(path):
            if module.split('.')[0] in forbidden:
                found.append(f'{rel}:{lineno}: import {module}')
    return found


def test_scanner_actually_sees_the_layers():
    """守卫的前提：扫描器真的找到了文件。

    没有这条，目录被改名（或 glob 写错）时，越界检查会因为「扫了 0 个文件」
    而**永远通过** —— 一个只会输出绿灯的守卫比没有守卫更糟，因为它让人
    以为有人在守。
    """
    features = _python_files('features')
    services = _python_files('services')
    assert len(features) >= 3, f'features/ 只扫到 {len(features)} 个文件，扫描器可能坏了'
    assert len(services) >= 3, f'services/ 只扫到 {len(services)} 个文件，扫描器可能坏了'


def test_features_layer_does_not_import_upward():
    """铁律 1：features/ 不许 import services / backend / 视图 / Qt。"""
    offenders = _violations('features', FEATURE_FORBIDDEN)
    assert offenders == [], (
        'features/ 是纯算法层，不许反向依赖上层：\n  ' + '\n  '.join(offenders))


def test_services_layer_does_not_import_backend():
    """铁律 2：services/ 不许 import backend。

    历史事故：`services/assessment_service.py` 曾为了拿 `UPLOAD_DIR` 写了
    `from backend.config import UPLOAD_DIR`，服务层因此不再宿主无关。
    路径请一律从 `models.paths` 取（它是依赖图最底层）。
    """
    offenders = _violations('services', SERVICE_FORBIDDEN)
    assert offenders == [], (
        'services/ 要能被任何宿主复用（桌面端/CLI/Web），不许依赖后端层；'
        '路径请从 models.paths 取：\n  ' + '\n  '.join(offenders))


def test_paths_module_stays_at_the_bottom():
    """`models/paths.py` 必须是最底层：只依赖 `os`（外加 typing/__future__）。

    它是唯一允许被任何层 import 的项目内模块。一旦它开始 import 别的项目模块，
    「任何层都能引用它」这个前提就不成立了，依赖图会出现环。
    """
    path = os.path.join(BASE_DIR, 'models', 'paths.py')
    allowed = {'os', 'typing', '__future__'}
    bad = [f'{module}' for _lineno, module in _imported_modules(path)
           if module and module.split('.')[0] not in allowed]
    assert bad == [], f'models/paths.py 只能依赖标准库 os，实际还 import 了: {bad}'
