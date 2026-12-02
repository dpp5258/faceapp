import 'dart:convert';
import 'dart:io';

import 'package:faceapp_mobile/core/connect_link.dart';
import 'package:faceapp_mobile/core/deep_link.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

/// 扫码直连（深链自动填入）— 对应 `docs/移动端方案/30-扫码直连.md`
///
/// 核心不是"能不能解析"，而是**安全**：自定义 scheme 任何网页都能唤起，
/// 如果不过滤 host，恶意页面就能把用户引到公网服务器上骗账号密码。
///
/// 内外网用例表与 Python 侧共用
/// `tests/fixtures/private_ip_cases.json`（见 `tests/test_connect_link.py`），
/// 这样两边白名单不会各自漂移。
void main() {
  group('内网地址白名单（与 Python 共用用例表）', () {
    final cases = jsonDecode(
      File('../tests/fixtures/private_ip_cases.json').readAsStringSync(),
    ) as Map<String, dynamic>;

    test('必须接受的内网地址', () {
      for (final host in (cases['accept'] as List).cast<String>()) {
        expect(isPrivateIpv4(host), isTrue, reason: '应当接受: $host');
      }
    });

    test('必须拒绝的公网地址与域名', () {
      for (final host in (cases['reject'] as List).cast<String>()) {
        expect(isPrivateIpv4(host), isFalse, reason: '应当拒绝: $host');
      }
    });

    test('用例表不是空的（否则上面两条等于没测）', () {
      expect((cases['accept'] as List), isNotEmpty);
      expect((cases['reject'] as List), isNotEmpty);
    });
  });

  group('parseConnectLink', () {
    test('正常链接解析出 host 与端口', () {
      final t = parseConnectLink(
          'faceapp://connect?host=192.168.1.5&port=8000');
      expect(t, isNotNull);
      expect(t!.host, '192.168.1.5');
      expect(t.port, 8000);
      expect(t.label, '192.168.1.5:8000');
    });

    test('公网 host 必须被拒（钓鱼防线）', () {
      expect(
          parseConnectLink('faceapp://connect?host=8.8.8.8&port=8000'), isNull);
      expect(
          parseConnectLink(
              'faceapp://connect?host=attacker.example.com&port=443'),
          isNull);
    });

    test('scheme / host 不对一律拒绝', () {
      expect(parseConnectLink('http://connect?host=192.168.1.5&port=8000'),
          isNull);
      expect(parseConnectLink('faceapp://other?host=192.168.1.5&port=8000'),
          isNull);
      expect(parseConnectLink('https://192.168.1.5:8000'), isNull);
    });

    test('端口越界或缺失拒绝', () {
      for (final port in ['0', '65536', '-1', 'abc', '']) {
        expect(
            parseConnectLink(
                'faceapp://connect?host=192.168.1.5&port=$port'),
            isNull,
            reason: '端口 $port 应被拒绝');
      }
      expect(parseConnectLink('faceapp://connect?host=192.168.1.5'), isNull);
    });

    test('缺 host 或类型不对拒绝', () {
      expect(parseConnectLink('faceapp://connect?port=8000'), isNull);
      expect(parseConnectLink(null), isNull);
      expect(parseConnectLink(123), isNull);
      expect(parseConnectLink(''), isNull);
      expect(parseConnectLink('  '), isNull);
    });

    test('前后空白会被清掉', () {
      final t = parseConnectLink(
          '  faceapp://connect?host=192.168.1.5&port=8000  ');
      expect(t?.host, '192.168.1.5');
    });
  });

  group('buildConnectLink', () {
    test('与服务端约定的格式一致', () {
      expect(buildConnectLink(host: '192.168.1.5', port: 8000).toString(),
          'faceapp://connect?host=192.168.1.5&port=8000');
    });

    test('生成 → 解析可往返', () {
      final uri = buildConnectLink(host: '10.0.0.7', port: 8123);
      final t = parseConnectLink(uri.toString());
      expect(t, const ConnectTarget(host: '10.0.0.7', port: 8123));
    });
  });

  group('DeepLinks 平台通道', () {
    TestWidgetsFlutterBinding.ensureInitialized();
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;

    tearDown(() => messenger.setMockMethodCallHandler(
        const MethodChannel(DeepLinks.channelName), null));

    test('取冷启动链接', () async {
      messenger.setMockMethodCallHandler(
          const MethodChannel(DeepLinks.channelName), (call) async {
        if (call.method == DeepLinks.consumeMethod) {
          return 'faceapp://connect?host=192.168.1.5&port=8000';
        }
        return null;
      });

      final link = await DeepLinks().consumeInitial();
      expect(link, 'faceapp://connect?host=192.168.1.5&port=8000');
    });

    test('没有链接时返回 null', () async {
      messenger.setMockMethodCallHandler(
          const MethodChannel(DeepLinks.channelName), (call) async => null);
      expect(await DeepLinks().consumeInitial(), isNull);
    });

    test('热启动推送会回调', () async {
      final received = <String>[];
      final links = DeepLinks()..listen(received.add);

      await messenger.handlePlatformMessage(
        DeepLinks.channelName,
        const StandardMethodCodec().encodeMethodCall(
            const MethodCall(DeepLinks.onLinkMethod,
                'faceapp://connect?host=10.0.0.7&port=8000')),
        (_) {},
      );

      expect(received, ['faceapp://connect?host=10.0.0.7&port=8000']);
      links.dispose();
    });

    test('未注册的平台通道不会抛异常（非 Android / 测试环境）', () async {
      // 不设置 mock handler，模拟插件缺失
      messenger.setMockMethodCallHandler(
          const MethodChannel(DeepLinks.channelName), null);
      expect(await DeepLinks().consumeInitial(), isNull);
    });
  });
}
