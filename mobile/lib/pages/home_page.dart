import 'package:flutter/material.dart';
import '../core/api_client.dart';
import '../core/assessment.dart';
import '../ui/components.dart';
import '../ui/skin_theme.dart';
import 'detect_page.dart';
import 'history_page.dart';
import 'profile_page.dart';
import 'report_page.dart';

class HomePage extends StatefulWidget {
  const HomePage(
      {super.key, required this.api, this.onSignOut, this.onConnection});
  final ApiClient api;
  final VoidCallback? onSignOut;
  final VoidCallback? onConnection;
  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> {
  int _index = 0, _revision = 0;
  bool _taskBusy = false;
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(
            title: Text(['SkinTrack', '新的检测', '肌肤记录', '我的空间'][_index]),
            automaticallyImplyLeading: false),
        body: IndexedStack(index: _index, children: [
          _Dashboard(
              api: widget.api,
              revision: _revision,
              isActive: _index == 0,
              onDetect: () => setState(() => _index = 1),
              onHistory: () => setState(() => _index = 2)),
          DetectPage(
              api: widget.api,
              onBusy: (busy) => setState(() => _taskBusy = busy),
              onSaved: () => setState(() => _revision++)),
          HistoryPage(
              api: widget.api,
              revision: _revision,
              isActive: _index == 2,
              onDetect: () => setState(() => _index = 1)),
          ProfilePage(
              api: widget.api,
              revision: _revision,
              onSignOut: widget.onSignOut,
              onConnection: widget.onConnection),
        ]),
        bottomNavigationBar: SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
              child: Container(
                  decoration: BoxDecoration(
                      color: Colors.white.withValues(alpha: .94),
                      borderRadius: BorderRadius.circular(32),
                      boxShadow: [
                        BoxShadow(
                            color: SkinTheme.accent.withValues(alpha: .08),
                            blurRadius: 24,
                            offset: const Offset(0, 6))
                      ]),
                  padding: const EdgeInsets.symmetric(vertical: 5),
                  child: Row(children: [
                    for (var i = 0; i < 4; i++)
                      Expanded(
                          child: Semantics(
                              selected: _index == i,
                              child: InkWell(
                                  borderRadius: BorderRadius.circular(28),
                                  onTap: _taskBusy
                                      ? null
                                      : () => setState(() => _index = i),
                                  child: Padding(
                                      padding: const EdgeInsets.symmetric(
                                          vertical: 9),
                                      child: Column(
                                          mainAxisSize: MainAxisSize.min,
                                          children: [
                                            Container(
                                                padding:
                                                    const EdgeInsets.symmetric(
                                                        horizontal: 12,
                                                        vertical: 5),
                                                decoration: BoxDecoration(
                                                    color: _index == i
                                                        ? SkinTheme.soft
                                                        : Colors.transparent,
                                                    borderRadius:
                                                        BorderRadius.circular(
                                                            16)),
                                                child: Icon(
                                                    [
                                                      Icons.home_outlined,
                                                      Icons.camera_alt_outlined,
                                                      Icons.bar_chart_outlined,
                                                      Icons.person_outline
                                                    ][i],
                                                    color: _index == i
                                                        ? SkinTheme.accent
                                                        : SkinTheme.muted,
                                                    size: 22)),
                                            const SizedBox(height: 3),
                                            Text(['首页', '检测', '记录', '我的'][i],
                                                style: TextStyle(
                                                    fontSize: 11,
                                                    color: _index == i
                                                        ? SkinTheme.ink
                                                        : SkinTheme.muted)),
                                          ])))))
                  ])),
            )),
      );
}

class _Dashboard extends StatefulWidget {
  const _Dashboard(
      {required this.api,
      required this.revision,
      required this.isActive,
      required this.onDetect,
      required this.onHistory});
  final ApiClient api;
  final int revision;
  final bool isActive;
  final VoidCallback onDetect, onHistory;
  @override
  State<_Dashboard> createState() => _DashboardState();
}

