import 'package:flutter/material.dart';
import '../core/api_client.dart';
import '../core/assessment.dart';
import '../ui/components.dart';
import '../ui/skin_theme.dart';
import 'report_page.dart';

class HistoryPage extends StatefulWidget {
  const HistoryPage(
      {super.key,
      required this.api,
      this.revision = 0,
      this.onDetect,
      this.isActive = true});
  final ApiClient api;
  final int revision;
  final VoidCallback? onDetect;
  final bool isActive;
  @override
  State<HistoryPage> createState() => _HistoryPageState();
}

class _HistoryPageState extends State<HistoryPage> {
  List<Assessment> _items = [];
  int _page = 1, _total = 0, _mode = 0;
  int? _days;
  String _metric = 'skin_score';
  bool _loading = false, _hasMore = true, _allLoading = false;
  bool _average = false;
  String? _error;
  int? _opening;
  int _navigationGeneration = 0;

  /// 服务端趋势报告（`GET /api/trend`）。
  ///
  /// 服务端是趋势判定的**唯一真源** —— 它把 status/reason/points 一起给出，
  /// 客户端不再自己判定"能不能画"（两份逻辑必然漂，已经漂过一次）。
  /// 请求失败时保持 null，界面自动回退到本地计算，不至于因为一次网络抖动
  /// 就让趋势页变成空白。
  Map<String, dynamic>? _trend;
  bool _trendLoading = false;

  @override
  void initState() {
    super.initState();
    _load();
    _loadTrend();
  }

  @override
  void didUpdateWidget(covariant HistoryPage old) {
    super.didUpdateWidget(old);
    if (old.isActive != widget.isActive) _navigationGeneration++;
    if (old.revision != widget.revision) _refresh();
  }

