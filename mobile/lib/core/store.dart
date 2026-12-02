// FaceApp 手机端 — 本地存储（服务器地址 / 令牌）
//
// 只存两样东西：电脑的局域网地址、登录令牌。
// **不存业务数据**：历史与照片都在电脑上，手机端只是瘦客户端。

import 'package:shared_preferences/shared_preferences.dart';

class AppStore {
  static const _kHost = 'server_host';
  static const _kPort = 'server_port';
  static const _kToken = 'auth_token';
  static Future<void> _tokenWrites = Future<void>.value();

  static Future<T> _changeToken<T>(
      Future<T> Function(SharedPreferences) change) {
    final operation = _tokenWrites
        .then((_) async => change(await SharedPreferences.getInstance()));
    _tokenWrites = operation.then<void>((_) {},
        onError: (Object error, StackTrace stack) {});
    return operation;
  }

  static Future<void> saveServer(String host, int port) async {
    final sp = await SharedPreferences.getInstance();
    await sp.setString(_kHost, host);
    await sp.setInt(_kPort, port);
  }

  static Future<({String host, int port})> loadServer() async {
    final sp = await SharedPreferences.getInstance();
    return (host: sp.getString(_kHost) ?? '', port: sp.getInt(_kPort) ?? 8000);
  }

  static Future<String?> loadToken() async {
    final sp = await SharedPreferences.getInstance();
    final t = sp.getString(_kToken);
    return (t == null || t.isEmpty) ? null : t;
  }

  static Future<void> saveToken(String? token) => _changeToken((sp) async {
        if (token == null || token.isEmpty) {
          await sp.remove(_kToken);
        } else {
          await sp.setString(_kToken, token);
        }
      });

  /// 条件删除与登录写入串行，迟到的旧响应不能删除新令牌。
  static Future<bool> removeTokenIfMatches(String token) =>
      _changeToken((sp) async {
        if (sp.getString(_kToken) != token) return false;
        await sp.remove(_kToken);
        return true;
      });
}
