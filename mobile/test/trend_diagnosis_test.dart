// 趋势诊断文案的单元测试
//
// 背景：算法升过 4 次版本（cv-1.0.0 → 1.3.0），不同口径的分数不能混画。
// 用户看到空趋势时，必须能分清"数据还没积累"和"口径不一致"——
// 否则会当成 bug 反馈。
//
// 与服务端 `trend_report()` 的判定必须一致，这里的阈值/规则改动
// 要同步改 `services/history_service.py`（`tests/test_trend.py` 有守护测试）。

import 'package:flutter_test/flutter_test.dart';
import 'package:faceapp_mobile/core/assessment.dart';

Assessment _a({
  required int id,
  double? score = 70,
  String version = 'cv-1.3.0',
  int? edge = 1200,
  int frames = 1,
  String source = 'mobile',
  String quality = 'ok',
  String dataStatus = 'ok',
  int demo = 0,
  String time = '2026-12-01T10:00:00',
  bool fullMetrics = true,
}) =>
    Assessment({
      'id': id,
      'skin_score': score,
      'acne_score': fullMetrics ? 55.0 : null,
      'pore_score': fullMetrics ? 60.0 : null,
      'redness_score': fullMetrics ? 65.0 : null,
      'uniform_score': fullMetrics ? 70.0 : null,
      'algorithm_version': version,
      'analysis_edge': edge,
      'frame_count': frames,
      'capture_source': source,
      'quality_flag': quality,
      'data_status': dataStatus,
      'is_demo': demo,
      'create_time': time,
    });

String _today({int minusDays = 0}) {
  final t = DateTime.now().subtract(Duration(days: minusDays));
  String two(int x) => x.toString().padLeft(2, '0');
  return '${t.year}-${two(t.month)}-${two(t.day)}'
      'T${two(t.hour)}:${two(t.minute)}:${two(t.second)}';
}

void main() {
  test('最少点数与服务端一致（3）', () {
    // 2 个点必成直线，"趋势"是画出来的不是测出来的
    expect(trendMinPoints, 3);
  });

  test('没有任何记录时提示先做检测', () {
    expect(trendDiagnosis(const []), contains('还没有任何检测记录'));
  });

  test('全部不合格时说明缺什么', () {
    final items = [
      _a(id: 1, quality: 'partial'), // partial 不算合格：总分被重归一化抬高过
      _a(id: 2, demo: 1),
      _a(id: 3, fullMetrics: false),
      _a(id: 4, dataStatus: 'legacy_bad'),
    ];
    final msg = trendDiagnosis(items);
    expect(msg, contains('都不满足趋势条件'));
    expect(msg, contains('4 条'));
  });

  test('同口径不足 3 条时，指出还差多少并说明其他口径不可比', () {
    final items = [
      _a(id: 1, version: 'cv-1.2.0', edge: 1200, frames: 1,
          time: '2026-12-01T09:00:00'),
      _a(id: 2, version: 'cv-1.3.0', edge: 960, frames: 2,
          time: '2026-12-01T10:00:00'),
      _a(id: 3, version: 'cv-1.3.0', edge: 960, frames: 5,
          time: '2026-12-01T11:00:00'),
    ];
    final msg = trendDiagnosis(items);
    expect(msg, contains('同口径只有 1 条'));
    expect(msg, contains('至少需要 3 条'));
    expect(msg, contains('其他口径'));
    expect(msg, contains('不可直接比较'));
  });

  test('同口径 2 条时只说明记录太少，不误报口径问题', () {
    final items = [
      _a(id: 1, time: '2026-12-01T09:00:00'),
      _a(id: 2, time: '2026-12-01T10:00:00'),
    ];
    final msg = trendDiagnosis(items);
    expect(msg, contains('只有 2 条'));
    expect(msg, isNot(contains('其他口径')));
  });

  test('同口径够数但时间窗太窄 —— 必须说"调大范围"，不能说"记录不够"', () {
    // 这是原实现的 bug：把这种情况答成
    // "当前口径下只有 4 条记录，至少需要 2 条才能画线"（4 ≥ 2，自相矛盾）
    final items = [
      _a(id: 1, time: _today(minusDays: 30)),
      _a(id: 2, time: _today(minusDays: 20)),
      _a(id: 3, time: _today(minusDays: 10)),
      _a(id: 4, time: _today()),
    ];
    final msg = trendDiagnosis(items, days: 7);
    expect(msg, contains('同口径共有 4 条'));
    expect(msg, contains('把时间范围调大'));
    expect(msg, isNot(contains('至少需要 3 条')),
        reason: '总共 4 条已经够数，不能说"记录不够"');

    // 不限时间时同一批数据够数，不该再报"时间窗太窄"
    final all = trendDiagnosis(items);
    expect(all, contains('可以绘制趋势'));
    expect(all, isNot(contains('null')), reason: 'days 为空时不能拼出"最近 null 天"');
  });

  test('口径取自**最新**记录，而不是列表里的最后一条', () {
    // 列表接口是「最新在前」：旧记录在后面。
    // 原实现对 items 直接取 last，拿到的是最旧一条 → 显示的"最新口径"是错的。
    final items = [
      _a(id: 3, version: 'cv-1.3.0', edge: 1200, frames: 3,
          time: '2026-12-03T10:00:00'), // 最新
      _a(id: 2, version: 'cv-1.3.0', edge: 960, frames: 1,
          time: '2026-12-02T10:00:00'),
      _a(id: 1, version: 'cv-1.2.0', edge: 1200, frames: 1,
          time: '2026-12-01T10:00:00'), // 最旧
    ];
    final msg = trendDiagnosis(items);
    expect(msg, contains('3 帧'), reason: '应以最新记录的 3 帧为口径');
    expect(msg, isNot(contains('960')), reason: '不该拿旧记录的口径当基准');
  });

  test('protocolLabel 输出可读口径', () {
    final label = protocolLabel(_a(id: 1, version: 'cv-1.3.0', edge: 960, frames: 2));
    expect(label, contains('cv-1.3.0'));
    expect(label, contains('960'));
    expect(label, contains('2 帧'));
    expect(label, contains('手机'));
  });

  test('帧数或来源变化会让两条记录不可比', () {
    final a = _a(id: 1, frames: 1);
    final b = _a(id: 2, frames: 5);
    final c = _a(id: 3, frames: 1, source: 'pc');
    expect(a.comparableWith(b), isFalse, reason: '帧数不同不可混画');
    expect(a.comparableWith(c), isFalse, reason: '来源不同不可混画');
    expect(a.comparableWith(_a(id: 4, frames: 1)), isTrue);
  });
}
