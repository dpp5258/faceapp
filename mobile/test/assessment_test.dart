import 'package:flutter_test/flutter_test.dart';
import 'package:faceapp_mobile/core/assessment.dart';

Map<String, dynamic> record(int id, String date,
        {int frames = 3, String version = 'cv-1.3.0', double score = 60}) =>
    {
      'id': id,
      'create_time': date,
      'skin_score': score,
      'acne_score': 50,
      'pore_score': 60,
      'redness_score': 70,
      'uniform_score': 80,
      'data_status': 'ok',
      'quality_flag': 'ok',
      'is_demo': 0,
      'algorithm_version': version,
      'analysis_edge': 1200,
      'frame_count': frames,
      'capture_source': 'mobile',
    };

void main() {
  test('partial没有精确有效区域组合时不参与趋势', () {
    final first = {...record(1, '2026-12-01'), 'quality_flag': 'partial'};
    final second = {...record(2, '2026-12-02'), 'quality_flag': 'partial'};
    expect(Assessment(first).comparableWith(Assessment(second)), isFalse);
    expect(comparableSeries([Assessment(first), Assessment(second)]), isEmpty);
  });
  test('缺失和非有限数值不伪装为零', () {
    expect(const Assessment({}).score, isNull);
    expect(const Assessment({'skin_score': double.nan}).score, isNull);
    expect(const Assessment({'skin_score': 0}).score, 0);
    expect(
        const Assessment({
          'metrics': {'acne_score': 12}
        }).metric('acne_score'),
        12);
    expect(const Assessment({'acne_score': 34}).metric('acne_score'), 34);
  });
  test('趋势按时间排序并隔离版本、帧数和无效记录', () {
    final rows = [
      record(5, '2026-12-02 12:00:00', score: 90),
      record(4, '2026-12-01 12:00:00', frames: 1),
      record(3, '2026-11-30 12:00:00', version: 'old'),
      record(2, '2026-11-29 12:00:00', score: 60),
      record(1, '2026-11-28 12:00:00', score: 30),
      {...record(6, 'bad'), 'skin_score': null},
    ];
    final points = comparableSeries(rows.map(Assessment.new).toList(),
        days: 7, now: DateTime(2026, 12, 2, 13));
    expect(points.map((e) => e.id), [1, 2, 5]);
    expect(movingAverage(points, 'skin_score'), [null, null, 60]);
  });
  test('缺少帧数或口径字段的旧记录不能默认当单帧比较', () {
    final a = Assessment(record(1, '2026-12-01'));
    final old = record(2, '2026-11-30')..remove('frame_count');
    expect(a.comparableWith(Assessment(old)), isFalse);
    expect(
        comparableSeries([
          const Assessment({'skin_score': 80})
        ]),
        isEmpty);
  });
}
