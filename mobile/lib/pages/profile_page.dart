import 'package:flutter/material.dart';
import '../core/api_client.dart';
import '../ui/components.dart';
import '../ui/skin_theme.dart';

class ProfilePage extends StatefulWidget {
  const ProfilePage(
      {super.key,
      required this.api,
      this.onSignOut,
      this.onConnection,
      this.revision = 0});
  final ApiClient api;
  final VoidCallback? onSignOut, onConnection;
  final int revision;
  @override
  State<ProfilePage> createState() => _ProfilePageState();
}

class _ProfilePageState extends State<ProfilePage> {
  Map<String, dynamic>? _profile;
  String? _error;
  bool _busy = false;
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final data = await widget.api.profile();
      if (mounted) {
        setState(() {
          _profile = data;
          _error = null;
        });
      }
    } catch (e) {
      if (mounted) setState(() => _error = friendlyError(e));
    }
  }

  @override
  void didUpdateWidget(covariant ProfilePage old) {
    super.didUpdateWidget(old);
    if (old.revision != widget.revision) _load();
  }

  Future<void> _logout() async {
    final confirmed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
                title: const Text('退出当前账号？'),
                content: const Text('保存在电脑上的记录仍会保留。'),
                actions: [
                  TextButton(
                      onPressed: () => Navigator.pop(context, false),
                      child: const Text('取消')),
                  TextButton(
                      onPressed: () => Navigator.pop(context, true),
                      child: const Text('退出登录'))
                ]));
    if (confirmed != true || !mounted) return;
    setState(() => _busy = true);
    try {
      await widget.api.logout();
    } catch (_) {/* 离线时仍清理本机令牌，服务端会按有效期失效。 */} finally {
      if (mounted) {
        setState(() => _busy = false);
        widget.onSignOut?.call();
      }
    }
  }

  void _info(String title, String body) =>
      Navigator.of(context).push(MaterialPageRoute(
          builder: (_) => Scaffold(
              appBar: AppBar(title: Text(title)),
              body: ListView(padding: const EdgeInsets.all(24), children: [
                SurfaceCard(
                    child: Text(body,
                        style: const TextStyle(height: 1.8, fontSize: 14)))
              ]))));
  @override
  Widget build(BuildContext context) {
    final user = _profile?['user'] as Map?;
    final stats = _profile?['stats'] as Map?;
    return RefreshIndicator(
        onRefresh: _load,
        child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
            children: [
              const SizedBox(height: 12),
              SurfaceCard(
                  child: Row(children: [
                Container(
                    padding: const EdgeInsets.all(16),
                    decoration: const BoxDecoration(
                        color: SkinTheme.soft, shape: BoxShape.circle),
                    child: const Icon(Icons.person_outline,
                        size: 30, color: SkinTheme.accent)),
                const SizedBox(width: 16),
                Expanded(
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                      Text('${user?['username'] ?? '我的账号'}',
                          style: const TextStyle(fontSize: 23)),
                      const SizedBox(height: 8),
                      QuietLabel(stats?['n'] == null
                          ? '记录统计暂不可用'
                          : '已留下 ${stats!['n']} 次肌肤记录')
                    ]))
              ])),
              if (_error != null) ...[
                const SizedBox(height: 16),
                MessageCard(
                    title: '个人信息暂未同步',
                    message: _error!,
                    action:
                        TextButton(onPressed: _load, child: const Text('重试')))
              ],
              const SectionTitle('设备与数据'),
              SurfaceCard(
                  padding: 4,
                  child: Column(children: [
                    ListTile(
                        leading: const Icon(Icons.hub_outlined,
                            color: SkinTheme.accent),
                        title: const Text('连接设置'),
                        subtitle: const Text('查看或更换电脑服务'),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: widget.onConnection),
                    const Divider(indent: 56, endIndent: 16, height: 1),
                    ListTile(
                        leading: const Icon(Icons.shield_outlined,
                            color: SkinTheme.accent),
                        title: const Text('数据与隐私'),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () => _info('数据与隐私',
                            '检测照片与分数保存在你连接的电脑上。手机仅保存电脑地址和登录令牌，不建立业务数据库。\n\n拍摄和选图可能产生系统或插件临时缓存；确认后才会发送到电脑。退出登录不会删除电脑记录。\n\n当前通过局域网 HTTP 连接，请只连接你信任的电脑与网络。\n\n检测图像和分数仅用于个人状态观察，不作为医学诊断。')),
                  ])),
              const SectionTitle('关于'),
              SurfaceCard(
                  padding: 4,
                  child: ListTile(
                      leading: const Icon(Icons.spa_outlined,
                          color: SkinTheme.accent),
                      title: const Text('关于 SkinTrack'),
                      subtitle: const Text('每一次记录，都有迹可循'),
                      trailing: const Icon(Icons.chevron_right),
                      onTap: () => _info('关于 SkinTrack',
                          'SkinTrack · 肌肤长期记录\n\n基于照片中的痘痘、纹理、泛红和均匀度特征进行评分，手机负责拍摄与展示，电脑负责计算与保存。\n\n持续记录时请保持光线、距离、采集帧数和算法版本一致。单次分数会受到拍摄条件影响。\n\n移动端版本 0.3.0'))),
              const SizedBox(height: 32),
              OutlinedButton(
                  onPressed: _busy ? null : _logout,
                  child: Text(_busy ? '正在退出…' : '退出登录')),
              const SizedBox(height: 24),
              const Center(
                  child: QuietLabel('SKINTRACK  /  A PERSONAL SKIN JOURNAL')),
            ]));
  }
}
