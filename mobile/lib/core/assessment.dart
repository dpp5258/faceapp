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

/// 一条趋势曲线至少需要几个点。
///
/// **必须与服务端 `services/history_service.py: TREND_MIN_POINTS` 一致。**
/// 2 个点必成直线，"趋势"是画出来的不是测出来的；原来这里写的是 2。
/// `tests/test_trend.py` 里有一条守护测试会直接读本文件的数值比对。
const int trendMinPoints = 3;

/// 趋势为空时给出**具体原因**，而不是一句"暂无可比较记录"。
///
/// 判定规则与服务端 `trend_report()` **完全一致**（同一条曲线只能有一套算法，
/// 否则两端会对同一份数据给出不同答案）。与服务的两类差异都在这儿：
///
///   1. `quality_flag` 必须是 `ok`（`partial` 的总分被重归一化抬高过）
///   2. 最少 [trendMinPoints] 个点
///
/// `days` 用来区分「记录不够」与「时间范围太窄」—— 这两件事的解法完全不同
/// （一个要多测几次，一个只要把范围调大），混在一起说会把人带偏。
String trendDiagnosis(List<Assessment> items, {int? days}) {
  if (items.isEmpty) return '还没有任何检测记录。先做一次检测，再回来看趋势。';

  // ⚠️ 必须先按时间升序再取 last：列表接口是「最新在前」，
  // 原来直接对 items 取 last，拿到的是**最旧**一条，
  // 于是"最新记录的采集口径"实际显示的是老记录的口径。
  final sorted = items.where((e) => e.time != null).toList()
    ..sort((a, b) => a.time!.compareTo(b.time!));
  final eligible = sorted.where((e) => e.eligible).toList();

  if (eligible.isEmpty) {
    return '这 ${items.length} 条记录都不满足趋势条件：'
        '需要四区域完整、非演示数据、四项指标齐全、拍摄质量达标'
        '（旧记录可能缺指标，或拍摄质量不达标）。';
  }

  final latest = eligible.last;
  final same = eligible.where(latest.comparableWith).toList();
  final inWindow = days == null
      ? same
      : same.where((e) => _withinDays(e.time!, days)).toList();

  if (same.length < trendMinPoints) {
    final others = eligible.length - same.length;
    final tail = others == 0
        ? ''
        : '另有 $others 条属于其他口径 —— 算法升级、分析尺寸或帧数变化后，'
            '分数不可直接比较。';
    return '最新记录的口径是「${protocolLabel(latest)}」，'
        '同口径只有 ${same.length} 条（画趋势至少需要 $trendMinPoints 条）。$tail';
  }

  if (inWindow.length >= trendMinPoints) {
    // 理论上不该被调用（说明曲线能画出来）。保底给一句实话，
    // 避免像原来那样在 days == null 时拼出"最近 null 天"这种文案。
    return '同口径有 ${same.length} 条记录，可以绘制趋势。';
  }

  // 够数却画不出来，只可能是时间范围把它滤空了。
  // 这与"记录不够"是两回事：用户不需要再测，只需要把范围调大。
  return '同口径共有 ${same.length} 条记录，但最近 $days 天里只有 ${inWindow.length} 条'
      '（画趋势至少要 $trendMinPoints 条）。把时间范围调大（如选「全部」）'
      '就能看到完整曲线。';
}

/// 与服务端 `_within_days()` 同口径：以今天 00:00 为基准，含当天。
bool _withinDays(DateTime t, int days) {
  final now = DateTime.now();
  final today = DateTime(now.year, now.month, now.day);
  final start = today.subtract(Duration(days: days < 1 ? 0 : days - 1));
  return !t.isBefore(start);
}
