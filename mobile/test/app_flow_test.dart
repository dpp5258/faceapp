import 'dart:convert';
import 'dart:async';
import 'dart:io';
import 'dart:typed_data';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:image_picker/image_picker.dart';
import 'package:faceapp_mobile/core/api_client.dart';
import 'package:faceapp_mobile/core/store.dart';
import 'package:faceapp_mobile/pages/home_page.dart';
import 'package:faceapp_mobile/pages/auth_page.dart';
import 'package:faceapp_mobile/pages/detect_page.dart';
import 'package:faceapp_mobile/ui/skin_theme.dart';
import 'package:faceapp_mobile/ui/components.dart';
import 'package:faceapp_mobile/pages/report_page.dart';

class MemoryServer implements HttpClientAdapter {
  int status = 200;
  Completer<void>? gate;
  List<Map<String, dynamic>> items = [];
  final requests = <RequestOptions>[];
  @override
  Future<ResponseBody> fetch(RequestOptions options, Stream<Uint8List>? stream,
      Future<void>? cancel) async {
    requests.add(options);
    if (stream != null) await stream.drain<void>();
    if (gate != null) await gate!.future;
    final data = options.path.endsWith('/profile')
        ? {
            'user': {'id': 1, 'username': '小林'},
            'stats': {'n': items.length}
          }
        : options.path.endsWith('/login')
            ? {
                'token': 'new',
                'user': {'id': 1, 'username': '小林'}
              }
            : {'items': items, 'total': items.length, 'page': 1, 'size': 100};
    return ResponseBody.fromString(
        jsonEncode(status == 200
            ? data
            : {
                'detail': {'code': 'UNAUTHORIZED', 'message': 'expired'}
              }),
        status,
        headers: {
          Headers.contentTypeHeader: [Headers.jsonContentType]
        });
  }

  @override
  void close({bool force = false}) {}
}

class ControlledPicker extends ImagePicker {
  final result = Completer<XFile?>();
  int calls = 0;
  @override
  Future<XFile?> pickImage(
      {required ImageSource source,
      double? maxWidth,
      double? maxHeight,
      int? imageQuality,
      CameraDevice preferredCameraDevice = CameraDevice.rear,
      bool requestFullMetadata = true}) {
    calls++;
    return result.future;
  }
}

