"""安全写入 LLM API Key — scripts/set_ai_key.py

为什么要有这个脚本：

    Key 不该出现在聊天记录、工单、截图、命令行参数（会被 shell history 记下）
    里。这个脚本用 `getpass` 从终端读，**输入过程不回显、不落 shell 历史**，
    写好 .env 后立刻做一次联网校验，只打印状态码与错误信息，**绝不打印 Key**。

用法（在项目根目录）：

    python scripts/set_ai_key.py                    # 交互式
    python scripts/set_ai_key.py --provider deepseek
    python scripts/set_ai_key.py --check            # 只校验现有 Key，不写入

写入目标是 `.env`（已在 .gitignore 中，永不入库）。
不会覆盖文件里的其它变量，只增改 AI 相关的几行。
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(BASE_DIR, '.env')
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

PROVIDER_KEY_ENV = {
    'deepseek': 'DEEPSEEK_API_KEY',
    'dashscope': 'DASHSCOPE_API_KEY',
}


def _mask(key: str) -> str:
    """只露头尾，足够确认"是不是这把"，又不足以复原。"""
    if len(key) <= 10:
        return '*' * len(key)
    return f'{key[:6]}...{key[-4:]} ({len(key)} 字符)'


def _read_env_lines() -> list:
    if not os.path.exists(ENV_PATH):
        return []
    with open(ENV_PATH, encoding='utf-8') as f:
        return f.read().splitlines()


def _upsert(lines: list, name: str, value: str) -> list:
    """把 NAME=value 写进行列表：存在就替换，不存在就追加。"""
    out, done = [], False
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith('#') and '=' in stripped:
            key = stripped.split('=', 1)[0].strip()
            if key == name:
                out.append(f'{name}={value}')
                done = True
                continue
        out.append(line)
    if not done:
        out.append(f'{name}={value}')
    return out


def _write_env(lines: list) -> None:
    # 写前备份，避免把用户已有的 .env 弄坏
    if os.path.exists(ENV_PATH):
        import shutil
        shutil.copy2(ENV_PATH, ENV_PATH + '.bak')
    with open(ENV_PATH, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines).rstrip('\n') + '\n')


def _validate(key: str) -> str | None:
    if not key:
        return 'Key 为空'
    if key != key.strip():
        return 'Key 前后有空白（复制时带上了空格/换行）'
    if any(c in key for c in '"\''):
        return 'Key 里含引号（不要把引号一起复制进来）'
    if ' ' in key or '\t' in key:
        return 'Key 里含空格'
    if not key.isascii():
        return 'Key 含非 ASCII 字符（可能复制成了中文标点）'
    return None


def check(provider: str | None = None, key: str | None = None) -> int:
    """拿 Key 打一次最小请求，只报告状态码/错误信息。返回 0 表示可用。"""
    from features.skin_analysis.agent import SkinAnalysisAgent, resolve_ai_config
    import httpx

    cfg = resolve_ai_config(api_key=key or None, provider=provider)
    if not cfg['api_key']:
        print('✗ 没有可用的 Key（.env 与环境变量里都没找到）')
        return 2

    print(f"  提供方 : {cfg['provider']}")
    print(f"  端点   : {cfg['base_url']}")
    print(f"  模型   : {cfg['model']}")
    print(f"  Key    : {_mask(cfg['api_key'])}")
    print('  正在校验…')

    url = cfg['base_url'].rstrip('/') + '/chat/completions'
    payload = {'model': cfg['model'],
               'messages': [{'role': 'user', 'content': 'hi'}],
               'max_tokens': 1, 'stream': False}
    headers = {'Authorization': f"Bearer {cfg['api_key']}",
               'Content-Type': 'application/json'}
    try:
        with httpx.Client(timeout=30) as c:
            r = c.post(url, json=payload, headers=headers)
        if r.status_code == 200:
            print('  ✓ Key 有效，可以正常生成建议')
            return 0
        body = r.text[:300]
        print(f'  ✗ 校验失败 HTTP {r.status_code}')
        print(f'    响应: {body}')
        if r.status_code in (401, 403):
            print('    → Key 无效/被吊销/无权限，请到提供方控制台重新生成')
        elif r.status_code == 404:
            print('    → 模型名或端点不对，检查 AI_MODEL / AI_BASE_URL')
        elif r.status_code == 429:
            print('    → 额度或频率限制')
        return 1
    except Exception as e:                                    # noqa: BLE001
        print(f'  ✗ 连不上: {e}')
        print('    → 检查网络/代理；DeepSeek 与 DashScope 都需要能出公网')
        return 3


def main() -> int:
    ap = argparse.ArgumentParser(description='安全写入 LLM API Key 到 .env')
    ap.add_argument('--provider', choices=sorted(PROVIDER_KEY_ENV),
                    help='提供方；不给则交互选择')
    ap.add_argument('--check', action='store_true',
                    help='只校验现有 Key，不写入')
    ap.add_argument('--no-verify', action='store_true', help='写入后不做联网校验')
    args = ap.parse_args()

    print('=' * 58)
    print(' LLM API Key 配置')
    print('=' * 58)
    print(f' .env 位置: {ENV_PATH}')
    print()

    if args.check:
        return check(args.provider)

    provider = args.provider
    if not provider:
        print(' 选择提供方：')
        print('   1) deepseek   （推荐：https://platform.deepseek.com 取 Key）')
        print('   2) dashscope  （阿里云通义千问）')
        choice = input(' 输入 1 或 2 [1]: ').strip() or '1'
        provider = 'deepseek' if choice == '1' else 'dashscope'

    key_env = PROVIDER_KEY_ENV[provider]
    print()
    print(f' 请粘贴 {provider} 的 API Key，输入过程不回显（粘贴后按回车）：')
    try:
        key = getpass.getpass(' Key: ').strip()
    except (KeyboardInterrupt, EOFError):
        print('\n已取消')
        return 1

    err = _validate(key)
    if err:
        print(f' ✗ {err}')
        return 1
    print(f' 收到: {_mask(key)}')

    lines = _read_env_lines()
    lines = _upsert(lines, 'AI_PROVIDER', provider)
    lines = _upsert(lines, key_env, key)
    _write_env(lines)
    print(f' ✓ 已写入 {ENV_PATH}（旧文件备份为 .env.bak）')
    print(f'   写入项: AI_PROVIDER={provider}')
    print(f'           {key_env}=（已设置）')

    if args.no_verify:
        return 0

    print()
    rc = check(provider=provider, key=key)
    print()
    if rc == 0:
        print(' 下一步：重启后端服务让配置生效')
        print('   python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000')
    else:
        print(' Key 已写入但校验未通过，产品仍可用（自动走本地规则建议）。')
        print(' 换到有效 Key 后重跑：python scripts/set_ai_key.py --check')
    return rc


if __name__ == '__main__':
    sys.exit(main())
