import 'package:flutter/material.dart';
import 'core/api_client.dart';
import 'core/connect_link.dart';
import 'core/deep_link.dart';
import 'core/store.dart';
import 'pages/auth_page.dart';
import 'pages/connect_page.dart';
import 'pages/home_page.dart';
import 'ui/skin_theme.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const FaceApp());
}

class FaceApp extends StatefulWidget {
  const FaceApp({super.key});
  @override
  State<FaceApp> createState() => _FaceAppState();
}

class _FaceAppState extends State<FaceApp> {
  final _navigator = GlobalKey<NavigatorState>();
  final _deepLinks = DeepLinks();
  ApiClient? _api;
  String _phase = 'loading';
  String? _error;
  bool _expired = false;
  int _session = 0;

  /// 由 `faceapp://connect?...` 带进来的地址（扫码直连）。
  /// 一旦非空，就说明用户表达了"我要连这台电脑"，优先级高于本地已存的地址。
  ConnectTarget? _fromLink;

  @override
  void initState() {
    super.initState();
    _restore();
    _listenDeepLinks();
  }

  @override
  void dispose() {
    _deepLinks.dispose();
    super.dispose();
  }

  /// 冷启动（链接把 App 拉起）+ 热启动（singleTop → onNewIntent）两条入口。
  Future<void> _listenDeepLinks() async {
    _deepLinks.listen(_onLink);
    final initial = await _deepLinks.consumeInitial();
    if (initial != null) _onLink(initial);
  }

  /// 处理一条深链。
  ///
  /// 解析失败时**静默忽略**：不弹提示、不报错。自定义 scheme 任何网页都能唤起，
  /// 如果对"无效链接"给出可见反馈，就等于给了恶意页面一个存在性探针。
  /// 校验规则见 `core/connect_link.dart`（只接受内网 IPv4）。
  void _onLink(String link) {
    final target = parseConnectLink(link);
    if (target == null) return;
    if (!mounted) return;
    _navigator.currentState?.popUntil((route) => route.isFirst);
    setState(() {
      _fromLink = target;
      _phase = 'connect';
      _error = null;
      _session++;
    });
  }

  void _bind(ApiClient api) {
    _api?.deactivate();
    _api = api;
    api.onUnauthorized = () {
      if (!mounted || _phase != 'home') return;
      _navigator.currentState?.popUntil((route) => route.isFirst);
      setState(() {
        _expired = true;
        _phase = 'login';
        _session++;
      });
    };
  }

  Future<void> _restore() async {
    try {
      final server = await AppStore.loadServer();
      final api = await ApiClient.create();
      if (!mounted) return;
      // 深链优先：用户刚扫码指了一台电脑，别被本地旧地址覆盖
      if (_fromLink != null) return;
      _bind(api);
      if (server.host.isEmpty) {
        setState(() => _phase = 'connect');
        return;
      }
      await api.ping();
      if (api.hasToken) await api.profile();
      if (!mounted || _fromLink != null) return;
      setState(() => _phase = api.hasToken ? 'home' : 'login');
    } catch (e) {
      if (!mounted) return;
      if (_fromLink != null) return;
      if (e is ApiException && e.status == 401) {
        setState(() {
          _phase = 'login';
          _expired = true;
        });
      } else {
        setState(() {
          _phase = 'connect';
          _error = friendlyError(e);
        });
      }
    }
  }

  Future<void> _connected(ApiClient api) async {
    _navigator.currentState?.popUntil((route) => route.isFirst);
    _bind(api);
    setState(() {
      _phase = 'loading';
      _error = null;
      // 深链已经兑现（地址已存进 AppStore），清掉以免下次启动又被它抢走
      _fromLink = null;
      _session++;
    });
    try {
      if (api.hasToken) await api.profile();
      if (mounted) {
        setState(() {
          _phase = api.hasToken ? 'home' : 'login';
          _expired = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          if (e is ApiException && e.status == 401) {
            _phase = 'login';
            _expired = true;
          } else {
            _phase = 'connect';
            _error = friendlyError(e);
          }
        });
      }
    }
  }

  void _settings() => _navigator.currentState?.push(MaterialPageRoute(
      builder: (_) => ConnectPage(settings: true, onReady: _connected)));
  @override
  Widget build(BuildContext context) => MaterialApp(
      title: 'SkinTrack',
      debugShowCheckedModeBanner: false,
      theme: SkinTheme.theme,
      navigatorKey: _navigator,
      home: switch (_phase) {
        'connect' => ConnectPage(
            key: ValueKey('connect-$_session'),
            initialTarget: _fromLink,
            onReady: _connected,
            initialError: _error),
        'login' => AuthPage(
            key: ValueKey('auth-$_session'),
            api: _api!,
            expired: _expired,
            onConnection: _settings,
            onReady: (_) => setState(() {
                  _phase = 'home';
                  _expired = false;
                  _session++;
                })),
        'home' => HomePage(
            key: ValueKey('home-$_session'),
            api: _api!,
            onConnection: _settings,
            onSignOut: () => setState(() {
                  _phase = 'login';
                  _session++;
                  _expired = false;
                })),
        _ => const Scaffold(
              body: Center(
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
            Text('SkinTrack',
                style: TextStyle(fontSize: 28, color: SkinTheme.accent)),
            SizedBox(height: 24),
            CircularProgressIndicator(strokeWidth: 2),
          ]))),
      });
}