  Future<void> _load() async {
    if (_loading || !_hasMore) return;
    setState(() => _loading = true);
    try {
      final data = await widget.api.history(page: _page, size: 100);
      if (!mounted) return;
      final fresh = (data['items'] as List)
          .map((e) => Assessment(Map<String, dynamic>.from(e)))
          .toList();
      setState(() {
        final ids = _items.map((e) => e.id).toSet();
        _items.addAll(fresh.where((e) => !ids.contains(e.id)));
        _total = (data['total'] as num).toInt();
        _page++;
        _hasMore = fresh.length == 100 && (_page - 1) * 100 < _total;
        _error = null;
      });
    } catch (e) {
      if (mounted) setState(() => _error = friendlyError(e));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _loadAll() async {
    if (_allLoading || _loading) return;
    setState(() => _allLoading = true);
    while (mounted && _hasMore) {
      await _load();
      if (_error != null) break;
    }
    if (mounted) setState(() => _allLoading = false);
  }

  /// 拉服务端趋势报告。失败就静默保持 null（界面回退本地计算）。
  Future<void> _loadTrend() async {
    if (_trendLoading) return;
    setState(() => _trendLoading = true);
    try {
      final d = await widget.api.trend(days: _days);
      if (mounted) setState(() => _trend = d);
    } catch (_) {
      // 服务端不可用时用本地同规则计算兜底，不要因为网络问题让趋势页空白
      if (mounted) setState(() => _trend = null);
    } finally {
      if (mounted) setState(() => _trendLoading = false);
    }
  }

  /// 把服务端的点映射成 `Assessment`，供 `TrendChart` 复用。
  ///
  /// 这些记录服务端**已经**按口径筛过，所以不再走 `eligible` 判定
  /// （服务端不返回 `data_status`/`is_demo`，重复判定只会误杀）。
  List<Assessment> _serverPoints() {
    final raw = _trend?['points'];
    if (raw is! List) return const [];
    return raw
        .whereType<Map>()
        .map((e) => Assessment(Map<String, dynamic>.from(e)))
        .toList();
  }

  /// 选择时间范围后重新拉趋势（服务端按 `days` 过滤）。
  void _setDays(int? days) {
    setState(() => _days = days);
    _loadTrend();
  }

  Future<void> _refresh() async {
    if (_loading || _allLoading) return;
    // 失败时保留旧记录；新第一页到达后才替换。
    setState(() => _loading = true);
    try {
      final data = await widget.api.history(page: 1, size: 100);
      if (!mounted) return;
      setState(() {
        _items = (data['items'] as List)
            .map((e) => Assessment(Map<String, dynamic>.from(e)))
            .toList();
        _total = (data['total'] as num).toInt();
        _page = 2;
        _hasMore = _items.length < _total;
        _error = null;
      });
    } catch (e) {
      if (mounted) setState(() => _error = friendlyError(e));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
    if (mounted && _mode == 1 && _hasMore && _error == null) await _loadAll();
  }

  Future<void> _open(Assessment item) async {
    if (_opening != null || item.id == null || !widget.isActive) return;
    final generation = _navigationGeneration;
    setState(() => _opening = item.id);
    try {
      final data = await widget.api.detail(item.id!);
      if (mounted &&
          widget.isActive &&
          generation == _navigationGeneration &&
          ModalRoute.of(context)?.isCurrent == true) {
        await Navigator.of(context)
            .push(MaterialPageRoute(builder: (_) => ReportPage(result: data, api: widget.api)));
      }
    } catch (e) {
      if (mounted && widget.isActive && generation == _navigationGeneration) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(friendlyError(e))));
      }
    } finally {
      if (mounted) setState(() => _opening = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    final start =
        _days == null ? null : DateTime.now().subtract(Duration(days: _days!));
    final visible = _items
        .where((e) =>
            start == null || (e.time != null && !e.time!.isBefore(start)))
        .toList();
    // 优先用服务端结果（唯一真源）；拿不到才退回本地同规则计算
    final trend = _trend;
    final List<Assessment> points;
    if (trend != null && trend['status'] == 'ok') {
      points = _serverPoints();
    } else if (trend != null) {
      points = const [];
    } else {
      points = comparableSeries(_items, days: _days);
    }
    String emptyReason() {
      if (trend != null) {
        final r = '${trend['reason'] ?? ''}'.trim();
        if (r.isNotEmpty) return r;
      }
      return trendDiagnosis(_items, days: _days);
    }

    return RefreshIndicator(
        onRefresh: _refresh,
        child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
            children: [
              SegmentedButton<int>(
                  segments: const [
                    ButtonSegment(
                        value: 0,
                        label: Text('历史'),
                        icon: Icon(Icons.calendar_today_outlined)),
                    ButtonSegment(
                        value: 1,
                        label: Text('趋势'),
                        icon: Icon(Icons.show_chart))
                  ],
                  selected: {
                    _mode
                  },
                  onSelectionChanged: (s) {
                    setState(() => _mode = s.first);
                    if (_mode == 1 && _hasMore) _loadAll();
                  }),
              const SizedBox(height: 20),
              Wrap(spacing: 8, runSpacing: 8, children: [
                for (final e in const <int?, String>{
                  7: '7天',
                  30: '30天',
                  90: '90天',
                  null: '全部'
                }.entries)
                  ChoiceChip(
                      label: Text(e.value),
                      selected: _days == e.key,
                      onSelected: (_) => _setDays(e.key))
              ]),
              const SizedBox(height: 16),
              if (_error != null) ...[
                MessageCard(
                    title: '同步未完成',
                    message: _error!,
                    icon: Icons.wifi_off_outlined,
                    action: TextButton(
                        onPressed: _loading ? null : _refresh,
                        child: const Text('重试'))),
                const SizedBox(height: 16)
              ],
              if (_loading || _allLoading)
                const Padding(
                    padding: EdgeInsets.symmetric(vertical: 20),
                    child: Center(child: CircularProgressIndicator())),
              if (_mode == 0) ...[
                if (visible.isEmpty && !_loading)
                  MessageCard(
                      title: _items.isEmpty ? '还没有检测记录' : '这个时间段没有记录',
                      message: '每一次检测都将保存在电脑上，之后可以在这里回看。',
                      action: widget.onDetect == null
                          ? null
                          : OutlinedButton(
                              onPressed: widget.onDetect,
                              child: const Text('开始检测'))),
                for (final item in visible)
                  Padding(
                      padding: const EdgeInsets.only(bottom: 12),
                      child: InkWell(
                          borderRadius: BorderRadius.circular(24),
                          onTap: _opening == null ? () => _open(item) : null,
                          child: SurfaceCard(
                              padding: 17,
                              child: Row(children: [
                                SizedBox(
                                    width: 58,
                                    child: Text(scoreText(item.score),
                                        style: const TextStyle(
                                            fontSize: 27, letterSpacing: -1))),
                                const SizedBox(width: 14),
                                Expanded(
                                    child: Column(
                                        crossAxisAlignment:
                                            CrossAxisAlignment.start,
                                        children: [
                                      Text(dateText(item.time, withTime: true),
                                          style: const TextStyle(
                                              fontSize: 13,
                                              fontWeight: FontWeight.w500)),
                                      const SizedBox(height: 5),
                                      QuietLabel(
                                          '${item.quality} · ${item.data['frame_count'] ?? '?'} 帧')
                                    ])),
                                if (_opening == item.id)
                                  const SizedBox.square(
                                      dimension: 18,
                                      child: CircularProgressIndicator(
                                          strokeWidth: 2))
                                else
                                  const Icon(Icons.chevron_right,
                                      size: 20, color: SkinTheme.muted),
                              ])))),
                if (_hasMore)
                  OutlinedButton(
                      onPressed: _loading ? null : _load,
                      child: const Text('加载更多')),
                if (_items.isNotEmpty)
                  QuietLabel('已载入 ${_items.length} / $_total 条 · 轻点记录查看详情'),
              ] else ...[
                if (_hasMore)
                  MessageCard(
                      title: '正在汇集完整记录',
                      message: '完整加载后再绘制趋势，避免把部分记录误当成全部。',
                      action: TextButton(
                          onPressed: _allLoading || _loading ? null : _loadAll,
                          child: const Text('继续加载')))
                else if (points.isEmpty)
                  MessageCard(
                      title: '让时间慢慢给出答案',
                      message: emptyReason())
                else ...[
                  DropdownButtonFormField<String>(
                      initialValue: _metric,
                      decoration: const InputDecoration(labelText: '观察指标'),
                      items: [
                        const DropdownMenuItem(
                            value: 'skin_score', child: Text('综合评分')),
                        for (final m in metrics)
                          DropdownMenuItem(value: m.key, child: Text(m.label))
                      ],
                      onChanged: (s) => setState(() => _metric = s!)),
                  const SizedBox(height: 16),
                  SurfaceCard(
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                        Text('${points.length} 条同口径记录',
                            style:
                                const TextStyle(fontWeight: FontWeight.w600)),
                        const SizedBox(height: 4),
                        QuietLabel('口径：${protocolLabel(points.last)}'),
                        const SizedBox(height: 16),
                        TrendChart(points, metric: _metric, average: _average),
                        const SizedBox(height: 12),
                        if (points.length < trendMinPoints)
                          const QuietLabel('记录尚少，暂不判断变化趋势。')
                        else
                          SwitchListTile.adaptive(
                              contentPadding: EdgeInsets.zero,
                              title: const Text('3 次移动平均',
                                  style: TextStyle(fontSize: 13)),
                              value: _average,
                              onChanged: (v) => setState(() => _average = v)),
                        if (_average && points.length >= 3)
                          const QuietLabel('暖棕：单次分数 · 灰绿：最近 3 次平均'),
                      ])),
                  const SizedBox(height: 16),
                  MessageCard(
                      title: '观察变化，不急于下结论',
                      message: points.length < 2
                          ? '只有一次记录，积累第二次后可比较变化。'
                          : _changeText(points)),
                  const SizedBox(height: 16),
                  QuietLabel(
                      '已从 $_total 条记录中选出 ${points.length} 条同口径数据。其他版本、帧数、来源、分析尺寸、质量状态或指标不完整的记录不参与这条曲线。'),
                ],
              ],
            ]));
  }

  String _changeText(List<Assessment> points) {
    double value(Assessment e) =>
        _metric == 'skin_score' ? e.score! : e.metric(_metric)!;
    final delta = value(points.last) - value(points.first);
    return '当前时间段首末相差 ${delta >= 0 ? '+' : ''}${delta.toStringAsFixed(1)} 分。图像评分也受光线和拍摄条件影响，不能直接等同于真实肌肤改善。';
  }
}
