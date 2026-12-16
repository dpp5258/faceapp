"""使用 Python 标准库生成可离线打开的肌肤小岛网页。"""
from pathlib import Path
import subprocess
import sys

project = Path(__file__).resolve().parent
subprocess.run([sys.executable, '-X', 'utf8', str(project / 'enhance.py')], check=True)
fragment = (project / 'scene.html').read_text(encoding='utf-8')
# 网页不依赖作者电脑上的工具或外部 CDN，队友克隆后即可构建。
document = '''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="可探索的三维肌肤健康小岛与卡通医院交互原型">
<title>肌肤小岛 · 皮肤观察与护理</title>
<link rel="icon" href="data:,">
<script src="lighthouse/gate.js"></script>
<script src="office/preferences.js"></script>
<link rel="stylesheet" href="office/office.css">
<script src="office/room.js"></script>
<script src="office/office.js"></script>
<link rel="stylesheet" href="lighthouse/guard.css">
<script type="module" src="lighthouse/guard.mjs"></script>
<style>html,body{margin:0;padding:0}body{background:#dce7e8}</style>
</head>
<body>
''' + fragment + '\n</body>\n</html>\n'
(project / 'index.html').write_text(document, encoding='utf-8')
print('已生成 web/index.html，可直接使用浏览器打开。')
