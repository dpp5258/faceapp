// AI 建议（SSE）与趋势接口的客户端测试 + 建议卡片交互
//
// 这两条链路都是"服务端说了算、客户端只渲染"，所以测试重点是：
//   · SSE 能不能正确地**增量**解析（而不是攒完才一次性拿到）
//   · 服务端降级成规则建议时，界面要**标明来源**，不能冒充 AI 写的
//   · 趋势接口拿不到时要能静默回退，不能让趋势页变白

import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:faceapp_mobile/core/api_client.dart';
import 'package:faceapp_mobile/pages/report_page.dart';

const _jsonHeaders = {
  Headers.contentTypeHeader: [Headers.jsonContentType]
};
const _sseHeaders = {
  Headers.contentTypeHeader: ['text/event-stream']
};

class FakeServer implements HttpClientAdapter {
  FakeServer({
    this.trendBody,
    this.sseText,
    this.aiStatus = 200,
    this.aiErrorBody = '',
    this.trendStatus = 200,
  });

  Map<String, dynamic>? trendBody;
  String? sseText;
  int aiStatus;
  String aiErrorBody;
  int trendStatus;
  final requests = <RequestOptions>[];

  @override
  Future<ResponseBody> fetch(RequestOptions options, Stream<Uint8List>? stream,
      Future<void>? cancel) async {
    requests.add(options);
    if (stream != null) await stream.drain<void>();

    final path = options.path;
    if (path.contains('/api/trend')) {
      return ResponseBody.fromString(
          jsonEncode(trendBody ?? const {'status': 'empty', 'reason': '无'}),
          trendStatus,
          headers: _jsonHeaders);
    }
    if (path.contains('/ai')) {
      if (aiStatus != 200) {
        return ResponseBody.fromString(aiErrorBody, aiStatus,
            headers: _jsonHeaders);
      }
      // ResponseBody.fromString 的 stream 本身就是 `Stream.value(字节)`，
      // 请求侧用 ResponseType.stream 时 dio 会把 ResponseBody 原样作为 data 交出。
      return ResponseBody.fromString(sseText ?? '', 200, headers: _sseHeaders);
    }
    return ResponseBody.fromString('{}', 200, headers: _jsonHeaders);
  }

  @override
  void close({bool force = false}) {}
}

ApiClient _client(FakeServer server) {
  final dio = Dio(BaseOptions(
    connectTimeout: const Duration(seconds: 5),
    receiveTimeout: const Duration(seconds: 30),
    headers: {'Accept': 'application/json'},
    validateStatus: (_) => true,
  ));
  dio.httpClientAdapter = server;
  return ApiClient(dio: dio)..setServer('127.0.0.1', 8000);
}

String _sse(List<Map<String, String>> frames) =>
    frames.map((f) => 'event: ${f['event']}\ndata: ${f['data']}\n\n').join();

const _sampleResult = {
  'id': 42,
  'skin_score': 54.8,
  'quality_flag': 'ok',
  'algorithm_version': 'cv-1.3.0',
  'analysis_edge': 1200,
  'frame_count': 1,
  'acne_score': 60.0,
  'pore_score': 70.0,
  'redness_score': 80.0,
  'uniform_score': 90.0,
  'regions': {},
};

