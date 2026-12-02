import 'package:flutter/material.dart';
import '../core/api_client.dart';
import '../core/connect_link.dart';
import '../core/store.dart';
import '../ui/components.dart';
import '../ui/skin_theme.dart';

class ConnectPage extends StatefulWidget {
  const ConnectPage(
      {super.key,
      required this.onReady,
      this.settings = false,
      this.initialError,
      this.initialTarget});
  final void Function(ApiClient api) onReady;
  final bool settings;
  final String? initialError;

  /// 扫码深链带进来的地址（`faceapp://connect?host=..&port=..`）。
  /// 非空时优先于本地已存的地址，并且**只预填、不自动连接**。
  final ConnectTarget? initialTarget;
  @override
  State<ConnectPage> createState() => _ConnectPageState();
}

class _ConnectPageState extends State<ConnectPage> {
  final _form = GlobalKey<FormState>();
  final _host = TextEditingController();
  final _port = TextEditingController(text: '8000');
  bool _busy = false;
  bool _fromQr = false;
  String? _error;
  Map<String, dynamic>? _info;
  @override
  void initState() {
    super.initState();
    _error = widget.initialError;
    final target = widget.initialTarget;
    if (target != null) {
      // 扫码来的地址优先。**不能**再走 AppStore.loadServer()，
      // 否则异步读回来会把刚填好的地址覆盖掉。
      _host.text = target.host;
      _port.text = '${target.port}';
      _fromQr = true;
    } else {
      AppStore.loadServer().then((s) {
        if (!mounted) return;
        _host.text = s.host;
        _port.text = '${s.port}';
      });
    }
  }

  @override
  void dispose() {
    _host.dispose();
    _port.dispose();
    super.dispose();
  }

  Future<void> _connect({bool testOnly = false}) async {    if (_busy || !_form.currentState!.validate()) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      // 独立客户端测试新地址，绝不向另一个服务发送原令牌。
      final api = ApiClient()
        ..setServer(_host.text.trim(), int.parse(_port.text));
      final info = await api.ping();
      if (!mounted) return;
      setState(() => _info = info);
      if (testOnly) return;
      final old = await AppStore.loadServer();
      final changed =
          old.host != _host.text.trim() || old.port != int.parse(_port.text);
      if (changed) await AppStore.saveToken(null);
      await AppStore.saveServer(_host.text.trim(), int.parse(_port.text));
      if (!changed) api.setToken(await AppStore.loadToken());
      if (mounted) widget.onReady(api);
    } catch (e) {
      if (mounted) setState(() => _error = friendlyError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text(widget.settings ? '连接设置' : '连接你的电脑')),
        body: Form(
            key: _form,
            child: ListView(padding: const EdgeInsets.all(24), children: [
              const SizedBox(height: 24),
              const Align(
                  alignment: Alignment.centerLeft,
                  child: Icon(Icons.hub_outlined,
                      size: 44, color: SkinTheme.accent)),
              const SizedBox(height: 24),
              const Text('让每次记录，\n在同一处相遇。',
                  style: TextStyle(
                      fontSize: 30, height: 1.35, fontWeight: FontWeight.w500)),
              const SizedBox(height: 16),
              const QuietLabel('手机负责拍摄，电脑负责分析和保存。请让两台设备连接同一 Wi-Fi，并启动电脑端服务。'),
              if (_fromQr) ...[
                const SizedBox(height: 16),
                SurfaceCard(
                    child: Row(children: [
                  const Icon(Icons.qr_code_2,
                      size: 22, color: SkinTheme.accent),
                  const SizedBox(width: 12),
                  Expanded(
                      child: QuietLabel(
                          '地址已从二维码填入：${_host.text}:${_port.text}\n'
                          '这不代表已连接 —— 请确认是你自己的电脑，再点下方按钮。')),
                ])),
              ],
              const SizedBox(height: 28),
              TextFormField(
                  controller: _host,
                  enabled: !_busy,
                  autocorrect: false,
                  decoration: const InputDecoration(
                      labelText: '电脑地址', hintText: '192.168.1.100'),
                  validator: (s) => s == null ||
                          s.trim().isEmpty ||
                          !RegExp(r'^[a-zA-Z0-9.\-]+$').hasMatch(s.trim())
                      ? '请填写 IP 或主机名，不包含 http:// 和端口'
                      : null),
              const SizedBox(height: 16),
              TextFormField(
                  controller: _port,
                  enabled: !_busy,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: '端口'),
                  validator: (s) {
                    final n = int.tryParse(s ?? '');
                    return n == null || n < 1 || n > 65535
                        ? '请输入 1–65535 之间的端口'
                        : null;
                  }),
              const SizedBox(height: 12),
              const SizedBox(height: 12),
              if (_error != null) ...[
                Text(_error!,
                    style:
                        const TextStyle(color: Color(0xFFA15037), height: 1.6)),
                const SizedBox(height: 16)
              ],
              FilledButton(
                  onPressed: _busy ? null : () => _connect(),
                  child: Text(_busy
                      ? '正在连接…'
                      : widget.settings
                          ? '保存并连接'
                          : '连接并继续')),
              TextButton(
                  onPressed: _busy ? null : () => _connect(testOnly: true),
                  child: const Text('测试连接')),
              if (_info != null)
                SurfaceCard(
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                      const Text('连接成功',
                          style: TextStyle(fontWeight: FontWeight.w600)),
                      const SizedBox(height: 8),
                      QuietLabel(
                          '算法 ${_info!['algorithm_version'] ?? '未知'}\n地址 ${_host.text}:${_port.text}'),
                    ])),
              const SizedBox(height: 24),
              const ExpansionTile(
                  tilePadding: EdgeInsets.zero,
                  title: Text('在哪里找到电脑地址？', style: TextStyle(fontSize: 14)),
                  children: [
                    QuietLabel(
                        '在电脑的网络设置中查找当前 Wi-Fi 的 IPv4 地址。若连接失败，检查电脑防火墙是否允许服务端口。\n启动命令：'),
                    SelectableText(
                        'python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000',
                        style: TextStyle(fontSize: 12, height: 1.6)),
                  ]),
            ])),
      );
}
