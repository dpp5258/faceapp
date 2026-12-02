// 趋势诊断文案的单元测试
//
// 背景：算法升过 4 次版本（cv-1.0.0 → 1.3.0），不同口径的分数不能混画。
// 用户看到空趋势时，必须能分清"数据还没积累"和"口径不一致"——
// 否则会当成 bug 反馈。

import 'package:flutter_test/flutter_test.dart';
import 'package:faceapp_mobile/core/assessment.dart';

Assessment _a({
  required int id,
  double? score = 70,
  String version = 'cv-1.3.0',
  int? edge = 1200,
  int frames = 3,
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

void main() {
  test('没有任何记录时提示先做检测', () {
    expect(trendDiagnosis(const []), contains('还没有任何检测记录'));
  });

  test('全部不合格时说明缺什么', () {
    final items = [
      _a(id: 1, quality: 'partial'),
      _a(id: 2, demo: 1),
      _a(id: 3, fullMetrics: false),
    ];
    final msg = trendDiagnosis(items);
    expect(msg, contains('都不满足趋势条件'));
    expect(msg, contains('3 条'));
  });

  test('同口径只有 1 条时，明确指出还需要 1 条', () {
    // 三条记录，口径各不相同
    final items = [
      _a(id: 1, version: 'cv-1.2.0', edge: 1200, frames: 1, time: '2026-12-01T09:00:00'),
      _a(id: 2, version: 'cv-1.3.0', edge: 960, frames: 2, time: '2026-12-01T10:00:00'),
      _a(id: 3, version: 'cv-1.3.0', edge: 960, frames: 5, time: '2026-12-01T11:00:00'),
    ];
    final msg = trendDiagnosis(items);
    expect(msg, contains('同口径只有 1 条'));
    expect(msg, contains('至少需要 2 条'));
    // 要点出"别的口径不可比"这件事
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