void main() {
  group('GET /api/trend', () {
    test('解析服务端报告并带上 days 参数', () async {
      final server = FakeServer(trendBody: {
        'status': 'ok',
        'reason': '',
        'points': [
          {'id': 1, 'create_time': '2026-12-01 10:00:00', 'skin_score': 60.0},
        ],
        'protocol': {'algorithm_version': 'cv-1.3.0'},
        'protocol_label': '算法 cv-1.3.0 · 分析长边 1200 · 1 帧 · 手机',
        'counts': {'total': 5},
        'min_points': 3,
      });
      final api = _client(server);

      final d = await api.trend(days: 30);
      expect(d['status'], 'ok');
      expect((d['points'] as List).length, 1);
      expect(d['min_points'], 3);

      final req = server.requests.single;
      // 代码里传的是绝对 URL，所以 options.uri.path 才是路径判断依据
      expect(req.uri.path, '/api/trend');
      expect(req.queryParameters['days'], 30);
    });

    test('不传 days 时不带 query（表示全部时间）', () async {
      final server = FakeServer(trendBody: const {'status': 'empty'});
      final api = _client(server);
      await api.trend();
      expect(server.requests.single.queryParameters.containsKey('days'), isFalse);
    });

    test('非 0 状态也能原样读出 reason', () async {
      const reason = '同口径共有 4 条记录，但最近 7 天里只有 1 条（画趋势至少要 3 条）。'
          '把时间范围调大（如选「全部」）就能看到完整曲线。';
      final server = FakeServer(trendBody: const {
        'status': 'window_too_narrow',
        'reason': reason,
      });
      final d = await _client(server).trend(days: 7);
      expect(d['status'], 'window_too_narrow');
      // 客户端不改写服务端文案 —— 它是趋势判定的唯一真源
      expect('${d['reason']}', reason);
    });
  });

  group('POST /api/assessments/{id}/ai（SSE）', () {
    test('逐块解析，且 chunk 顺序拼接正确', () async {
      final server = FakeServer(
          sseText: _sse([
        {
          'event': 'meta',
          'data': jsonEncode({'record_id': 42, 'ai_enabled': true}),
        },
        {'event': 'chunk', 'data': jsonEncode({'text': '## core'})},
        {'event': 'chunk', 'data': jsonEncode({'text': '_summary'})},
        {'event': 'chunk', 'data': jsonEncode({'text': '\n保持简洁。'})},
        {
          'event': 'done',
          'data': jsonEncode({
            'source': 'ai',
            'detail': '## core_summary\n保持简洁。',
            'data_status': 'ok',
            'persisted': true,
          }),
        },
      ]));
      final api = _client(server);

      final events = <Map<String, dynamic>>[];
      await for (final ev in api.aiSuggestion(42)) {
        events.add(ev);
      }

      expect(events.map((e) => e['event']).toList(),
          ['meta', 'chunk', 'chunk', 'chunk', 'done']);

      final chunks = events
          .where((e) => e['event'] == 'chunk')
          .map((e) => '${(e['data'] as Map)['text']}')
          .join();
      expect(chunks, '## core_summary\n保持简洁。');

      final done = events.last['data'] as Map;
      expect(done['data_status'], 'ok');
      expect('${done['detail']}', contains('保持简洁'));
    });

    test('忽略 : ping 保活行与 CRLF', () async {
      final sse = ': ping\r\n\r\n'
          'event: chunk\r\ndata: ${jsonEncode({'text': '甲'})}\r\n\r\n'
          ': ping\r\n\r\n'
          'event: done\r\ndata: ${jsonEncode({'detail': '甲', 'data_status': 'ok'})}\r\n\r\n';
      final api = _client(FakeServer(sseText: sse));

      final events = <String>[];
      await for (final ev in api.aiSuggestion(1)) {
        events.add('${ev['event']}');
      }
      expect(events, ['chunk', 'done']);
    });

    test('规则兜底：done 里没有 chunk，只有 detail', () async {
      final server = FakeServer(
          sseText: _sse([
        {
          'event': 'meta',
          'data': jsonEncode({'record_id': 1, 'ai_enabled': false}),
        },
        {
          'event': 'done',
          'data': jsonEncode({
            'source': 'rule',
            'detail': '### 指标建议\n- 泛红偏低',
            'data_status': 'ai_failed',
            'persisted': true,
          }),
        },
      ]));
      final api = _client(server);

      final events = <Map<String, dynamic>>[];
      await for (final ev in api.aiSuggestion(1)) {
        events.add(ev);
      }
      expect(events.where((e) => e['event'] == 'chunk'), isEmpty);
      expect('${(events.last['data'] as Map)['detail']}', contains('指标建议'));
    });

    test('404 抛 ApiException 并带出服务端 code', () async {
      final server = FakeServer(
          aiStatus: 404,
          aiErrorBody: jsonEncode({
            'detail': {'code': 'NOT_FOUND', 'message': '记录不存在'}
          }));
      final api = _client(server);

      await expectLater(
          api.aiSuggestion(99).toList(),
          throwsA(isA<ApiException>()
              .having((e) => e.code, 'code', 'NOT_FOUND')
              .having((e) => e.message, 'message', '记录不存在')));
    });

    test('force 会带上 force=1', () async {
      final server = FakeServer(sseText: _sse([
        {'event': 'done', 'data': jsonEncode({'detail': 'x'})},
      ]));
      final api = _client(server);
      await api.aiSuggestion(7, force: true).toList();
      expect(server.requests.single.queryParameters['force'], 1);
      expect(server.requests.single.method, 'POST');
    });
  });

  group('AI 建议卡片', () {
    // ReportPage 用一个长 ListView，AI 卡片在首屏之外：
    // ListView 的 children 只在进入视口时才构建，默认 800x600 视口里根本
    // 找不到它。给一个高视口让整页一次性铺开。
    void tallViewport(WidgetTester tester) {
      tester.view.physicalSize = const Size(420, 4000);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
    }

    testWidgets('没有 api 时不显示生成按钮（离线也能看报告）', (tester) async {
      tallViewport(tester);
      await tester.pumpWidget(const MaterialApp(
          home: ReportPage(result: _sampleResult)));
      expect(find.text('生成 AI 建议'), findsNothing);
      expect(find.text('保持一致，才能看见变化'), findsOneWidget);
    });

    testWidgets('点击后流式写入文本，降级时标明「本地规则」', (tester) async {
      tallViewport(tester);
      final server = FakeServer(
          sseText: _sse([
        {'event': 'chunk', 'data': jsonEncode({'text': '第一段'})},
        {'event': 'chunk', 'data': jsonEncode({'text': '第二段'})},
        {
          'event': 'done',
          'data': jsonEncode({
            'source': 'rule',
            'detail': '第一段第二段',
            'data_status': 'ai_failed',
            'persisted': true,
          }),
        },
      ]));
      final api = _client(server);

      await tester.pumpWidget(
          MaterialApp(home: ReportPage(result: _sampleResult, api: api)));
      await tester.pumpAndSettle();

      expect(find.text('生成 AI 建议'), findsOneWidget);
      await tester.tap(find.text('生成 AI 建议'));
      await tester.pumpAndSettle();

      expect(find.textContaining('第一段第二段'), findsOneWidget);
      // 降级必须标注来源，不能冒充 AI
      expect(find.textContaining('本地规则'), findsOneWidget);
      // 生成完按钮变成「重新生成」
      expect(find.text('重新生成'), findsOneWidget);
    });

    testWidgets('AI 成功时不标「本地规则」', (tester) async {
      tallViewport(tester);
      final server = FakeServer(
          sseText: _sse([
        {'event': 'chunk', 'data': jsonEncode({'text': 'AI 写的建议'})},
        {
          'event': 'done',
          'data': jsonEncode({
            'source': 'ai',
            'detail': 'AI 写的建议',
            'data_status': 'ok',
            'persisted': true,
          }),
        },
      ]));
      final api = _client(server);

      await tester.pumpWidget(
          MaterialApp(home: ReportPage(result: _sampleResult, api: api)));
      await tester.pumpAndSettle();
      await tester.tap(find.text('生成 AI 建议'));
      await tester.pumpAndSettle();

      expect(find.textContaining('AI 写的建议'), findsOneWidget);
      expect(find.textContaining('本地规则'), findsNothing);
    });
  });
}
