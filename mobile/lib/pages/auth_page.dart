import 'package:flutter/material.dart';
import '../core/api_client.dart';
import '../ui/components.dart';
import '../ui/skin_theme.dart';

class AuthPage extends StatefulWidget {
  const AuthPage(
      {super.key,
      required this.api,
      required this.onReady,
      this.onConnection,
      this.expired = false});
  final ApiClient api;
  final void Function(Map<String, dynamic> user) onReady;
  final VoidCallback? onConnection;
  final bool expired;
  @override
  State<AuthPage> createState() => _AuthPageState();
}

class _AuthPageState extends State<AuthPage> {
  final _form = GlobalKey<FormState>();
  final _name = TextEditingController(),
      _password = TextEditingController(),
      _confirm = TextEditingController();
  bool _register = false, _busy = false, _visible = false;
  String? _error;
  @override
  void dispose() {
    _name.dispose();
    _password.dispose();
    _confirm.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_busy || !_form.currentState!.validate()) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final data = _register
          ? await widget.api.register(_name.text.trim(), _password.text)
          : await widget.api.login(_name.text.trim(), _password.text);
      if (mounted) {
        widget.onReady(Map<String, dynamic>.from(data['user'] as Map));
      }
    } catch (e) {
      if (mounted) setState(() => _error = friendlyError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
      body: SafeArea(
          child: Form(
              key: _form,
              child: ListView(padding: const EdgeInsets.all(28), children: [
                const SizedBox(height: 44),
                const Text('SkinTrack',
                    style: TextStyle(
                        fontSize: 20,
                        letterSpacing: 1.2,
                        fontWeight: FontWeight.w500,
                        color: SkinTheme.accent)),
                const SizedBox(height: 36),
                Text(_register ? '从今天，开始记录。' : '欢迎回来。',
                    style: const TextStyle(
                        fontSize: 30, fontWeight: FontWeight.w500)),
                const SizedBox(height: 12),
                QuietLabel(
                    _register ? '创建一个账号，保存你的肌肤变化。' : '登录电脑端同一账号，继续你的肌肤记录。'),
                if (widget.expired)
                  const Padding(
                      padding: EdgeInsets.only(top: 16),
                      child: QuietLabel('登录已过期，请重新登录。照片不会自动重新上传。')),
                const SizedBox(height: 32),
                TextFormField(
                    controller: _name,
                    enabled: !_busy,
                    textInputAction: TextInputAction.next,
                    decoration: InputDecoration(
                        labelText: '用户名',
                        helperText: _register ? '1–6 个字符' : null),
                    validator: (s) => s == null || s.trim().isEmpty
                        ? '请输入用户名'
                        : _register && s.trim().length > 6
                            ? '用户名最多 6 个字符'
                            : null),
                const SizedBox(height: 16),
                TextFormField(
                    controller: _password,
                    enabled: !_busy,
                    obscureText: !_visible,
                    decoration: InputDecoration(
                        labelText: '密码',
                        helperText: _register ? '6–20 个字符' : null,
                        suffixIcon: IconButton(
                            tooltip: _visible ? '隐藏密码' : '显示密码',
                            onPressed: () =>
                                setState(() => _visible = !_visible),
                            icon: Icon(_visible
                                ? Icons.visibility_off_outlined
                                : Icons.visibility_outlined))),
                    validator: (s) => s == null || s.isEmpty
                        ? '请输入密码'
                        : _register && (s.length < 6 || s.length > 20)
                            ? '密码需为 6–20 个字符'
                            : null),
                if (_register) ...[
                  const SizedBox(height: 16),
                  TextFormField(
                      controller: _confirm,
                      enabled: !_busy,
                      obscureText: true,
                      decoration: const InputDecoration(labelText: '确认密码'),
                      validator: (s) =>
                          s != _password.text ? '两次输入的密码不一致' : null)
                ],
                const SizedBox(height: 24),
                if (_error != null) ...[
                  Text(_error!,
                      style: const TextStyle(color: Color(0xFFA15037))),
                  const SizedBox(height: 16)
                ],
                FilledButton(
                    onPressed: _busy ? null : _submit,
                    child: Text(_busy
                        ? '请稍候…'
                        : _register
                            ? '注册并登录'
                            : '登录')),
                const SizedBox(height: 12),
                TextButton(
                    onPressed: _busy
                        ? null
                        : () => setState(() {
                              _register = !_register;
                              _error = null;
                              _form.currentState?.reset();
                            }),
                    child: Text(_register ? '已有账号，去登录' : '创建账号')),
                if (widget.onConnection != null)
                  TextButton(
                      onPressed: _busy ? null : widget.onConnection,
                      child: const Text('更换电脑连接')),
                const SizedBox(height: 24),
                const QuietLabel('数据保存在你连接的电脑上。请在信任的局域网中使用。'),
              ]))));
}