class _DashboardState extends State<_Dashboard> {
  bool _opening = false;
  int _navigationGeneration = 0;
  List<Assessment> _items = [];
  bool _loading = true;
  String? _error;
  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void didUpdateWidget(covariant _Dashboard old) {
    super.didUpdateWidget(old);
    if (old.isActive != widget.isActive) _navigationGeneration++;
    if (old.revision != widget.revision) _load();
  }

  Future<void> _load() async {
    try {
      final data = await widget.api.history(size: 20);
      if (!mounted) return;
      setState(() {
        _items = (data['items'] as List)
            .map((e) => Assessment(Map<String, dynamic>.from(e)))
            .toList();
        _error = null;
      });
    } catch (e) {
      if (mounted) setState(() => _error = friendlyError(e));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _open(Assessment item) async {
    if (item.id == null || _opening || !widget.isActive) return;
    _opening = true;
    final generation = _navigationGeneration;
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
      _opening = false;
    }
  }

  @override
  Widget build(BuildContext context) {
    final recent = comparableSeries(_items);
    return RefreshIndicator(
        onRefresh: _load,
        child: ListView(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
            physics: const AlwaysScrollableScrollPhysics(),
            children: [
              Row(children: [
                const Expanded(child: QuietLabel('YOUR SKIN, OVER TIME')),
                Container(
                    width: 6,
                    height: 6,
                    decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: _error == null
                            ? const Color(0xFF91A58C)
                            : SkinTheme.accent)),
                const SizedBox(width: 6),
                QuietLabel(_error == null ? '服务已连接' : '连接待恢复')
              ]),
              const SizedBox(height: 18),
              const Text('看见肌肤，\n慢慢变化。',
                  style: TextStyle(
                      fontSize: 32,
                      fontWeight: FontWeight.w400,
                      height: 1.3,
                      letterSpacing: -.5)),
              const SizedBox(height: 24),
              if (_error != null) ...[
                MessageCard(
                    title: '暂时无法同步',
                    message: _error!,
                    icon: Icons.wifi_off_rounded,
                    action: TextButton(
                        onPressed: _load, child: const Text('重新连接'))),
                const SizedBox(height: 16)
              ],
              if (_loading)
                const Padding(
                    padding: EdgeInsets.all(32),
                    child: Center(child: CircularProgressIndicator()))
              else if (_items.isEmpty)
                MessageCard(
                    title: '开始第一份肌肤记录',
                    message: '一张清晰的照片，是观察变化的起点。选择相近的光线和拍摄距离，让之后的记录更容易比较。',
                    action: FilledButton.icon(
                        onPressed: widget.onDetect,
                        icon: const Icon(Icons.camera_alt_outlined),
                        label: const Text('开始检测')))
              else ...[
                ScoreSummary(_items.first, onTap: () => _open(_items.first)),
                const SizedBox(height: 16),
                SizedBox(
                    width: double.infinity,
                    child: FilledButton.icon(
                        onPressed: widget.onDetect,
                        icon: const Icon(Icons.camera_alt_outlined),
                        label: const Text('开始新的检测'))),
                const SectionTitle('最新一次 · 四项指标'),
                MetricGrid(_items.first),
                SectionTitle('近期记录',
                    trailing: TextButton(
                        onPressed: widget.onHistory,
                        child: const Text('查看全部'))),
                SurfaceCard(
                    child: recent.isEmpty
                        ? const QuietLabel('暂无采集口径完整、可比较的记录。')
                        : Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                                TrendChart(recent),
                                const SizedBox(height: 12),
                                QuietLabel(recent.length < 3
                                    ? '当前 ${recent.length} 条可比记录，积累 3 条后可查看移动平均。'
                                    : '展示最近 20 条中的同口径记录；完整时间范围请查看趋势页。'),
                              ])),
              ],
              const SizedBox(height: 20),
              const MessageCard(
                  title: '给肌肤一点时间',
                  icon: Icons.auto_awesome_outlined,
                  message: '尽量固定光线、拍摄距离和采集方式。单次分数的变化也可能来自拍摄差异，连续记录更有参考价值。'),
            ]));
  }
}
