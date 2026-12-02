/// 深链解析与校验 — mobile/lib/core/connect_link.dart
///
/// 深链格式：
/// ```
/// faceapp://connect?host=192.168.1.5&port=8000
/// ```
/// 由电脑端落地页（`http://<ip>:8000/`）上的「在 App 中打开」按钮触发。
///
/// ## 为什么要校验，而不是直接采信
///
/// 自定义 scheme **没有任何归属验证** —— 任何网页、任何 App 都能唤起
/// `faceapp://`。如果不加过滤，恶意页面完全可以给出：
/// ```
/// faceapp://connect?host=attacker.example.com&port=443
/// ```
/// 用户扫码后看到输入框「已经填好了」，再点一下「连接并继续」，
/// 账号密码就直接送到攻击者服务器。这是深链最典型的钓鱼面。
///
/// 所以这里**只接受内网 / 非路由 IPv4**：
/// `10.0.0.0/8`、`172.16.0.0/12`、`192.168.0.0/16`、`100.64.0.0/10`、`169.254.0.0/16`。
/// 域名一律拒绝 —— 局域网直连本来就该用 IP，电脑端二维码里给的也是 IP。
///
/// 另一条防线：本模块只负责**解析**，调用方只做**预填**，
/// 绝不自动连接。用户仍要亲手点一次「连接并继续」。
///
/// ## 跨语言一致性
/// 电脑端 `backend/qr.py` 生成的就是这个格式；`tests/test_connect_link.py`
/// 会校验服务端**只**产出内网地址，与这里的白名单对齐。
library;

/// scheme / host 约定。改动必须同步：`AndroidManifest.xml` 的 intent-filter、
/// `MainActivity.kt` 的 `extract()`、`backend/main.py` 的落地页按钮。
const String kConnectScheme = 'faceapp';
const String kConnectHost = 'connect';

class ConnectTarget {
  const ConnectTarget({required this.host, required this.port});

  final String host;
  final int port;

  /// 展示用：`192.168.1.5:8000`
  String get label => '$host:$port';

  @override
  String toString() => 'ConnectTarget($host:$port)';

  @override
  bool operator ==(Object other) =>
      other is ConnectTarget && other.host == host && other.port == port;

  @override
  int get hashCode => Object.hash(host, port);
}

final RegExp _ipv4Pattern = RegExp(r'^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$');

/// 是否为内网 / 非路由 IPv4。
///
/// 只认这几段，公网地址与域名一律返回 false（见文件头部的安全说明）。
bool isPrivateIpv4(String host) {
  final m = _ipv4Pattern.firstMatch(host);
  if (m == null) return false;

  final octets = <int>[];
  for (var i = 1; i <= 4; i++) {
    final v = int.tryParse(m.group(i)!);
    if (v == null || v > 255) return false;
    octets.add(v);
  }

  final a = octets[0];
  final b = octets[1];

  if (a == 10) return true;                       // 10.0.0.0/8
  if (a == 172 && b >= 16 && b <= 31) return true; // 172.16.0.0/12
  if (a == 192 && b == 168) return true;           // 192.168.0.0/16
  if (a == 100 && b >= 64 && b <= 127) return true; // 100.64.0.0/10（CGNAT / Tailscale）
  if (a == 169 && b == 254) return true;           // 169.254.0.0/16（链路本地）
  return false;
}

/// 解析深链。任何不合规都返回 null —— 调用方**必须**把它当成「什么都没发生」，
/// 不要弹"链接无效"之类的提示（否则恶意页面就能靠弹窗做存在性试探）。
ConnectTarget? parseConnectLink(Object? link) {
  if (link is! String) return null;
  final text = link.trim();
  if (text.isEmpty) return null;

  final uri = Uri.tryParse(text);
  if (uri == null) return null;
  if (uri.scheme.toLowerCase() != kConnectScheme) return null;
  if (uri.host.toLowerCase() != kConnectHost) return null;

  final host = (uri.queryParameters['host'] ?? '').trim();
  if (!isPrivateIpv4(host)) return null;

  final port = int.tryParse((uri.queryParameters['port'] ?? '').trim());
  if (port == null || port < 1 || port > 65535) return null;

  return ConnectTarget(host: host, port: port);
}

/// 生成深链（测试与服务端契约对齐用；App 本身不生成）。
Uri buildConnectLink({required String host, required int port}) =>
    Uri(scheme: kConnectScheme, host: kConnectHost, queryParameters: {
      'host': host,
      'port': '$port',
    });
