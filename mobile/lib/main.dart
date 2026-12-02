import 'package:flutter/material.dart';
import 'core/api_client.dart';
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
  ApiClient? _api;
  String _phase = 'loading';
  String? _error;
  bool _expired = false;
  int _session = 0;
  @override
  void initState() {
    super.initState();
    _restore();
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
      _bind(api);
      if (server.host.isEmpty) {
        setState(() => _phase = 'connect');
        return;
      }
      await api.ping();
      if (api.hasToken) await api.profile();
      if (mounted) setState(() => _phase = api.hasToken ? 'home' : 'login');
    } catch (e) {
      if (!mounted) return;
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
        'connect' => ConnectPage(onReady: _connected, initialError: _error),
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