void main() {
  late ApiClient api;
  late MemoryServer server;
  setUp(() {
    SharedPreferences.setMockInitialValues({});
    server = MemoryServer();
    api = ApiClient(
        dio: Dio(BaseOptions(validateStatus: (_) => true))
          ..httpClientAdapter = server);
    api.setServer('192.168.1.2', 8000);
  });
  testWidgets('取消拍照不上传，等待相机期间不会重复打开', (tester) async {
    final picker = ControlledPicker();
    await tester.pumpWidget(MaterialApp(
        theme: SkinTheme.theme,
        home: Scaffold(
            body: DetectPage(api: api, picker: picker, onSaved: () {}))));
    await tester.scrollUntilVisible(find.text('单张拍照'), 300);
    await tester.tap(find.text('单张拍照'));
    await tester.pump();
    await tester.tap(find.text('单张拍照'));
    expect(picker.calls, 1);
    picker.result.complete(null);
    await tester.pumpAndSettle();
    expect(find.text('已取消选择'), findsOneWidget);
    expect(server.requests, isEmpty);
    expect(tester.takeException(), isNull);
  });
  testWidgets('照片确认前不上传，失败后重试复用幂等键', (tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final directory = Directory.systemTemp.createTempSync('skin-ui-test-');
    final photo = File('${directory.path}/photo.png');
    photo.writeAsBytesSync(base64Decode(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='));
    addTearDown(() {
      photo.deleteSync();
      directory.deleteSync();
    });
    final picker = ControlledPicker();
    picker.result.complete(XFile.fromData(photo.readAsBytesSync(),
        path: photo.path, name: 'photo.png'));
    await tester.pumpWidget(MaterialApp(
        theme: SkinTheme.theme,
        home: Scaffold(
            body: DetectPage(api: api, picker: picker, onSaved: () {}))));
    await tester.scrollUntilVisible(find.text('单张拍照'), 300);
    await tester.tap(find.text('单张拍照'));
    await tester
        .runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
    await tester.pumpAndSettle();
    expect(find.text('确认这次的照片'), findsOneWidget);
    expect(server.requests, isEmpty);
    server.status = 500;
    await tester.ensureVisible(find.text('确认并开始检测'));
    await tester.runAsync(() async {
      await tester.tap(find.text('确认并开始检测'));
      await Future<void>.delayed(const Duration(milliseconds: 100));
    });
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('使用本次照片重试'));
    await tester.runAsync(() async {
      await tester.tap(find.text('使用本次照片重试'));
      await Future<void>.delayed(const Duration(milliseconds: 100));
    });
    await tester.pumpAndSettle();
    expect(server.requests.length, 2);
    expect(server.requests[0].headers['Idempotency-Key'], isNotEmpty);
    expect(server.requests[1].headers['Idempotency-Key'],
        server.requests[0].headers['Idempotency-Key']);
    expect(tester.takeException(), isNull);
  });
  test('切换服务器清掉旧令牌', () {
    api.setToken('secret');
    api.setServer('192.168.1.3', 8000);
    expect(api.hasToken, isFalse);
  });
  testWidgets('首页详情防连点，切栏后旧响应不再弹出报告', (tester) async {
    server.items = [
      {
        'id': 1,
        'skin_score': 60,
        'create_time': '2026-12-02',
        'quality_flag': 'ok'
      }
    ];
    await tester.pumpWidget(
        MaterialApp(theme: SkinTheme.theme, home: HomePage(api: api)));
    await tester.pumpAndSettle();
    server.gate = Completer<void>();
    expect(tester.widget<ScoreSummary>(find.byType(ScoreSummary)).item.id, 1);
    await tester.tap(find.byType(ScoreSummary));
    await tester.pump(const Duration(milliseconds: 350));
    await tester.tap(find.byType(ScoreSummary));
    await tester.pump(const Duration(milliseconds: 350));
    expect(server.requests.where((r) => r.path.endsWith('/1')).length, 1,
        reason: '${server.requests.map((r) => r.path).toList()}');
    await tester.tap(find.text('我的').last);
    await tester.pump();
    server.gate!.complete();
    await tester.pumpAndSettle();
    expect(find.byType(ReportPage), findsNothing);
    expect(find.text('连接设置'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
  test('旧请求迟到的401不能删除重新登录后的令牌', () async {
    api.setToken('old');
    await AppStore.saveToken('old');
    server.status = 401;
    server.gate = Completer<void>();
    final request = api.profile();
    final done = expectLater(request, throwsA(isA<ApiException>()));
    await Future<void>.delayed(Duration.zero);
    api.setToken('new');
    await AppStore.saveToken('new');
    server.gate!.complete();
    await done;
    expect(api.hasToken, isTrue);
    expect(await AppStore.loadToken(), 'new');
  });
  test('旧客户端的401不能删除另一台电脑的新令牌', () async {
    api.setToken('old-server');
    await AppStore.saveToken('old-server');
    server.status = 401;
    server.gate = Completer<void>();
    final request = api.profile();
    final done = expectLater(request, throwsA(isA<ApiException>()));
    await Future<void>.delayed(Duration.zero);
    await AppStore.saveToken('new-server');
    server.gate!.complete();
    await done;
    expect(await AppStore.loadToken(), 'new-server');
  });
  test('受保护接口401清理会话；登录失败不触发全局过期', () async {
    var expired = 0;
    api.onUnauthorized = () => expired++;
    api.setToken('expired');
    await AppStore.saveToken('expired');
    server.status = 401;
    await expectLater(api.profile(), throwsA(isA<ApiException>()));
    expect(expired, 1);
    expect(await AppStore.loadToken(), isNull);
    await expectLater(api.login('user', 'wrong'), throwsA(isA<ApiException>()));
    expect(expired, 1);
  });
  testWidgets('四栏可以切换，零记录提供真实引导和趋势空态', (tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
        MaterialApp(theme: SkinTheme.theme, home: HomePage(api: api)));
    await tester.pumpAndSettle();
    expect(find.text('开始第一份肌肤记录'), findsOneWidget);
    await tester.tap(find.text('检测').last);
    await tester.pumpAndSettle();
    expect(find.text('拍摄前的三个小准备'), findsOneWidget);
    await tester.tap(find.text('记录').last);
    await tester.pumpAndSettle();
    expect(find.text('还没有检测记录'), findsOneWidget);
    await tester.tap(find.text('趋势'));
    await tester.pumpAndSettle();
    expect(find.text('让时间慢慢给出答案'), findsOneWidget);
    await tester.tap(find.text('我的').last);
    await tester.pumpAndSettle();
    expect(find.text('小林'), findsOneWidget);
    expect(find.text('连接设置'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
  testWidgets('注册密码不一致时不发请求', (tester) async {
    await tester.pumpWidget(MaterialApp(
        theme: SkinTheme.theme, home: AuthPage(api: api, onReady: (_) {})));
    await tester.tap(find.text('创建账号'));
    await tester.pumpAndSettle();
    final fields = find.byType(TextFormField);
    await tester.enterText(fields.at(0), '小林');
    await tester.enterText(fields.at(1), 'abc12345');
    await tester.enterText(fields.at(2), 'different');
    await tester.tap(find.text('注册并登录'));
    await tester.pump();
    expect(find.text('两次输入的密码不一致'), findsOneWidget);
    expect(server.requests, isEmpty);
  });
}
