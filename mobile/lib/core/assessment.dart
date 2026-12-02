/// 检测响应与历史详情共用的只读适配；缺失值保留为 null。
class Assessment {
  const Assessment(this.data);
  final Map<String, dynamic> data;
  int? get id => (data['id'] as num?)?.toInt();
  double? get score => number(data['skin_score']);
  DateTime? get time =>
      DateTime.tryParse('${data['create_time'] ?? data['timestamp'] ?? ''}');
  double? metric(String key) {
    final nested = data['metrics'];
    return number(nested is Map ? nested[key] : data[key]);
  }

  Map get regions => (data['regions'] ?? data['region_metrics']) is Map
      ? (data['regions'] ?? data['region_metrics']) as Map
      : const {};
  static double? number(dynamic value) =>
      value is num && value.isFinite && value >= 0 && value <= 100
          ? value.toDouble()
          : null;
  String get quality => switch (data['quality_flag']) {
        'ok' => '四区域完整',
        'partial' => '部分区域无效',
        'low_quality' => '指标异常',
        _ => '质量信息缺失',
      };
  bool get eligible =>
      time != null &&
      score != null &&
      okDataStatus.contains(data['data_status']) &&
      data['is_demo'] == 0 &&
      data['quality_flag'] == 'ok' &&
      metrics.every((m) => metric(m.key) != null) &&
      protocol.every((k) => data[k] != null && '${data[k]}'.isNotEmpty);
  bool comparableWith(Assessment other) =>
      eligible &&
      other.eligible &&
      protocol.every((k) => data[k] == other.data[k]);
  static const protocol = [
    'algorithm_version',
    'analysis_edge',
    'frame_count',
    'capture_source',
    'quality_flag'
  ];

  /// 可用于趋势的 data_status 取值。
  ///
  /// 与后端 `services/history_service.py: BASE_ELIGIBLE` 严格对齐：
  ///   · `ok`        正常
  ///   · `legacy_bad` P0 修复前的错误分数 → 排除
  ///   · `ai_failed` 只是 AI 建议没生成，CV 指标完好 → **不能排除**
  ///
  /// 原来这里写的是 `== 'ok'`，会把"AI 超时"当成"检测数据坏了"，
  /// 用户明明测得没问题，一次模型失败就从趋势里消失。
  static const okDataStatus = {'ok', 'ai_failed'};
}

class MetricSpec {
  const MetricSpec(this.key, this.label, this.note);
  final String key, label, note;
}

const metrics = [
  MetricSpec('acne_score', '痘痘', '图像中的痘痘相关特征'),
  MetricSpec('pore_score', '纹理', '局部纹理粗糙度代理指标'),
  MetricSpec('redness_score', '泛红', '图像中的红色分布特征'),
  MetricSpec('uniform_score', '均匀度', '图像中的色泽均匀程度'),
];
String scoreText(double? value) => value?.toStringAsFixed(1) ?? '—';
String dateText(DateTime? date, {bool withTime = false}) {
  if (date == null) return '时间未知';
  String two(int x) => x.toString().padLeft(2, '0');
  final day = '${date.year}.${two(date.month)}.${two(date.day)}';
  return withTime ? '$day ${two(date.hour)}:${two(date.minute)}' : day;
}

List<Assessment> comparableSeries(List<Assessment> items,
    {int? days, DateTime? now}) {
  final clock = now ?? DateTime.now();
  final valid = items
      .where((e) => e.eligible && !e.time!.isAfter(clock))
      .toList()
    ..sort((a, b) => a.time!.compareTo(b.time!));
  if (valid.isEmpty) return [];
  final latest = valid.last;
  final start = days == null
      ? null
      : DateTime(clock.year, clock.month, clock.day)
          .subtract(Duration(days: days - 1));
  return valid
      .where((e) =>
          latest.comparableWith(e) &&
          (start == null || !e.time!.isBefore(start)))
      .toList();
}

List<double?> movingAverage(List<Assessment> items, String key) =>
    List.generate(items.length, (i) {
      if (i < 2) return null;
      final values = items
          .sublist(i - 2, i + 1)
          .map((e) => key == 'skin_score' ? e.score : e.metric(key));
      if (values.any((e) => e == null)) return null;
      return values.fold<double>(0, (sum, e) => sum + e!) / 3;
    });

/// 把一条记录的可比口径翻译成人话（告诉用户"在和什么比"）。
String protocolLabel(Assessment a) {
  final frames = a.data['frame_count'] ?? 1;
  final source = switch (a.data['capture_source']) {
    'mobile' => '手机',
    'pc' => '电脑',
    _ => '来源未知',
  };
  return '算法 ${a.data['algorithm_version'] ?? '未知'} · '
      '分析长边 ${a.data['analysis_edge'] ?? '未知'} · $frames 帧 · $source';
}

/// 趋势为空时给出**具体原因**，而不是一句"暂无可比较记录"。
///
/// 为什么需要它：算法升过 4 次版本（cv-1.0.0 → 1.3.0），不同版本的分数不可混画；
/// 用户很容易把"口径不一致导致进不了曲线"误当成 bug。这里把账算清楚。
String trendDiagnosis(List<Assessment> items) {
  if (items.isEmpty) return '还没有任何检测记录。先做一次检测，再回来看趋势。';

  final eligible = items.where((e) => e.eligible).toList();
  if (eligible.isEmpty) {
    return '这 ${items.length} 条记录都不满足趋势条件：'
        '需要四区域完整、非演示数据、四项指标齐全（旧记录可能缺指标或质量异常）。';
  }

  final groups = <String, List<Assessment>>{};
  for (final e in eligible) {
    final sig = Assessment.protocol.map((k) => '${e.data[k]}').join('|');
    groups.putIfAbsent(sig, () => []).add(e);
  }
  // 以最新一条记录的口径为准（曲线实际用的就是它）
  final latestSig =
      Assessment.protocol.map((k) => '${eligible.last.data[k]}').join('|');
  final mine = groups[latestSig] ?? const <Assessment>[];

  if (mine.length >= 2) {
    return '当前口径下只有 ${mine.length} 条记录，至少需要 2 条才能画线。';
  }

  final otherCounts =
      groups.entries.where((e) => e.key != latestSig).map((e) => e.value.length);
  final othersTotal = otherCounts.fold<int>(0, (a, b) => a + b);
  final tail = othersTotal == 0
      ? ''
      : '另有 $othersTotal 条属于其他口径 —— 算法升级、分析尺寸或帧数变化后，'
          '分数不可直接比较。';
  return '最新记录的采集口径是「${protocolLabel(eligible.last)}」，'
      '同口径只有 ${mine.length} 条（画趋势至少需要 2 条）。$tail';
}
