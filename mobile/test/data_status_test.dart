import 'package:flutter_test/flutter_test.dart';
import 'package:faceapp_mobile/core/assessment.dart';

/// `data_status` 与趋势资格 — 对应 P5-3 的「AI 失败不得影响 CV 指标」。
///
/// 后端把 AI 失败记成 `data_status='ai_failed'`。如果客户端把这个值也当成
/// "数据不可用"，用户每次遇到模型超时就会发现自己那条记录从趋势里消失了 ——
/// 而他的检测数据其实完好无损。
void main() {
  Map<String, dynamic> record({String dataStatus = 'ok'}) => {
        'id': 1,
        'create_time': '2026-12-02 22:00:00',
        'skin_score': 68.0,
        'acne_score': 80.0,
        'pore_score': 70.0,
        'redness_score': 60.0,
        'uniform_score': 55.0,
        'quality_flag': 'ok',
        'data_status': dataStatus,
        'is_demo': 0,
        'algorithm_version': 'cv-1.3.0',
        'analysis_edge': 1200,
        'frame_count': 1,
        'capture_source': 'mobile',
      };

  group('data_status 与趋势资格', () {
    test('ok 可以进趋势', () {
      expect(Assessment(record()).eligible, isTrue);
    });

    test('ai_failed 仍然可以进趋势（CV 指标完好）', () {
      final a = Assessment(record(dataStatus: 'ai_failed'));
      expect(a.eligible, isTrue,
          reason: 'AI 失败只影响建议文本，不能把检测记录踢出趋势');
    });

    test('legacy_bad 必须排除（P0 修复前的错误分数）', () {
      expect(Assessment(record(dataStatus: 'legacy_bad')).eligible, isFalse);
    });

    test('未知/缺失的 data_status 不进入趋势', () {
      expect(Assessment(record(dataStatus: 'whatever')).eligible, isFalse);
      final noStatus = record()..remove('data_status');
      expect(Assessment(noStatus).eligible, isFalse);
    });

    test('ai_failed 与 ok 仍可互相比较（口径字段一致）', () {
      final a = Assessment(record());
      final b = Assessment(record(dataStatus: 'ai_failed'));
      expect(a.comparableWith(b), isTrue,
          reason: 'data_status 不在 protocol 里，不参与口径比较');
    });
  });
}
